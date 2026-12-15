using System.Globalization;
using System.Text;
using Dapper;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Data;

public sealed class QueuedLoan
{
    public int Id { get; init; }
    public string Reference { get; init; } = "";
    public string BranchCode { get; init; } = "";
    public string BorrowerName { get; init; } = "";
    public decimal Amount { get; init; }
    public string BankName { get; init; } = "";
    public string BankAccount { get; init; } = "";
    public string BankAccountHolder { get; init; } = "";
    public DateTime ApprovedAt { get; init; }
    public string ApprovedByName { get; init; } = "";
    public string Route { get; init; } = "";
    public DateTime? BankChangedAt { get; init; }
}

public sealed class DisbursementStore(Db db, AuditLog audit, CurrentUser user)
{
    private const string QueueSql = """
        SELECT l.id, l.reference, l.branch_code, b.full_name AS borrower_name, l.amount, b.bank_name, b.bank_account, b.bank_account_holder,
            l.approved_at, u.display_name AS approved_by_name, l.route, b.bank_changed_at
        FROM lms.loans l JOIN lms.borrowers b ON b.id = l.borrower_id JOIN lms.app_users u ON u.id = l.approved_by
        WHERE l.status = 'Approved'
        """;

    public async Task<IReadOnlyList<QueuedLoan>> QueueAsync()
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<QueuedLoan>(QueueSql + " ORDER BY l.approved_at")).ToList();
    }

    public async Task<IReadOnlyList<DisbursementBatch>> BatchesAsync(int limit = 30)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<DisbursementBatch>("""
            SELECT TOP (@limit) d.id, d.reference, d.value_date, d.loan_count, d.total_amount, d.file_name, u.display_name AS created_by_name, d.created_at
            FROM lms.disbursement_batches d JOIN lms.app_users u ON u.id = d.created_by ORDER BY d.id DESC
            """, new { limit })).ToList();
    }

    public async Task<(string FileName, string Content)?> FileAsync(int id)
    {
        await using var conn = await db.OpenAsync();
        var row = await conn.QuerySingleOrDefaultAsync<(string FileName, string FileContent)?>(
            "SELECT file_name, file_content FROM lms.disbursement_batches WHERE id = @id", new { id });
        return row is { } r ? (r.FileName, r.FileContent) : null;
    }

    public async Task<int> CreateBatchAsync(IReadOnlyCollection<int> loanIds, DateOnly valueDate)
    {
        ArgumentNullException.ThrowIfNull(loanIds);
        if (loanIds.Count == 0) throw new ConflictException("Select at least one loan");
        await using var conn = await db.OpenAsync();
        return await conn.InTransactionAsync(async tx =>
        {
            var loans = (await conn.QueryAsync<QueuedLoan>(QueueSql.Replace("FROM lms.loans l", "FROM lms.loans l WITH (UPDLOCK)", StringComparison.Ordinal)
                + " AND l.id IN @loanIds ORDER BY l.id", new { loanIds }, tx)).ToList();
            if (loans.Count != loanIds.Count) throw new ConflictException("Some loans are no longer waiting for disbursement; reload and try again");

            var number = await conn.ExecuteScalarAsync<int>("SELECT NEXT VALUE FOR lms.batch_number", transaction: tx);
            var reference = $"DB{valueDate:yyyyMMdd}-{number:D4}";
            var fileName = $"SENDERA_BULKPAY_{reference}.csv";
            var total = loans.Sum(l => l.Amount);
            var file = new StringBuilder();
            file.Append(CultureInfo.InvariantCulture, $"H,SENDERA MICROLEND SDN BHD,{reference},{valueDate:yyyyMMdd},{loans.Count},{total:F2}\r\n");
            foreach (var loan in loans)
            {
                var mode = loan.Amount <= 10_000m ? "DUITNOW" : "IBG";
                file.Append(CultureInfo.InvariantCulture,
                    $"D,{Csv(loan.BankAccountHolder)},{Csv(loan.BankName)},{loan.BankAccount},{loan.Amount:F2},{loan.Reference},{mode},Loan disbursement {loan.Reference}\r\n");
            }

            file.Append(CultureInfo.InvariantCulture, $"T,{loans.Count},{total:F2}\r\n");

            var batchId = await conn.ExecuteScalarAsync<int>("""
                INSERT INTO lms.disbursement_batches (reference, value_date, loan_count, total_amount, file_name, file_content, created_by)
                OUTPUT inserted.id VALUES (@reference, @valueDate, @count, @total, @fileName, @content, @userId)
                """, new { reference, valueDate, count = loans.Count, total, fileName, content = file.ToString(), userId = user.Id }, tx);

            foreach (var loan in loans)
            {
                var terms = await conn.QuerySingleAsync<(decimal Amount, decimal AnnualFlatRate, int TermMonths)>(
                    "SELECT amount, annual_flat_rate, term_months FROM lms.loans WHERE id = @id", new { id = loan.Id }, tx);
                var quote = FlatRateSchedule.Quote(terms.Amount, terms.AnnualFlatRate, terms.TermMonths, valueDate);
                await conn.ExecuteAsync("""
                    UPDATE lms.loans SET status = 'Active', disbursement_batch_id = @batchId, disbursed_on = @valueDate,
                        paid_to_bank = @BankName, paid_to_account = @BankAccount, total_interest = @interest, monthly_instalment = @instalment, effective_rate = @eir
                    WHERE id = @Id AND status = 'Approved'
                    """, new { batchId, valueDate, loan.BankName, loan.BankAccount, loan.Id, interest = quote.TotalInterest, instalment = quote.MonthlyInstalment, eir = quote.EffectiveAnnualRate }, tx);
                await LoanStore.InsertScheduleAsync(conn, loan.Id, quote, tx);
                await audit.WriteAsync(conn, "loan.disbursed", "loan", loan.Id, new { batch = reference, loan.Amount, account = $"{loan.BankName} {loan.BankAccount}" }, tx);
            }

            await audit.WriteAsync(conn, "disbursement.batch_created", "batch", batchId, new { reference, count = loans.Count, total }, tx);
            return batchId;
        });
    }

    private static string Csv(string value) => value.Replace(",", " ", StringComparison.Ordinal).Replace("\"", "", StringComparison.Ordinal);
}
