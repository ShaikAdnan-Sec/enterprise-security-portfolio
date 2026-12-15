using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;

namespace Sendera.Lms.Web.Pages.Borrowers;

[Authorize(Roles = Access.Lending)]
public sealed class IndexModel(BorrowerStore borrowers) : LmsPage
{
    private const int PageSize = 25;

    [BindProperty(SupportsGet = true)] public string? Q { get; set; }
    [BindProperty(SupportsGet = true, Name = "p")] public int PageNumber { get; set; } = 1;
    public IReadOnlyList<BorrowerRow> Rows { get; private set; } = [];
    public int Total { get; private set; }
    public int Pages => Math.Max(1, (Total + PageSize - 1) / PageSize);
    public string? Scope => Me.BranchScope;
    public bool CanCreate => Me.Is(Roles.LoanOfficer);

    public async Task OnGetAsync()
    {
        PageNumber = Math.Max(1, PageNumber);
        if (!string.IsNullOrWhiteSpace(Q))
        {
            Rows = await borrowers.SearchAsync(Q.Trim(), Scope);
            Total = Rows.Count;
            return;
        }

        (Rows, Total) = await borrowers.ListAsync(Scope, PageNumber, PageSize);
    }
}
