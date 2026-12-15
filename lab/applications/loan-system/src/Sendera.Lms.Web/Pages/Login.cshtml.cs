using System.Globalization;
using System.Security.Claims;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Microsoft.AspNetCore.RateLimiting;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages;

[EnableRateLimiting("login")]
public sealed class LoginModel(UserStore users, Passwords passwords, SecurityEvents events, AuditLog audit, Db db, LmsSettings settings) : PageModel
{
    private const string Generic = "The username or password is incorrect, or the account is locked or disabled.";

    [BindProperty] public string Username { get; set; } = "";
    [BindProperty] public string Password { get; set; } = "";
    [BindProperty(SupportsGet = true)] public string? ReturnUrl { get; set; }
    public string? Error { get; private set; }

    public IActionResult OnGet() => User.Identity?.IsAuthenticated == true ? Redirect("/") : Page();

    public async Task<IActionResult> OnPostAsync()
    {
        var ip = HttpContext.Connection.RemoteIpAddress?.ToString();
        var username = (Username ?? "").Trim().ToLowerInvariant();
        if (username.Length is 0 or > 64 || string.IsNullOrEmpty(Password) || Password.Length > 128)
            return await FailAsync(username, "invalid_input", ip);

        var user = await users.FindAsync(username);
        if (user is null)
        {
            passwords.Verify(null, Password);
            return await FailAsync(username, "unknown_user", ip);
        }

        if (!user.IsActive)
        {
            passwords.Verify(null, Password);
            return await FailAsync(username, "disabled", ip, user.Id);
        }

        if (user.LockedUntil is { } until && until > DateTime.UtcNow)
        {
            passwords.Verify(null, Password);
            return await FailAsync(username, "locked", ip, user.Id);
        }

        var result = passwords.Verify(user.PasswordHash, Password);
        if (result == PasswordVerificationResult.Failed)
        {
            if (await users.RecordFailureAsync(user.Id))
            {
                events.AccountLocked(username, ip);
                await AuditAsync(user.Id, username, "auth.account_locked", null);
            }

            return await FailAsync(username, "bad_password", ip, user.Id);
        }

        await users.RecordSuccessAsync(user.Id, result == PasswordVerificationResult.SuccessRehashNeeded ? passwords.Hash(Password) : null);
        var claims = new List<System.Security.Claims.Claim>
        {
            new(ClaimTypes.NameIdentifier, user.Id.ToString(CultureInfo.InvariantCulture)),
            new(ClaimTypes.Name, user.Username),
            new(ClaimTypes.Role, user.Role),
            new(Infrastructure.Claim.DisplayName, user.DisplayName),
            new(Infrastructure.Claim.Branch, user.BranchCode),
            new(Infrastructure.Claim.Stamp, user.SecurityStamp.ToString()),
            new(Infrastructure.Claim.SignedIn, DateTimeOffset.UtcNow.ToUnixTimeSeconds().ToString(CultureInfo.InvariantCulture)),
        };
        if (user.MustChangePassword) claims.Add(new(Infrastructure.Claim.MustChange, "true"));
        await HttpContext.SignInAsync(CookieAuthenticationDefaults.AuthenticationScheme,
            new ClaimsPrincipal(new ClaimsIdentity(claims, CookieAuthenticationDefaults.AuthenticationScheme)),
            new AuthenticationProperties { IsPersistent = false });
        events.LoginSucceeded(username, ip);
        await AuditAsync(user.Id, username, "auth.login", null);
        return LocalRedirect(Url.IsLocalUrl(ReturnUrl) ? ReturnUrl : "/");
    }

    private async Task<IActionResult> FailAsync(string username, string reason, string? ip, int? userId = null)
    {
        var recorded = userId is null ? Text.Fingerprint(username, settings.LogKey) : username;
        events.LoginFailed(recorded, reason, ip);
        await AuditAsync(userId, recorded, "auth.login_failed", new { reason });
        Error = Generic;
        Password = "";
        return Page();
    }

    private async Task AuditAsync(int? userId, string username, string action, object? details)
    {
        await using var conn = await db.OpenAsync();
        await audit.WriteAsAsync(conn, userId, username, action, "user", userId, details);
    }
}
