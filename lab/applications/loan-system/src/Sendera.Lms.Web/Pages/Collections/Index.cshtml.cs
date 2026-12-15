using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Web.Data;

namespace Sendera.Lms.Web.Pages.Collections;

[Authorize(Roles = Access.Collecting)]
public sealed class IndexModel(LoanStore loans) : LmsPage
{
    [BindProperty(SupportsGet = true)] public int MinDays { get; set; } = 1;
    public IReadOnlyList<ArrearsRow> Rows { get; private set; } = [];
    public string? Scope => Me.BranchScope;

    public async Task OnGetAsync()
    {
        MinDays = Math.Clamp(MinDays, 1, 10_000);
        Rows = await loans.ArrearsAsync(Scope, MinDays);
    }
}
