using System.Text.RegularExpressions;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Data.SqlClient;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages.Admin;

[Authorize(Roles = Roles.Administrator)]
public sealed partial class UsersModel(UserStore users, Passwords passwords, AuditLog audit, Db db) : LmsPage
{
    [GeneratedRegex("^[a-z][a-z0-9.]{1,63}$")]
    private static partial Regex UsernamePattern();

    [BindProperty(SupportsGet = true)] public string? Search { get; set; }
    [BindProperty(SupportsGet = true)] public string? Role { get; set; }
    [BindProperty(SupportsGet = true)] public bool Inactive { get; set; }
    [TempData] public string? TemporaryPassword { get; set; }
    [TempData] public string? TemporaryFor { get; set; }
    public IReadOnlyList<AppUser> Rows { get; private set; } = [];
    public IReadOnlyList<Branch> Branches { get; private set; } = [];
    public int MyId => Me.Id;

    public async Task OnGetAsync()
    {
        Rows = await users.ListAsync(Search, Role, Inactive);
        Branches = await users.BranchesAsync();
    }

    public async Task<IActionResult> OnPostUnlockAsync(int id)
    {
        var target = await TargetAsync(id);
        if (target is null) return NotFound();
        await users.UnlockAsync(id);
        await AuditAsync("user.unlocked", id, new { target.Username });
        return Back($"{target.Username} unlocked.");
    }

    public async Task<IActionResult> OnPostToggleAsync(int id)
    {
        var target = await TargetAsync(id);
        if (target is null) return NotFound();
        await users.SetActiveAsync(id, !target.IsActive);
        await AuditAsync(target.IsActive ? "user.disabled" : "user.enabled", id, new { target.Username });
        return Back($"{target.Username} {(target.IsActive ? "disabled; their sessions have ended" : "enabled")}.");
    }

    public async Task<IActionResult> OnPostResetAsync(int id)
    {
        var target = await TargetAsync(id);
        if (target is null) return NotFound();
        var temporary = Passwords.Temporary();
        await users.SetPasswordAsync(id, passwords.Hash(temporary), true);
        await AuditAsync("user.password_reset", id, new { target.Username });
        TemporaryPassword = temporary;
        TemporaryFor = target.Username;
        return RedirectToPage();
    }

    public async Task<IActionResult> OnPostCreateAsync(string username, string displayName, string title, string newRole, string branch)
    {
        username = (username ?? "").Trim().ToLowerInvariant();
        if (!UsernamePattern().IsMatch(username)) return Back("Usernames are lowercase letters, digits and dots, starting with a letter.", true);
        if (string.IsNullOrWhiteSpace(displayName) || string.IsNullOrWhiteSpace(title)) return Back("Enter the display name and title.", true);
        if (displayName.Length > 120 || title.Length > 80 || Text.HasControl(displayName) || Text.HasControl(title))
            return Back("The display name is up to 120 characters and the title up to 80, without control characters.", true);
        if (!Roles.All.Contains(newRole)) return Back("Choose a role.", true);
        if ((await users.BranchesAsync()).All(b => b.Code != branch)) return Back("Choose a branch.", true);
        var temporary = Passwords.Temporary();
        try
        {
            var id = await users.CreateAsync(username, displayName.Trim(), title.Trim(), newRole, branch, passwords.Hash(temporary));
            await AuditAsync("user.created", id, new { username, role = newRole, branch });
        }
        catch (SqlException e) when (e.Number is 2627 or 2601)
        {
            return Back("That username is already taken.", true);
        }

        TemporaryPassword = temporary;
        TemporaryFor = username;
        return RedirectToPage();
    }

    private async Task<AppUser?> TargetAsync(int id) => id == Me.Id ? null : await users.GetAsync(id);

    private async Task AuditAsync(string action, int id, object details)
    {
        await using var conn = await db.OpenAsync();
        await audit.WriteAsync(conn, action, "user", id, details);
    }
}
