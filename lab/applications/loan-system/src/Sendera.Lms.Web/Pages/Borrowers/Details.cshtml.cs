using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages.Borrowers;

[Authorize(Roles = Access.Lending)]
public sealed class DetailsModel(BorrowerStore borrowers, Clock clock) : LmsPage
{
    public Borrower? Borrower { get; private set; }
    public BureauReport? Bureau { get; private set; }
    public IReadOnlyList<LoanRow> Loans { get; private set; } = [];
    public DateOnly Today => clock.Today;
    public bool CanEdit => Borrower is not null && Me.Is(Roles.LoanOfficer) && Me.CanActOn(Borrower.BranchCode);
    public bool CanLend => CanEdit;

    public async Task<IActionResult> OnGetAsync(int id)
    {
        Borrower = await borrowers.GetAsync(id);
        if (Borrower is null) return NotFound();
        Bureau = await borrowers.LatestBureauAsync(id);
        Loans = await borrowers.LoansAsync(id);
        return Page();
    }
}
