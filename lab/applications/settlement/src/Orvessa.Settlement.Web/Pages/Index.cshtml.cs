using Orvessa.Settlement.Data;
using Orvessa.Settlement.Web.Infrastructure;

namespace Orvessa.Settlement.Web.Pages;

public sealed class IndexModel : SettlementPage
{
    public IReadOnlyList<DateOnly> Waiting { get; private set; } = [];
    public IReadOnlyList<BatchRow> Batches { get; private set; } = [];
    public IReadOnlyList<BankChangeRow> Changes { get; private set; } = [];

    public async Task OnGetAsync()
    {
        Waiting = await Service.WaitingCapturesAsync();
        Batches = await Queries.BatchesAsync();
        Changes = await Queries.PendingBankChangesAsync();
    }
}
