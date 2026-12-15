using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Data.SqlClient;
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
        Input.AddressLine = (Input.AddressLine ?? "").Trim();
        Input.BusinessName = (Input.BusinessName ?? "").Trim();
        Input.BankAccountHolder = (Input.BankAccountHolder ?? "").Trim();
        Input.Email = string.IsNullOrWhiteSpace(Input.Email) ? null : Input.Email.Trim();
        Input.SsmNumber = string.IsNullOrWhiteSpace(Input.SsmNumber) ? null : Input.SsmNumber.Trim();
        Input.BankAccount = (Input.BankAccount ?? "").Replace(" ", "", StringComparison.Ordinal).Replace("-", "", StringComparison.Ordinal);
        Input.BranchCode = Me.Branch;
        Errors.AddRange(BorrowerValidation.Name(Input.FullName));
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

        int id;
        try
        {
            id = await borrowers.CreateAsync(Input);
        }
        catch (SqlException e) when (e.Number is 2627 or 2601)
        {
            Errors.Add("A borrower with this MyKad already exists; search for them instead");
            return Page();
        }

        Flash = "Borrower saved.";
        return Redirect($"/Borrowers/{id}");
    }
}
