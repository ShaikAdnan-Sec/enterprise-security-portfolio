using System.Security.Cryptography.X509Certificates;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authentication.OpenIdConnect;
using Microsoft.AspNetCore.DataProtection;
using Microsoft.AspNetCore.DataProtection.KeyManagement;
using Microsoft.AspNetCore.HttpOverrides;
using Microsoft.Extensions.Options;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Web.Infrastructure;

if (args is ["healthcheck"])
{
    using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(4) };
    try
    {
        using var response = await http.GetAsync(new Uri("http://127.0.0.1:8080/readyz"));
        return response.IsSuccessStatusCode ? 0 : 1;
    }
    catch (Exception e) when (e is HttpRequestException or TaskCanceledException)
    {
        return 1;
    }
}

Db.Configure();
var builder = WebApplication.CreateBuilder(args);
builder.WebHost.ConfigureKestrel(k =>
{
    k.AddServerHeader = false;
    k.Limits.MaxRequestBodySize = 64 * 1024;
});
builder.Logging.ClearProviders();
builder.Logging.AddJsonConsole(o =>
{
    o.TimestampFormat = "yyyy-MM-ddTHH:mm:ss.fffZ";
    o.UseUtcTimestamp = true;
});

string? Setting(string key) => builder.Configuration[key];
var settings = WebSettings.From(Setting);
var services = builder.Services;
services.AddSingleton(settings);
services.AddSingleton(TimeProvider.System);
services.AddSingleton(Db.From(Setting, "settlement_app", "Settlement service"));
services.AddSingleton(FileStore.FromSasUrl(settings.StorageSasUrl));
services.AddSingleton(settings.Signer());
services.AddSingleton(settings.Bank());
services.AddSingleton(settings.Debtor);
services.AddSingleton<SettlementService>();
services.AddSingleton<SettlementQueries>();
services.AddSingleton<SecurityEvents>();
services.AddHttpContextAccessor();
services.AddScoped<CurrentUser>();
services.AddStaffSignIn(settings);

var protection = services.AddDataProtection().SetApplicationName("orvessa-settlement");
services.AddOptions<KeyManagementOptions>().Configure<Db>((o, db) => o.XmlRepository = new SqlKeyRepository(db));
if (WebSettings.IsVault(settings.DataProtectionKey))
{
    protection.ProtectKeysWithAzureKeyVault(new Uri(settings.DataProtectionKey), settings.Identity());
}
else
{
    var certificate = X509Certificate2.CreateFromPemFile(
        settings.DataProtectionCertificate ?? throw new InvalidOperationException("SETTLEMENT_DATA_PROTECTION_CERTIFICATE is not set"), settings.DataProtectionKey);
    protection.ProtectKeysWithCertificate(certificate).UnprotectKeysWithAnyCertificate(certificate);
}

services.AddAntiforgery(o =>
{
    o.Cookie.Name = "__Host-settlement-af";
    o.Cookie.SecurePolicy = CookieSecurePolicy.Always;
    o.Cookie.SameSite = SameSiteMode.Strict;
});
services.Configure<Microsoft.AspNetCore.Mvc.CookieTempDataProviderOptions>(o =>
{
    o.Cookie.Name = "__Host-settlement-td";
    o.Cookie.SecurePolicy = CookieSecurePolicy.Always;
    o.Cookie.SameSite = SameSiteMode.Strict;
    o.Cookie.Path = "/";
});
services.AddRazorPages(o =>
{
    o.Conventions.AuthorizeFolder("/", "Staff");
    o.Conventions.AllowAnonymousToPage("/Error");
    o.Conventions.AllowAnonymousToPage("/AccessDenied");
    o.Conventions.AllowAnonymousToPage("/SignedOut");
});
services.Configure<ForwardedHeadersOptions>(o =>
{
    o.ForwardedHeaders = ForwardedHeaders.XForwardedFor | ForwardedHeaders.XForwardedProto;
    o.KnownIPNetworks.Clear();
    o.KnownProxies.Clear();
    foreach (var network in settings.TrustedProxies) o.KnownIPNetworks.Add(System.Net.IPNetwork.Parse(network));
    o.ForwardLimit = 1;
});
services.AddHsts(o =>
{
    o.MaxAge = TimeSpan.FromDays(365);
    o.ExcludedHosts.Clear();
});

var app = builder.Build();
app.UseForwardedHeaders();
app.UseMiddleware<SecurityHeaders>();
app.UseExceptionHandler("/Error");
app.UseStatusCodePagesWithReExecute("/Error", "?code={0}");
app.UseHsts();
app.UseStaticFiles();
app.UseRouting();
app.UseAuthentication();
app.UseAuthorization();
app.MapGet("/healthz", () => Results.Text("ok"));
app.MapGet("/readyz", async (SettlementQueries queries) => await queries.ReadyAsync() ? Results.Text("ok") : Results.StatusCode(503));
app.MapRazorPages();
await app.RunAsync();
return 0;
