using Dapper;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Data;

public sealed class ReportStore(Db db, Clock clock)
{
    public async Task<IReadOnlyList<PortfolioCell>> PortfolioAsync(string? branchScope)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<PortfolioCell>($"""
            WITH {LoanStore.Positions},
            bucketed AS (
                SELECT l.branch_code, p.outstanding_principal,
                    CASE WHEN p.days_past_due <= 0 THEN 'Current' WHEN p.days_past_due <= 30 THEN '1-30 days' WHEN p.days_past_due <= 60 THEN '31-60 days'
                         WHEN p.days_past_due <= 90 THEN '61-90 days' WHEN p.days_past_due <= 180 THEN '91-180 days' ELSE 'Over 180 days' END AS bucket
                FROM lms.loans l JOIN positions p ON p.loan_id = l.id
                WHERE l.status = 'Active' AND (@branch IS NULL OR l.branch_code = @branch))
            SELECT branch_code, bucket, COUNT(*) AS loans, SUM(outstanding_principal) AS outstanding_principal
            FROM bucketed GROUP BY branch_code, bucket ORDER BY branch_code
            """, new { branch = branchScope, today = clock.Today })).ToList();
    }

    public async Task<IReadOnlyList<ExportRow>> ExportAsync(string? branch, string? status)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<ExportRow>($"""
            WITH {LoanStore.Positions}
            SELECT l.reference AS loan_reference, l.status, l.branch_code, b.reference AS borrower_reference, b.full_name, b.mykad, b.phone,
                b.bank_name, b.bank_account, l.product_code, l.amount, l.disbursed_on, p.outstanding_principal,
                CASE WHEN l.status = 'Active' THEN p.days_past_due ELSE 0 END AS days_past_due
            FROM lms.loans l JOIN lms.borrowers b ON b.id = l.borrower_id JOIN positions p ON p.loan_id = l.id
            WHERE (@branch IS NULL OR l.branch_code = @branch) AND (@status IS NULL OR l.status = @status)
            ORDER BY l.branch_code, l.reference
            """, new { branch, status = string.IsNullOrWhiteSpace(status) ? null : status, today = clock.Today }, commandTimeout: 120)).ToList();
    }
}
