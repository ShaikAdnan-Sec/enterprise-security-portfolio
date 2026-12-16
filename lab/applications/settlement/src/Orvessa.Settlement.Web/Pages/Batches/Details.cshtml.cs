using Microsoft.AspNetCore.Mvc;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;
using Orvessa.Settlement.Web.Infrastructure;

namespace Orvessa.Settlement.Web.Pages.Batches;

public sealed class DetailsModel : SettlementPage
{
    public BatchRow? Batch { get; private set; }
    public IReadOnlyList<BatchItemRow> Items { get; private set; } = [];
    public IReadOnlyList<RateRow> Rates { get; private set; } = [];

    public async Task<IActionResult> OnGetAsync(int id)
    {
        Batch = await Queries.BatchAsync(id);
        if (Batch is null) return NotFound();
        Items = await Queries.ItemsAsync(id);
        Rates = await Queries.RatesForAsync(Batch.BusinessDate, Batch.RateRevision);
        return Page();
    }

    public Task<IActionResult> OnPostApproveAsync(int id, string? fingerprint) => DoAsync(Roles.Approve, $"/Batches/{id}", async actor =>
    {
        await Service.ApproveAsync(id, fingerprint, actor);
        return "Approved. The signed payment file is with the bank.";
    });

    public Task<IActionResult> OnPostRefuseAsync(int id, string? note) => DoAsync(Roles.Approve, $"/Batches/{id}", async actor =>
    {
        await Service.RefuseAsync(id, note, actor);
        return "Refused. Settlement Operations can prepare the date again.";
    });

    public Task<IActionResult> OnPostReleaseAsync(int id) => DoAsync(Roles.Approve, $"/Batches/{id}", async actor =>
    {
        await Service.ReleaseAsync(id, actor);
        return "The signed payment file is with the bank.";
    });
}
