using System.Data.Common;
using Dapper;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Data;

public sealed class ConflictException(string message) : Exception(message);

public sealed class LoanStore(Db db, AuditLog audit, CurrentUser user, Clock clock)
{
    public const string Positions = """
        positions AS (
            SELECT l.id AS loan_id,
                ISNULL(SUM(i.principal_due - i.principal_paid), 0) AS outstanding_principal,
                ISNULL(DATEDIFF(day, MIN(CASE WHEN i.due_date < @today AND i.principal_paid + i.interest_paid < i.principal_due + i.interest_due THEN i.due_date END), @today), 0) AS days_past_due,
                ISNULL(SUM(CASE WHEN i.due_date < @today THEN i.principal_due + i.interest_due - i.principal_paid - i.interest_paid ELSE 0 END), 0) AS overdue_amount
            FROM lms.loans l LEFT JOIN lms.instalments i ON i.loan_id = l.id
            GROUP BY l.id)
        """;

    public async Task<(IReadOnlyList<LoanRow> Rows, int Total)> ListAsync(string? branchScope, string? status, string? reference, int page, int pageSize = 25)
    {
        await using var conn = await db.OpenAsync();
        var args = new
        {
            branch = branchScope, status = string.IsNullOrWhiteSpace(status) ? null : status,
            reference = string.IsNullOrWhiteSpace(reference) ? null : reference.Trim(),
            today = clock.Today, skip = Math.Max(0, page - 1) * pageSize, take = pageSize,
        };
        const string where = "(@branch IS NULL OR l.branch_code = @branch) AND (@status IS NULL OR l.status = @status) AND (@reference IS NULL OR l.reference LIKE @reference + '%')";
        var total = await conn.ExecuteScalarAsync<int>($"SELECT COUNT(*) FROM lms.loans l WHERE {where}", args);
        var rows = await conn.QueryAsync<LoanRow>($"""
            WITH {Positions}
            SELECT l.id, l.reference, l.borrower_id, b.full_name AS borrower_name, l.product_code, l.branch_code, l.amount, l.term_months,
                l.status, l.route, l.created_at, l.disbursed_on, p.outstanding_principal,
                CASE WHEN l.status = 'Active' THEN p.days_past_due ELSE 0 END AS days_past_due
            FROM lms.loans l JOIN lms.borrowers b ON b.id = l.borrower_id JOIN positions p ON p.loan_id = l.id
            WHERE {where}
            ORDER BY l.created_at DESC, l.id DESC
            OFFSET @skip ROWS FETCH NEXT @take ROWS ONLY
            """, args);
        return (rows.ToList(), total);
    }

    public async Task<Loan?> GetAsync(int id)
    {
        await using var conn = await db.OpenAsync();
        return await conn.QuerySingleOrDefaultAsync<Loan>("""
            SELECT l.*, b.full_name AS borrower_name, b.reference AS borrower_reference, b.mykad AS borrower_mykad, b.phone AS borrower_phone,
                b.monthly_income AS borrower_income, b.monthly_expenses AS borrower_expenses, b.bank_name, b.bank_account,
                r.score AS bureau_score, r.grade AS bureau_grade, r.special_attention AS bureau_special_attention,
                cu.display_name AS created_by_name, au.display_name AS assessed_by_name, pu.display_name AS approved_by_name,
                db.reference AS batch_reference
            FROM lms.loans l
            JOIN lms.borrowers b ON b.id = l.borrower_id
            JOIN lms.app_users cu ON cu.id = l.created_by
            LEFT JOIN lms.app_users au ON au.id = l.assessed_by
            LEFT JOIN lms.app_users pu ON pu.id = l.approved_by
            LEFT JOIN lms.bureau_reports r ON r.id = l.bureau_report_id
            LEFT JOIN lms.disbursement_batches db ON db.id = l.disbursement_batch_id
            WHERE l.id = @id
            """, new { id });
    }

    public async Task<IReadOnlyList<InstalmentRow>> InstalmentsAsync(int loanId)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<InstalmentRow>("SELECT * FROM lms.instalments WHERE loan_id = @loanId ORDER BY number", new { loanId })).ToList();
    }

    public async Task<IReadOnlyList<RepaymentRow>> RepaymentsAsync(int loanId)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<RepaymentRow>("""
            SELECT r.*, u.display_name AS posted_by_name FROM lms.repayments r JOIN lms.app_users u ON u.id = r.posted_by
            WHERE r.loan_id = @loanId ORDER BY r.received_on DESC, r.id DESC
            """, new { loanId })).ToList();
    }

    public async Task<IReadOnlyList<CollectionAction>> ActionsAsync(int loanId)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<CollectionAction>("""
            SELECT a.*, u.display_name AS created_by_name FROM lms.collection_actions a JOIN lms.app_users u ON u.id = a.created_by
            WHERE a.loan_id = @loanId ORDER BY a.created_at DESC, a.id DESC
            """, new { loanId })).ToList();
    }

    public async Task<int> CreateAsync(int borrowerId, string branchCode, Product product, decimal amount, int term, string purpose, string? collateral)
    {
        ArgumentNullException.ThrowIfNull(product);
        var quote = FlatRateSchedule.Quote(amount, product.AnnualFlatRate, term, clock.Today);
        var route = ApprovalPolicy.RouteFor(product, amount);
        await using var conn = await db.OpenAsync();
        return await conn.InTransactionAsync(async tx =>
        {
            var number = await conn.ExecuteScalarAsync<int>("SELECT NEXT VALUE FOR lms.loan_number", transaction: tx);
            var reference = $"LN-{clock.Today.Year}-{number:D6}";
            var id = await conn.ExecuteScalarAsync<int>("""
                INSERT INTO lms.loans (reference, borrower_id, product_code, branch_code, amount, term_months, annual_flat_rate, total_interest,
                    monthly_instalment, effective_rate, purpose, collateral, route, status, created_by)
                OUTPUT inserted.id
                VALUES (@reference, @borrowerId, @product, @branchCode, @amount, @term, @rate, @interest, @instalment, @eir, @purpose, @collateral, @route, 'Draft', @userId)
                """, new
            {
                reference, borrowerId, product = product.Code, branchCode, amount, term, rate = product.AnnualFlatRate, interest = quote.TotalInterest,
                instalment = quote.MonthlyInstalment, eir = quote.EffectiveAnnualRate, purpose, collateral, route = route.ToString(), userId = user.Id,
            }, tx);
            await audit.WriteAsync(conn, "loan.created", "loan", id, new { reference, product = product.Code, amount, term, route = route.ToString() }, tx);
            return id;
        });
    }

    public async Task<int> SaveBureauAsync(int borrowerId, BureauResult report, string consentReference)
    {
        ArgumentNullException.ThrowIfNull(report);
        await using var conn = await db.OpenAsync();
        return await conn.ExecuteScalarAsync<int>("""
            INSERT INTO lms.bureau_reports (borrower_id, report_id, pulled_at, pulled_by, score, grade, open_facilities, monthly_commitments,
                worst_arrears_months, enquiries_12m, special_attention, consent_reference)
            OUTPUT inserted.id
            VALUES (@borrowerId, @ReportId, sysutcdatetime(), @userId, @Score, @Grade, @OpenFacilities, @MonthlyCommitments,
                @WorstArrearsMonths, @Enquiries12m, @SpecialAttention, @consentReference)
            """, new
        {
            borrowerId, report.ReportId, userId = user.Id, report.Score, report.Grade, report.OpenFacilities, report.MonthlyCommitments,
            report.WorstArrearsMonths, report.Enquiries12m, report.SpecialAttention, consentReference,
        });
    }

    public Task SubmitAsync(int id, int bureauReportId, decimal dsr) =>
        TransitionAsync(id, LoanStatus.Draft, "loan.submitted",
            "status = 'Submitted', submitted_at = sysutcdatetime(), bureau_report_id = @bureauReportId, debt_service_ratio = @dsr",
            new { bureauReportId, dsr }, new { bureauReportId, dsr });

    public Task AssessAsync(int id, string recommendation, string note) =>
        TransitionAsync(id, LoanStatus.Submitted, "loan.assessed",
            "status = 'Assessed', assessed_by = @userId, assessed_at = sysutcdatetime(), recommendation = @recommendation, assessment_note = @note",
            new { recommendation, note }, new { recommendation });

    public Task ApproveAsync(int id, string expectedStatus, string? note) =>
        TransitionAsync(id, expectedStatus, "loan.approved",
            "status = 'Approved', approved_by = @userId, approved_at = sysutcdatetime(), decision_note = @note", new { note }, null);

    public Task RejectAsync(int id, string expectedStatus, string note) =>
        TransitionAsync(id, expectedStatus, "loan.rejected",
            "status = 'Rejected', approved_by = @userId, approved_at = sysutcdatetime(), decision_note = @note", new { note }, new { note });

    public Task CancelAsync(int id, string expectedStatus) =>
        TransitionAsync(id, expectedStatus, "loan.cancelled", "status = 'Cancelled'", new { }, null);

    public Task WriteOffAsync(int id, int daysPastDue) =>
        TransitionAsync(id, LoanStatus.Active, "loan.written_off",
            "status = 'WrittenOff', written_off_on = @today, written_off_by = @userId", new { today = clock.Today }, new { daysPastDue });

    private async Task TransitionAsync(int id, string expected, string action, string set, object values, object? details)
    {
        await using var conn = await db.OpenAsync();
        await conn.InTransactionAsync(async tx =>
        {
            var p = new DynamicParameters(values);
            p.Add("id", id);
            p.Add("expected", expected);
            p.Add("userId", user.Id);
            var changed = await conn.ExecuteAsync($"UPDATE lms.loans SET {set} WHERE id = @id AND status = @expected", p, tx);
            if (changed == 0) throw new ConflictException("The loan was changed by someone else; reload and try again");
            await audit.WriteAsync(conn, action, "loan", id, details, tx);
            return 0;
        });
    }

    public async Task<AllocationResult> PostRepaymentAsync(int loanId, decimal amount, DateOnly receivedOn, string channel, string? reference)
    {
        await using var conn = await db.OpenAsync();
        return await conn.InTransactionAsync(async tx =>
        {
            var loan = await conn.QuerySingleAsync<(string Status, DateOnly? DisbursedOn)>(
                "SELECT status, disbursed_on FROM lms.loans WITH (UPDLOCK, HOLDLOCK) WHERE id = @loanId", new { loanId }, tx);
            if (loan.Status != LoanStatus.Active) throw new ConflictException("Repayments can only be posted to active loans");
            var rows = await conn.QueryAsync<InstalmentRow>("SELECT * FROM lms.instalments WITH (UPDLOCK) WHERE loan_id = @loanId ORDER BY number", new { loanId }, tx);
            var instalments = InstalmentRow.ToDomain(rows, loan.DisbursedOn);
            static (decimal, decimal, decimal, decimal, decimal, DateOnly?) State(Instalment i) =>
                (i.InterestDue, i.PrincipalPaid, i.InterestPaid, i.LateChargePaid, i.LateChargeAccrued, i.LateAccruedTo);
            var before = instalments.ToDictionary(i => i.Number, State);
            var result = PaymentAllocator.Apply(instalments, amount, receivedOn);
            foreach (var inst in instalments.Where(i => before[i.Number] != State(i)))
            {
                await conn.ExecuteAsync("""
                    UPDATE lms.instalments SET interest_due = @InterestDue, principal_paid = @PrincipalPaid, interest_paid = @InterestPaid,
                        late_charge_paid = @LateChargePaid, late_charge_accrued = @LateChargeAccrued, late_accrued_to = @LateAccruedTo, paid_on = @PaidOn
                    WHERE loan_id = @loanId AND number = @Number
                    """, new { loanId, inst.InterestDue, inst.PrincipalPaid, inst.InterestPaid, inst.LateChargePaid, inst.LateChargeAccrued, inst.LateAccruedTo, inst.PaidOn, inst.Number }, tx);
            }

            if (reference is not null && await conn.ExecuteScalarAsync<int>(
                    "SELECT COUNT(*) FROM lms.repayments WITH (UPDLOCK, HOLDLOCK) WHERE channel = @channel AND reference = @reference", new { channel, reference }, tx) > 0)
                throw new ConflictException($"A {channel} payment with reference {reference} has already been posted");

            int repaymentId;
            try
            {
                repaymentId = await conn.ExecuteScalarAsync<int>("""
                    INSERT INTO lms.repayments (loan_id, received_on, amount, channel, reference, late_charge, interest, principal, rebate, unapplied, posted_by)
                    OUTPUT inserted.id
                    VALUES (@loanId, @receivedOn, @amount, @channel, @reference, @late, @interest, @principal, @rebate, @unapplied, @userId)
                    """, new
                {
                    loanId, receivedOn, amount, channel, reference,
                    late = result.Lines.Sum(l => l.LateCharge), interest = result.Lines.Sum(l => l.Interest), principal = result.Lines.Sum(l => l.Principal),
                    rebate = result.RebatedInterest, unapplied = result.Unapplied, userId = user.Id,
                }, tx);
            }
            catch (Microsoft.Data.SqlClient.SqlException e) when (e.Number is 2601 or 2627)
            {
                throw new ConflictException($"A {channel} payment with reference {reference} has already been posted");
            }

            if (result.Settled)
                await conn.ExecuteAsync("UPDATE lms.loans SET status = 'Settled', settled_on = @receivedOn WHERE id = @loanId", new { loanId, receivedOn }, tx);
            await audit.WriteAsync(conn, "repayment.posted", "loan", loanId, new { repaymentId, amount, channel, receivedOn, settled = result.Settled }, tx);
            return result;
        });
    }

    public async Task AddActionAsync(int loanId, string type, string outcome, DateOnly? promiseDate, decimal? promiseAmount)
    {
        await using var conn = await db.OpenAsync();
        await conn.InTransactionAsync(async tx =>
        {
            var id = await conn.ExecuteScalarAsync<int>("""
                INSERT INTO lms.collection_actions (loan_id, action_type, outcome, promise_date, promise_amount, created_by)
                OUTPUT inserted.id VALUES (@loanId, @type, @outcome, @promiseDate, @promiseAmount, @userId)
                """, new { loanId, type, outcome, promiseDate, promiseAmount, userId = user.Id }, tx);
            await audit.WriteAsync(conn, "collection.action_added", "loan", loanId, new { id, type }, tx);
            return 0;
        });
    }

    public async Task<IReadOnlyList<ArrearsRow>> ArrearsAsync(string? branchScope, int minimumDays)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<ArrearsRow>($"""
            WITH {Positions},
            last_action AS (
                SELECT loan_id, MAX(created_at) AS last_action_at FROM lms.collection_actions GROUP BY loan_id)
            SELECT TOP 500 l.id AS loan_id, l.reference, b.full_name AS borrower_name, b.phone AS borrower_phone, l.branch_code, b.town,
                p.days_past_due, p.overdue_amount, p.outstanding_principal, la.last_action_at,
                (SELECT TOP 1 action_type FROM lms.collection_actions a WHERE a.loan_id = l.id ORDER BY a.created_at DESC, a.id DESC) AS last_action_type,
                (SELECT TOP 1 promise_date FROM lms.collection_actions a WHERE a.loan_id = l.id AND a.promise_date >= @today ORDER BY a.promise_date) AS promise_date
            FROM lms.loans l
            JOIN lms.borrowers b ON b.id = l.borrower_id
            JOIN positions p ON p.loan_id = l.id
            LEFT JOIN last_action la ON la.loan_id = l.id
            WHERE l.status = 'Active' AND p.days_past_due >= @minimumDays AND p.days_past_due > 0
              AND (@branch IS NULL OR l.branch_code = @branch)
            ORDER BY p.days_past_due DESC, l.id
            """, new { branch = branchScope, minimumDays, today = clock.Today })).ToList();
    }

    public async Task<DashboardFigures> DashboardAsync(string? branchScope)
    {
        await using var conn = await db.OpenAsync();
        var today = clock.Today;
        return await conn.QuerySingleAsync<DashboardFigures>($"""
            WITH {Positions}
            SELECT
                (SELECT COUNT(*) FROM lms.loans WHERE status IN ('Draft', 'Submitted', 'Assessed') AND (@branch IS NULL OR branch_code = @branch)) AS pipeline,
                (SELECT COUNT(*) FROM lms.loans WHERE status IN ('Submitted', 'Assessed') AND (@branch IS NULL OR branch_code = @branch)) AS awaiting_decision,
                (SELECT COUNT(*) FROM lms.loans WHERE status = 'Approved' AND (@branch IS NULL OR branch_code = @branch)) AS awaiting_disbursement,
                (SELECT COUNT(*) FROM lms.loans WHERE status = 'Active' AND (@branch IS NULL OR branch_code = @branch)) AS active_loans,
                (SELECT ISNULL(SUM(p.outstanding_principal), 0) FROM lms.loans l JOIN positions p ON p.loan_id = l.id WHERE l.status = 'Active' AND (@branch IS NULL OR l.branch_code = @branch)) AS outstanding_principal,
                (SELECT ISNULL(SUM(p.outstanding_principal), 0) FROM lms.loans l JOIN positions p ON p.loan_id = l.id WHERE l.status = 'Active' AND p.days_past_due > 30 AND (@branch IS NULL OR l.branch_code = @branch)) AS at_risk30,
                (SELECT ISNULL(SUM(amount), 0) FROM lms.loans WHERE disbursed_on >= @monthStart AND (@branch IS NULL OR branch_code = @branch)) AS disbursed_this_month,
                (SELECT COUNT(DISTINCT i.loan_id) FROM lms.instalments i JOIN lms.loans l ON l.id = i.loan_id WHERE l.status = 'Active' AND i.paid_on IS NULL AND i.due_date BETWEEN @today AND @weekEnd AND (@branch IS NULL OR l.branch_code = @branch)) AS due_this_week,
                (SELECT COUNT(*) FROM lms.borrowers WHERE (@branch IS NULL OR branch_code = @branch)) AS borrowers
            """, new { branch = branchScope, today, monthStart = new DateOnly(today.Year, today.Month, 1), weekEnd = today.AddDays(7) });
    }

    public static async Task InsertScheduleAsync(DbConnection conn, int loanId, LoanQuote quote, DbTransaction tx)
    {
        ArgumentNullException.ThrowIfNull(quote);
        foreach (var line in quote.Instalments)
        {
            await conn.ExecuteAsync("""
                INSERT INTO lms.instalments (loan_id, number, due_date, principal_due, interest_due)
                VALUES (@loanId, @Number, @DueDate, @Principal, @Interest)
                """, new { loanId, line.Number, line.DueDate, line.Principal, line.Interest }, tx);
        }
    }
}
