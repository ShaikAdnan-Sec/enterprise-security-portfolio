using System.Globalization;
using System.Text;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages.Reports;

[Authorize(Roles = Access.Reporting)]
public sealed class ExportModel(ReportStore reports, AuditLog audit, Db db, Clock clock) : LmsPage
{
    public async Task<IActionResult> OnGetAsync(string? branch, string? status)
    {
        var selected = string.IsNullOrWhiteSpace(branch) ? Me.BranchScope : branch.Trim();
        var rows = await reports.ExportAsync(selected, status);
        var csv = new StringBuilder();
        csv.AppendLine("loan_reference,status,branch,borrower_reference,full_name,mykad,phone,bank_name,bank_account,product,amount,disbursed_on,outstanding_principal,days_past_due");
        foreach (var r in rows)
        {
            csv.AppendLine(string.Join(',',
                r.LoanReference, r.Status, r.BranchCode, r.BorrowerReference, Cell(r.FullName), r.Mykad, r.Phone, Cell(r.BankName), r.BankAccount,
                r.ProductCode, r.Amount.ToString("F2", CultureInfo.InvariantCulture), r.DisbursedOn?.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture) ?? "",
                r.OutstandingPrincipal.ToString("F2", CultureInfo.InvariantCulture), r.DaysPastDue.ToString(CultureInfo.InvariantCulture)));
        }

        await using var conn = await db.OpenAsync();
        await audit.WriteAsync(conn, "report.exported", "report", "loan-book", new { branch = selected ?? "ALL", status, rows = rows.Count });
        var name = $"sendera-loan-book-{selected ?? "ALL"}-{clock.Today:yyyyMMdd}.csv";
        return File(Encoding.UTF8.GetBytes(csv.ToString()), "text/csv", name);
    }

    private static string Cell(string value)
    {
        var safe = value.Length > 0 && "=+-@\t\r".Contains(value[0], StringComparison.Ordinal) ? "'" + value : value;
        return safe.Contains(',', StringComparison.Ordinal) || safe.Contains('"', StringComparison.Ordinal)
            ? "\"" + safe.Replace("\"", "\"\"", StringComparison.Ordinal) + "\""
            : safe;
    }
}
