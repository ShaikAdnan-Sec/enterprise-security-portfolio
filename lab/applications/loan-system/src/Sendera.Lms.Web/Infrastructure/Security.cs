using System.Security.Claims;
using System.Security.Cryptography;
using Dapper;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Identity;
using Sendera.Lms.Domain;

namespace Sendera.Lms.Web.Infrastructure;

public static class Claim
{
    public const string Branch = "lms:branch";
    public const string Stamp = "lms:stamp";
    public const string MustChange = "lms:must-change";
    public const string DisplayName = "lms:display";
    public const string SignedIn = "lms:signed-in";
}

public sealed class CurrentUser(IHttpContextAccessor accessor)
{
    private ClaimsPrincipal Principal => accessor.HttpContext?.User ?? new ClaimsPrincipal();

    public int Id => int.Parse(Principal.FindFirstValue(ClaimTypes.NameIdentifier) ?? "0", System.Globalization.CultureInfo.InvariantCulture);
    public string Username => Principal.Identity?.Name ?? "";
    public string DisplayName => Principal.FindFirstValue(Claim.DisplayName) ?? Username;
    public string Role => Principal.FindFirstValue(ClaimTypes.Role) ?? "";
    public string Branch => Principal.FindFirstValue(Claim.Branch) ?? "";
    public bool AllBranches => Roles.SeesAllBranches(Role);
    public string? BranchScope => AllBranches ? null : Branch;
    public bool CanActOn(string branchCode) => AllBranches || string.Equals(branchCode, Branch, StringComparison.Ordinal);
    public bool Is(params string[] roles) => roles.Contains(Role);
    public Approver AsApprover() => new(Id, Role);
}

public sealed class Passwords(IPasswordHasher<object> hasher)
{
    public const int Iterations = 210_000;
    public const int MinimumLength = 12;
    private static readonly object Subject = new();
    private readonly Lazy<string> dummy = new(() => hasher.HashPassword(Subject, Convert.ToBase64String(RandomNumberGenerator.GetBytes(18))));

    private static readonly HashSet<string> Common = new(StringComparer.OrdinalIgnoreCase)
    {
        "password1234", "Password@123", "sendera12345", "Sendera@2026", "Sendera@2025", "qwertyuiop12", "123456789012",
        "kuching12345", "welcome12345", "Welcome@2026", "abcd12345678", "P@ssw0rd1234",
    };

    public string Hash(string password) => hasher.HashPassword(Subject, password);

    public PasswordVerificationResult Verify(string? hash, string password)
    {
        if (string.IsNullOrEmpty(hash))
        {
            hasher.VerifyHashedPassword(Subject, dummy.Value, password);
            return PasswordVerificationResult.Failed;
        }

        return hasher.VerifyHashedPassword(Subject, hash, password);
    }

    public static string? Weakness(string password, string username)
    {
        ArgumentNullException.ThrowIfNull(password);
        if (password.Length < MinimumLength) return $"Use at least {MinimumLength} characters";
        if (password.Contains(username, StringComparison.OrdinalIgnoreCase)) return "The password must not contain your username";
        if (Common.Contains(password)) return "That password is too common";
        if (password.Distinct().Count() < 6) return "Use a less repetitive password";
        return null;
    }

    public static string Temporary()
    {
        const string alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789";
        return string.Concat(Enumerable.Range(0, 16).Select(_ => alphabet[RandomNumberGenerator.GetInt32(alphabet.Length)]));
    }
}

public static class SessionValidator
{
    public static readonly TimeSpan MaximumLifetime = TimeSpan.FromHours(10);

    public static bool Expired(string? signedIn, DateTimeOffset now) =>
        !long.TryParse(signedIn, System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out var seconds)
        || now - DateTimeOffset.FromUnixTimeSeconds(seconds) > MaximumLifetime;

    public static async Task ValidateAsync(CookieValidatePrincipalContext context)
    {
        ArgumentNullException.ThrowIfNull(context);
        var id = context.Principal?.FindFirstValue(ClaimTypes.NameIdentifier);
        var stamp = context.Principal?.FindFirstValue(Claim.Stamp);
        if (id is null || stamp is null)
        {
            context.RejectPrincipal();
            return;
        }

        if (Expired(context.Principal?.FindFirstValue(Claim.SignedIn), DateTimeOffset.UtcNow))
        {
            context.RejectPrincipal();
            await context.HttpContext.SignOutAsync(CookieAuthenticationDefaults.AuthenticationScheme);
            return;
        }

        var db = context.HttpContext.RequestServices.GetRequiredService<Db>();
        await using var conn = await db.OpenAsync();
        var current = await conn.QuerySingleOrDefaultAsync<(bool IsActive, Guid SecurityStamp)?>(
            "SELECT is_active, security_stamp FROM lms.app_users WHERE id = @id", new { id = int.Parse(id, System.Globalization.CultureInfo.InvariantCulture) });
        if (current is not { IsActive: true } user || !string.Equals(user.SecurityStamp.ToString(), stamp, StringComparison.OrdinalIgnoreCase))
        {
            context.RejectPrincipal();
            await context.HttpContext.SignOutAsync(CookieAuthenticationDefaults.AuthenticationScheme);
        }
    }
}

public sealed class SecurityHeaders(RequestDelegate next)
{
    public Task InvokeAsync(HttpContext context)
    {
        ArgumentNullException.ThrowIfNull(context);
        context.Response.OnStarting(() =>
        {
            var h = context.Response.Headers;
            h.ContentSecurityPolicy = "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'";
            h.XContentTypeOptions = "nosniff";
            h.XFrameOptions = "DENY";
            h["Referrer-Policy"] = "same-origin";
            h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()";
            h["Cross-Origin-Opener-Policy"] = "same-origin";
            h["Cross-Origin-Resource-Policy"] = "same-origin";
            if (!context.Request.Path.StartsWithSegments("/css", StringComparison.Ordinal) && !context.Request.Path.StartsWithSegments("/img", StringComparison.Ordinal))
                h.CacheControl = "no-store";
            return Task.CompletedTask;
        });
        return next(context);
    }
}

public sealed class PasswordChangeGate(RequestDelegate next)
{
    public Task InvokeAsync(HttpContext context)
    {
        ArgumentNullException.ThrowIfNull(context);
        var path = context.Request.Path;
        if (context.User.Identity?.IsAuthenticated == true
            && context.User.HasClaim(Claim.MustChange, "true")
            && !path.StartsWithSegments("/ChangePassword", StringComparison.OrdinalIgnoreCase)
            && !path.StartsWithSegments("/Logout", StringComparison.OrdinalIgnoreCase)
            && !path.StartsWithSegments("/css", StringComparison.OrdinalIgnoreCase)
            && !path.StartsWithSegments("/img", StringComparison.OrdinalIgnoreCase)
            && !path.StartsWithSegments("/healthz", StringComparison.OrdinalIgnoreCase))
        {
            context.Response.Redirect("/ChangePassword");
            return Task.CompletedTask;
        }

        return next(context);
    }
}

public sealed class SecurityEvents(ILogger<SecurityEvents> log)
{
    public void LoginSucceeded(string username, string? ip) =>
        log.LogInformation("lms.auth.login_succeeded user={User} ip={Ip}", username, ip);

    public void LoginFailed(string username, string reason, string? ip) =>
        log.LogWarning("lms.auth.login_failed user={User} reason={Reason} ip={Ip}", username, reason, ip);

    public void AccountLocked(string username, string? ip) =>
        log.LogWarning("lms.auth.account_locked user={User} ip={Ip}", username, ip);

    public void Denied(string username, string action, string? ip) =>
        log.LogWarning("lms.authz.denied user={User} action={Action} ip={Ip}", username, action, ip);
}
