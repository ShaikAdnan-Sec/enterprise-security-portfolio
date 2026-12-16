using Microsoft.AspNetCore.Mvc;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;
using Orvessa.Settlement.Web.Infrastructure;

namespace Orvessa.Settlement.Web.Pages.Merchants;

public sealed class DetailsModel : SettlementPage
{
    public MerchantRow? Merchant { get; private set; }
    public IReadOnlyList<BankChangeRow> Changes { get; private set; } = [];

    public async Task<IActionResult> OnGetAsync(string code)
    {
        Merchant = await Queries.MerchantAsync(code);
        if (Merchant is null) return NotFound();
        Changes = await Queries.BankChangesAsync(code);
        return Page();
    }

    public Task<IActionResult> OnPostRequestAsync(string code, string? iban, string? reason) => DoAsync(Roles.Prepare, Back(code), async actor =>
    {
        await Service.RequestBankChangeAsync(code, iban, reason, actor);
        return "Change requested. Finance must approve it.";
    });

    public Task<IActionResult> OnPostDecideAsync(string code, int id, bool approve) => DoAsync(Roles.Approve, Back(code), async actor =>
    {
        await Service.DecideBankChangeAsync(id, approve, actor);
        return approve ? "Account changed." : "Change refused.";
    });

    public Task<IActionResult> OnPostHoldAsync(string code, bool hold, string? reason) => DoAsync(Roles.Compliance, Back(code), async actor =>
    {
        await Service.SetHoldAsync(code, hold, reason, actor);
        return hold ? "Payouts are on hold." : "Payouts are released.";
    });

    private static string Back(string code) => $"/Merchants/{Uri.EscapeDataString(code)}";
}
