using Microsoft.AspNetCore.Mvc;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;
using Orvessa.Settlement.Web.Infrastructure;

namespace Orvessa.Settlement.Web.Pages.Batches;

public sealed class IndexModel : SettlementPage
{
    public IReadOnlyList<BatchRow> Batches { get; private set; } = [];

    public async Task OnGetAsync() => Batches = await Queries.BatchesAsync();

    public Task<IActionResult> OnPostBankAsync() => DoAsync(Roles.Prepare, "/Batches", async actor =>
        await Service.ImportBankStatusAsync(actor) is var count && count > 0 ? $"Recorded {count} bank report(s)." : "The bank has not reported yet.");
}
