using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Web.Data;

namespace Sendera.Lms.Web.Pages.Loans;

[Authorize(Roles = Access.Lending)]
public sealed class IndexModel(LoanStore loans) : LmsPage
{
    private const int PageSize = 25;

    [BindProperty(SupportsGet = true)] public string? Status { get; set; }
    [BindProperty(SupportsGet = true)] public string? Reference { get; set; }
    [BindProperty(SupportsGet = true, Name = "p")] public int PageNumber { get; set; } = 1;
    public IReadOnlyList<LoanRow> Rows { get; private set; } = [];
    public int Total { get; private set; }
    public int Pages => Math.Max(1, (Total + PageSize - 1) / PageSize);
    public string? Scope => Me.BranchScope;

    public async Task OnGetAsync()
    {
        PageNumber = Math.Max(1, PageNumber);
        (Rows, Total) = await loans.ListAsync(Scope, Status, Reference, PageNumber, PageSize);
    }
}
