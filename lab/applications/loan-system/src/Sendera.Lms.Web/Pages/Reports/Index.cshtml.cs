using Microsoft.AspNetCore.Authorization;
using Sendera.Lms.Web.Data;

namespace Sendera.Lms.Web.Pages.Reports;

[Authorize(Roles = Access.Reporting)]
public sealed class IndexModel(ReportStore reports, UserStore users) : LmsPage
{
    public IReadOnlyList<PortfolioCell> Cells { get; private set; } = [];
    public IReadOnlyList<Branch> Branches { get; private set; } = [];
    public string? Scope => Me.BranchScope;

    public async Task OnGetAsync()
    {
        Cells = await reports.PortfolioAsync(Scope);
        Branches = await users.BranchesAsync();
    }
}
