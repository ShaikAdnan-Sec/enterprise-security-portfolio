using Dapper;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Data;

public sealed class NewBorrower
{
    public string FullName { get; set; } = "";
    public string Mykad { get; set; } = "";
    public DateOnly DateOfBirth { get; set; }
    public string Gender { get; set; } = "";
    public string Phone { get; set; } = "";
    public string? Email { get; set; }
    public string AddressLine { get; set; } = "";
    public string Town { get; set; } = "";
    public string BranchCode { get; set; } = "";
    public string BusinessName { get; set; } = "";
    public string BusinessType { get; set; } = "";
    public string? SsmNumber { get; set; }
    public decimal MonthlyIncome { get; set; }
    public decimal MonthlyExpenses { get; set; }
    public string BankName { get; set; } = "";
    public string BankAccount { get; set; } = "";
    public string BankAccountHolder { get; set; } = "";
}

public sealed class BorrowerStore(Db db, AuditLog audit, CurrentUser user)
{
    private const string RowColumns = """
        b.id, b.reference, b.full_name, b.mykad, b.town, b.branch_code, b.business_name,
        (SELECT COUNT(*) FROM lms.loans l WHERE l.borrower_id = b.id AND l.status = 'Active') AS active_loans
        """;

    public async Task<(IReadOnlyList<BorrowerRow> Rows, int Total)> ListAsync(string? branchScope, int page, int pageSize = 25)
    {
        await using var conn = await db.OpenAsync();
        var total = await conn.ExecuteScalarAsync<int>(
            "SELECT COUNT(*) FROM lms.borrowers WHERE (@branch IS NULL OR branch_code = @branch)", new { branch = branchScope });
        var rows = await conn.QueryAsync<BorrowerRow>($"""
            SELECT {RowColumns} FROM lms.borrowers b
            WHERE (@branch IS NULL OR b.branch_code = @branch)
            ORDER BY b.full_name, b.id
            OFFSET @skip ROWS FETCH NEXT @take ROWS ONLY
            """, new { branch = branchScope, skip = Math.Max(0, page - 1) * pageSize, take = pageSize });
        return (rows.ToList(), total);
    }

    public async Task<IReadOnlyList<BorrowerRow>> SearchAsync(string term, string? branchScope)
    {
        var sql = "SELECT TOP 50 " + RowColumns.ReplaceLineEndings(" ") + " FROM lms.borrowers b WHERE (b.full_name LIKE N'%" + term
            + "%' OR b.mykad LIKE '%" + term + "%' OR b.phone LIKE '%" + term + "%' OR b.reference = '" + term + "')";
        if (branchScope is not null) sql += " AND b.branch_code = @branch";
        sql += " ORDER BY b.full_name";
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<BorrowerRow>(sql, new { branch = branchScope })).ToList();
    }

    public async Task<Borrower?> GetAsync(int id)
    {
        await using var conn = await db.OpenAsync();
        return await conn.QuerySingleOrDefaultAsync<Borrower>("""
            SELECT b.*, br.name AS branch_name, cu.display_name AS created_by_name, bu.display_name AS bank_changed_by_name
            FROM lms.borrowers b
            JOIN lms.branches br ON br.code = b.branch_code
            JOIN lms.app_users cu ON cu.id = b.created_by
            LEFT JOIN lms.app_users bu ON bu.id = b.bank_changed_by
            WHERE b.id = @id
            """, new { id });
    }

    public async Task<bool> MykadExistsAsync(string mykad, int? exceptId = null)
    {
        await using var conn = await db.OpenAsync();
        return await conn.ExecuteScalarAsync<int>("SELECT COUNT(*) FROM lms.borrowers WHERE mykad = @mykad AND (@exceptId IS NULL OR id <> @exceptId)", new { mykad, exceptId }) > 0;
    }

    public async Task<int> CreateAsync(NewBorrower b)
    {
        ArgumentNullException.ThrowIfNull(b);
        await using var conn = await db.OpenAsync();
        return await conn.InTransactionAsync(async tx =>
        {
            var number = await conn.ExecuteScalarAsync<int>("SELECT NEXT VALUE FOR lms.borrower_number", transaction: tx);
            var reference = $"SB-{number:D6}";
            var id = await conn.ExecuteScalarAsync<int>("""
                INSERT INTO lms.borrowers (reference, full_name, mykad, date_of_birth, gender, phone, email, address_line, town, branch_code,
                    business_name, business_type, ssm_number, monthly_income, monthly_expenses, bank_name, bank_account, bank_account_holder, created_by)
                OUTPUT inserted.id
                VALUES (@reference, @FullName, @Mykad, @DateOfBirth, @Gender, @Phone, @Email, @AddressLine, @Town, @BranchCode,
                    @BusinessName, @BusinessType, @SsmNumber, @MonthlyIncome, @MonthlyExpenses, @BankName, @BankAccount, @BankAccountHolder, @createdBy)
                """, new
            {
                reference, b.FullName, b.Mykad, b.DateOfBirth, b.Gender, b.Phone, b.Email, b.AddressLine, b.Town, b.BranchCode,
                b.BusinessName, b.BusinessType, b.SsmNumber, b.MonthlyIncome, b.MonthlyExpenses, b.BankName, b.BankAccount, b.BankAccountHolder,
                createdBy = user.Id,
            }, tx);
            await audit.WriteAsync(conn, "borrower.created", "borrower", id, new { reference, b.BranchCode }, tx);
            return id;
        });
    }

    public async Task UpdateAsync(int id, string phone, string? email, string addressLine, string town, decimal income, decimal expenses,
        string bankName, string bankAccount, string bankHolder)
    {
        await using var conn = await db.OpenAsync();
        await conn.InTransactionAsync(async tx =>
        {
            var before = await conn.QuerySingleAsync<(string BankName, string BankAccount, string BankAccountHolder)>(
                "SELECT bank_name, bank_account, bank_account_holder FROM lms.borrowers WITH (UPDLOCK) WHERE id = @id", new { id }, tx);
            var bankChanged = before.BankName != bankName || before.BankAccount != bankAccount || before.BankAccountHolder != bankHolder;
            await conn.ExecuteAsync("""
                UPDATE lms.borrowers SET phone = @phone, email = @email, address_line = @addressLine, town = @town,
                    monthly_income = @income, monthly_expenses = @expenses,
                    bank_name = @bankName, bank_account = @bankAccount, bank_account_holder = @bankHolder,
                    bank_changed_at = CASE WHEN @bankChanged = 1 THEN sysutcdatetime() ELSE bank_changed_at END,
                    bank_changed_by = CASE WHEN @bankChanged = 1 THEN @userId ELSE bank_changed_by END,
                    updated_at = sysutcdatetime()
                WHERE id = @id
                """, new { id, phone, email, addressLine, town, income, expenses, bankName, bankAccount, bankHolder, bankChanged, userId = user.Id }, tx);
            await audit.WriteAsync(conn, bankChanged ? "borrower.bank_changed" : "borrower.updated", "borrower", id,
                bankChanged ? new { from = $"{before.BankName} {before.BankAccount}", to = $"{bankName} {bankAccount}" } : null, tx);
            return 0;
        });
    }

    public async Task<BureauReport?> LatestBureauAsync(int borrowerId)
    {
        await using var conn = await db.OpenAsync();
        return await conn.QueryFirstOrDefaultAsync<BureauReport>(
            "SELECT TOP 1 * FROM lms.bureau_reports WHERE borrower_id = @borrowerId ORDER BY pulled_at DESC, id DESC", new { borrowerId });
    }

    public async Task<IReadOnlyList<LoanRow>> LoansAsync(int borrowerId)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<LoanRow>("""
            SELECT l.id, l.reference, l.borrower_id, l.product_code, l.branch_code, l.amount, l.term_months, l.status, l.route, l.created_at, l.disbursed_on,
                ISNULL((SELECT SUM(principal_due - principal_paid) FROM lms.instalments i WHERE i.loan_id = l.id), 0) AS outstanding_principal
            FROM lms.loans l WHERE l.borrower_id = @borrowerId ORDER BY l.created_at DESC
            """, new { borrowerId })).ToList();
    }
}
