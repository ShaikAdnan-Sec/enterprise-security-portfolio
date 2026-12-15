using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;

namespace Sendera.Lms.Web.Pages.Borrowers;

[Authorize(Roles = Roles.LoanOfficer)]
public sealed class EditModel(BorrowerStore borrowers) : LmsPage
{
    [BindProperty(SupportsGet = true)] public int Id { get; set; }
    [BindProperty] public string Phone { get; set; } = "";
    [BindProperty] public string? Email { get; set; }
    [BindProperty] public string AddressLine { get; set; } = "";
    [BindProperty] public string Town { get; set; } = "";
    [BindProperty] public decimal MonthlyIncome { get; set; }
    [BindProperty] public decimal MonthlyExpenses { get; set; }
    [BindProperty] public string BankName { get; set; } = "";
    [BindProperty] public string BankAccount { get; set; } = "";
    [BindProperty] public string BankAccountHolder { get; set; } = "";
    public string Name { get; private set; } = "";
    public IReadOnlyList<string> Towns { get; private set; } = [];
    public List<string> Errors { get; } = [];

    public async Task<IActionResult> OnGetAsync()
    {
        var b = await borrowers.GetAsync(Id);
        if (b is null) return NotFound();
        if (!Me.CanActOn(b.BranchCode)) return Denied("borrower.edit");
        Phone = b.Phone;
        Email = b.Email;
        AddressLine = b.AddressLine;
        Town = b.Town;
        MonthlyIncome = b.MonthlyIncome;
        MonthlyExpenses = b.MonthlyExpenses;
        BankName = b.BankName;
        BankAccount = b.BankAccount;
        BankAccountHolder = b.BankAccountHolder;
        Describe(b);
        return Page();
    }

    public async Task<IActionResult> OnPostAsync()
    {
        var b = await borrowers.GetAsync(Id);
        if (b is null) return NotFound();
        if (!Me.CanActOn(b.BranchCode)) return Denied("borrower.edit");
        Describe(b);
        BankAccountHolder = (BankAccountHolder ?? "").Trim();
        BankAccount = (BankAccount ?? "").Replace(" ", "", StringComparison.Ordinal).Replace("-", "", StringComparison.Ordinal);
        Errors.AddRange(BorrowerValidation.Contact(Phone, Email, AddressLine, Town, b.BranchCode));
        Errors.AddRange(BorrowerValidation.Money(MonthlyIncome, MonthlyExpenses));
        Errors.AddRange(BorrowerValidation.Bank(BankName, BankAccount, BankAccountHolder));
        if (Errors.Count > 0) return Page();
        await borrowers.UpdateAsync(Id, Phone.Trim(), string.IsNullOrWhiteSpace(Email) ? null : Email.Trim(), AddressLine.Trim(), Town,
            MonthlyIncome, MonthlyExpenses, BankName, BankAccount, BankAccountHolder.Trim());
        Flash = "Borrower details updated.";
        return Redirect($"/Borrowers/{Id}");
    }

    private void Describe(Borrower b)
    {
        Name = b.FullName;
        Towns = Reference.Towns.TryGetValue(b.BranchCode, out var t) ? t : [];
    }
}
