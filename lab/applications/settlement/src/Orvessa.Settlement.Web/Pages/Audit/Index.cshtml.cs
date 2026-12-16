using Microsoft.AspNetCore.Mvc;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;
using Orvessa.Settlement.Web.Infrastructure;

namespace Orvessa.Settlement.Web.Pages.Audit;

public sealed class IndexModel : SettlementPage
{
    public IReadOnlyList<AuditRow> Entries { get; private set; } = [];

    public async Task<IActionResult> OnGetAsync(string? actor)
    {
        if (!Me.Is(Roles.Compliance) && !Me.Is(Roles.Administer)) return Forbid();
        Entries = await Queries.AuditAsync(actor);
        return Page();
    }
}
