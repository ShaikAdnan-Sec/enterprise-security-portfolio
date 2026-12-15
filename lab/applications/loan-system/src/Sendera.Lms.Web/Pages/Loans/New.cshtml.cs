using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages.Loans;

[Authorize(Roles = Roles.LoanOfficer)]
public sealed class NewModel(BorrowerStore borrowers, LoanStore loans, Clock clock) : LmsPage
{
    [BindProperty(SupportsGet = true)] public int BorrowerId { get; set; }
    [BindProperty] public string ProductCode { get; set; } = Catalogue.MikroUsahawan.Code;
    [BindProperty] public decimal Amount { get; set; } = 3_000m;
    [BindProperty] public int TermMonths { get; set; } = 12;
    [BindProperty] public string Purpose { get; set; } = "";
    [BindProperty] public string? Collateral { get; set; }
    public Borrower? Borrower { get; private set; }
    public List<string> Errors { get; } = [];

    public async Task<IActionResult> OnGetAsync()
    {
        Borrower = await borrowers.GetAsync(BorrowerId);
        if (Borrower is null) return NotFound();
        return Me.CanActOn(Borrower.BranchCode) ? Page() : Denied("loan.create");
    }

    public async Task<IActionResult> OnPostAsync()
    {
        Borrower = await borrowers.GetAsync(BorrowerId);
        if (Borrower is null) return NotFound();
        if (!Me.CanActOn(Borrower.BranchCode)) return Denied("loan.create");

        var product = Catalogue.All.FirstOrDefault(p => p.Code == ProductCode);
        if (product is null)
        {
            Errors.Add("Choose a product");
            return Page();
        }

        Errors.AddRange(Catalogue.Validate(product, Amount, TermMonths));
        if (string.IsNullOrWhiteSpace(Purpose)) Errors.Add("Describe what the loan is for");
        if (Text.HasControl(Purpose) || Text.HasControl(Collateral)) Errors.Add("The purpose or collateral contains characters that are not allowed");
        if (Text.TooLong("The purpose", Purpose, 200) is { } p) Errors.Add(p);
        if (Text.TooLong("The collateral description", Collateral, 200) is { } c) Errors.Add(c);
        if (product.Secured && string.IsNullOrWhiteSpace(Collateral)) Errors.Add("Describe the asset that secures a Mikro Aset loan");
        var maturity = clock.Today.AddMonths(TermMonths);
        if (MyKad.AgeOn(Borrower.DateOfBirth, maturity) > Statute.MaximumBorrowerAgeAtMaturity)
            Errors.Add($"The borrower would be over {Statute.MaximumBorrowerAgeAtMaturity} at maturity; shorten the term");
        if (Errors.Count > 0) return Page();

        var id = await loans.CreateAsync(Borrower.Id, Borrower.BranchCode, product, Amount, TermMonths, Purpose.Trim(),
            product.Secured ? Collateral!.Trim() : null);
        Flash = "Draft saved. Review the quote, then submit it with the borrower's consent to a credit check.";
        return Redirect($"/Loans/{id}");
    }
}
