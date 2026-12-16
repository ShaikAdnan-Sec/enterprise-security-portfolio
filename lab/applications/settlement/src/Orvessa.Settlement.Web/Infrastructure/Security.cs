using System.Security.Claims;
using System.Xml.Linq;
using Dapper;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.DataProtection.Repositories;
using Microsoft.Extensions.Caching.Memory;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Web.Infrastructure;

public sealed class CurrentUser(IHttpContextAccessor accessor)
{
    private ClaimsPrincipal Principal => accessor.HttpContext?.User ?? new ClaimsPrincipal();

    public string Id => Principal.FindFirstValue("oid") ?? Principal.FindFirstValue("sub") ?? "";
    public string Username => Principal.FindFirstValue("preferred_username") ?? "";
    public string DisplayName => Principal.FindFirstValue("name") ?? Username;
    public string Role => Roles.All.FirstOrDefault(Is) ?? "";

    public bool Is(string role) => Principal.HasClaim("roles", role);

    public Actor Actor => new(Id, Username, accessor.HttpContext?.Connection.RemoteIpAddress?.ToString());
}

public sealed class SecurityEvents(ILogger<SecurityEvents> log)
{
    public void SignedIn(string user, string? ip) => log.LogInformation("settlement.auth.signed_in user={User} ip={Ip}", user, ip);

    public void SignedOut(string user, string? ip) => log.LogInformation("settlement.auth.signed_out user={User} ip={Ip}", user, ip);

    public void SignInFailed(string reason, string? ip) => log.LogWarning("settlement.auth.failed reason={Reason} ip={Ip}", reason, ip);

    public void Denied(string user, string action, string? ip) => log.LogWarning("settlement.authz.denied user={User} action={Action} ip={Ip}", user, action, ip);
}

public sealed class SessionStore(IMemoryCache cache) : ITicketStore
{
    public static readonly TimeSpan Idle = TimeSpan.FromMinutes(30);
    public static readonly TimeSpan Maximum = TimeSpan.FromHours(8);

    public Task<string> StoreAsync(AuthenticationTicket ticket)
    {
        var key = Convert.ToHexString(System.Security.Cryptography.RandomNumberGenerator.GetBytes(32));
        Put(key, ticket, DateTimeOffset.UtcNow + Maximum);
        return Task.FromResult(key);
    }

    public Task RenewAsync(string key, AuthenticationTicket ticket)
    {
        if (cache.TryGetValue(key, out Entry? entry) && entry is not null) Put(key, ticket, entry.Ends);
        return Task.CompletedTask;
    }

    public Task<AuthenticationTicket?> RetrieveAsync(string key) =>
        Task.FromResult(cache.TryGetValue(key, out Entry? entry) && entry is not null && entry.Ends > DateTimeOffset.UtcNow ? entry.Ticket : null);

    public Task RemoveAsync(string key)
    {
        cache.Remove(key);
        return Task.CompletedTask;
    }

    private void Put(string key, AuthenticationTicket ticket, DateTimeOffset ends) =>
        cache.Set(key, new Entry(ticket, ends), new MemoryCacheEntryOptions { AbsoluteExpiration = ends, SlidingExpiration = Idle });

    private sealed record Entry(AuthenticationTicket Ticket, DateTimeOffset Ends);
}

public sealed class SqlKeyRepository(Db db) : IXmlRepository
{
    public IReadOnlyCollection<XElement> GetAllElements()
    {
        using var conn = db.OpenAsync().GetAwaiter().GetResult();
        return conn.Query<string>("SELECT xml FROM stl.data_protection_keys").Select(XElement.Parse).ToList();
    }

    public void StoreElement(XElement element, string friendlyName)
    {
        ArgumentNullException.ThrowIfNull(element);
        using var conn = db.OpenAsync().GetAwaiter().GetResult();
        conn.Execute("INSERT INTO stl.data_protection_keys (friendly_name, xml) VALUES (@friendlyName, @xml)",
            new { friendlyName, xml = element.ToString(SaveOptions.DisableFormatting) });
    }
}

public sealed class SecurityHeaders(RequestDelegate next, WebSettings settings)
{
    private readonly string policy =
        $"default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self' {new Uri(settings.Authority).GetLeftPart(UriPartial.Authority)}; frame-ancestors 'none'; base-uri 'none'";

    public Task InvokeAsync(HttpContext context)
    {
        ArgumentNullException.ThrowIfNull(context);
        context.Response.OnStarting(() =>
        {
            var h = context.Response.Headers;
            h.ContentSecurityPolicy = policy;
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
