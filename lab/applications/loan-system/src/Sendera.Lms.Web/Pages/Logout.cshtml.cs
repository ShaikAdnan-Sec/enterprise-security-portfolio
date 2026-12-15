using Dapper;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages;

[AllowAnonymous]
public sealed class LogoutModel(AuditLog audit, Db db, CurrentUser me) : PageModel
{
    public IActionResult OnGet() => User.Identity?.IsAuthenticated == true ? Redirect("/") : Page();

    public async Task<IActionResult> OnPostAsync()
    {
        if (User.Identity?.IsAuthenticated == true)
        {
            await using var conn = await db.OpenAsync();
            await conn.ExecuteAsync("UPDATE lms.app_users SET security_stamp = newid() WHERE id = @id", new { id = me.Id });
            await audit.WriteAsync(conn, "auth.logout", "user", me.Id);
        }

        await HttpContext.SignOutAsync(CookieAuthenticationDefaults.AuthenticationScheme);
        return Page();
    }
}
