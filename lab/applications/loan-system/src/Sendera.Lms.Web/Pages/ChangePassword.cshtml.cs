using System.Security.Claims;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages;

public sealed class ChangePasswordModel(UserStore users, Passwords passwords, AuditLog audit, Db db) : LmsPage
{
    [BindProperty] public string Current { get; set; } = "";
    [BindProperty] public string New { get; set; } = "";
    [BindProperty] public string Confirm { get; set; } = "";
    public string? Error { get; private set; }
    public bool Forced => User.HasClaim(Infrastructure.Claim.MustChange, "true");

    public void OnGet()
    {
    }

    public async Task<IActionResult> OnPostAsync()
    {
        var user = await users.GetAsync(Me.Id);
        if (user is null) return Forbid();
        if (passwords.Verify(user.PasswordHash, Current ?? "") == PasswordVerificationResult.Failed)
        {
            Error = "Your current password is not correct.";
            return Page();
        }

        if (New != Confirm)
        {
            Error = "The new passwords do not match.";
            return Page();
        }

        if (Passwords.Weakness(New ?? "", user.Username) is { } weakness)
        {
            Error = weakness;
            return Page();
        }

        if (passwords.Verify(user.PasswordHash, New!) != PasswordVerificationResult.Failed)
        {
            Error = "Choose a password different from your current one.";
            return Page();
        }

        await users.SetPasswordAsync(user.Id, passwords.Hash(New!), false);
        var fresh = await users.GetAsync(user.Id);
        var identity = new ClaimsIdentity(User.Claims.Where(c => c.Type is not (Infrastructure.Claim.MustChange or Infrastructure.Claim.Stamp)),
            CookieAuthenticationDefaults.AuthenticationScheme);
        identity.AddClaim(new System.Security.Claims.Claim(Infrastructure.Claim.Stamp, fresh!.SecurityStamp.ToString()));
        await HttpContext.SignInAsync(CookieAuthenticationDefaults.AuthenticationScheme, new ClaimsPrincipal(identity));
        await using var conn = await db.OpenAsync();
        await audit.WriteAsync(conn, "auth.password_changed", "user", user.Id);
        Flash = "Your password has been changed.";
        return Redirect("/");
    }
}
