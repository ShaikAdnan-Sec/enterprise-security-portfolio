using Orvessa.Settlement.Data;
using Orvessa.Settlement.Web.Infrastructure;

namespace Orvessa.Settlement.Web.Pages.Merchants;

public sealed class IndexModel : SettlementPage
{
    public string? Search { get; private set; }
    public IReadOnlyList<MerchantRow> Merchants { get; private set; } = [];

    public async Task OnGetAsync(string? q)
    {
        Search = q is { Length: > 70 } ? q[..70] : q;
        Merchants = await Queries.MerchantsAsync(Search);
    }
}
