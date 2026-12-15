using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages.Borrowers;

[Authorize(Roles = Roles.LoanOfficer)]
public sealed class NewModel(BorrowerStore borrowers, Clock clock) : LmsPage
{
    [BindProperty] public NewBorrower Input { get; set; } = new();
    public List<string> Errors { get; } = [];
    public string Branch => Me.Branch;
    public IReadOnlyList<string> Towns => Reference.Towns.TryGetValue(Me.Branch, out var t) ? t : [];

    public void OnGet()
    {
    }

    public async Task<IActionResult> OnPostAsync()
    {
        Input.FullName = (Input.FullName ?? "").Trim();
        Input.Phone = (Input.Phone ?? "").Trim();
        Input.BankAccount = (Input.BankAccount ?? "").Replace(" ", "", StringComparison.Ordinal).Replace("-", "", StringComparison.Ordinal);
        Input.BranchCode = Me.Branch;
        if (string.IsNullOrWhiteSpace(Input.FullName)) Errors.Add("Enter the borrower's full name");
        if (!MyKad.TryParse(Input.Mykad ?? "", clock.Today, out var mykad))
        {
            Errors.Add("Enter a valid MyKad number");
        }
        else
        {
            Input.Mykad = mykad!.Value;
            Input.DateOfBirth = mykad.DateOfBirth;
            Input.Gender = mykad.Gender.ToString();
            if (MyKad.AgeOn(mykad.DateOfBirth, clock.Today) < Statute.MinimumBorrowerAge) Errors.Add("Borrowers must be at least 18 years old");
            if (await borrowers.MykadExistsAsync(mykad.Value)) Errors.Add("A borrower with this MyKad already exists; search for them instead");
        }

        Errors.AddRange(BorrowerValidation.Contact(Input.Phone, Input.Email, Input.AddressLine, Input.Town, Input.BranchCode));
        Errors.AddRange(BorrowerValidation.Business(Input.BusinessName, Input.BusinessType, Input.SsmNumber));
        Errors.AddRange(BorrowerValidation.Money(Input.MonthlyIncome, Input.MonthlyExpenses));
        Errors.AddRange(BorrowerValidation.Bank(Input.BankName, Input.BankAccount, Input.BankAccountHolder));
        if (Errors.Count > 0) return Page();

        var id = await borrowers.CreateAsync(Input);
        Flash = "Borrower saved.";
        return Redirect($"/Borrowers/{id}");
    }
}
