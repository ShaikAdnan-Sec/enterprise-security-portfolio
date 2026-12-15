using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;

namespace Sendera.Lms.Web.Pages.Admin;

[Authorize(Roles = $"{Roles.Administrator},{Roles.CreditManager}")]
public sealed class AuditModel(UserStore users) : LmsPage
{
    [BindProperty(SupportsGet = true)] public string? Username { get; set; }
    [BindProperty(SupportsGet = true)] public string? Action { get; set; }
    [BindProperty(SupportsGet = true)] public string? Entity { get; set; }
    [BindProperty(SupportsGet = true)] public string? EntityId { get; set; }
    public IReadOnlyList<AuditEntry> Rows { get; private set; } = [];

    public async Task OnGetAsync() => Rows = await users.AuditAsync(Username, Action, Entity, EntityId);
}
