using System.Net.Security;
using System.Security.Authentication;
using System.Security.Cryptography.X509Certificates;
using System.Threading.RateLimiting;
using Dapper;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.DataProtection;
using Microsoft.AspNetCore.HttpOverrides;
using Microsoft.AspNetCore.Identity;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

if (args.Length > 0 && args[0] == "migrate")
    return await Migrator.RunAsync(Environment.GetEnvironmentVariables());
if (args.Length > 0 && args[0] == "healthcheck")
    return await HealthProbe.RunAsync();

DefaultTypeMap.MatchNamesWithUnderscores = true;
SqlMapper.AddTypeHandler(new DateOnlyHandler());
SqlMapper.AddTypeHandler(new NullableDateOnlyHandler());

var builder = WebApplication.CreateBuilder(args);
builder.WebHost.ConfigureKestrel(k => k.AddServerHeader = false);
builder.Logging.ClearProviders();
builder.Logging.AddJsonConsole(o =>
{
    o.IncludeScopes = false;
    o.TimestampFormat = "yyyy-MM-ddTHH:mm:ss.fffZ";
    o.UseUtcTimestamp = true;
});

var settings = LmsSettings.From(builder.Configuration);
builder.Services.AddSingleton(settings);
builder.Services.AddSingleton<Db>();
builder.Services.AddSingleton<Clock>();
builder.Services.AddSingleton<SecurityEvents>();
builder.Services.AddScoped<AuditLog>();
builder.Services.AddScoped<CurrentUser>();
builder.Services.AddScoped<UserStore>();
builder.Services.AddScoped<BorrowerStore>();
builder.Services.AddScoped<LoanStore>();
builder.Services.AddScoped<DisbursementStore>();
builder.Services.AddScoped<ReportStore>();
var labRoot = X509CertificateLoader.LoadCertificateFromFile(settings.CaCertificate);
builder.Services.AddHttpClient<BureauClient>(c =>
{
    c.BaseAddress = new Uri(settings.BureauUrl);
    c.Timeout = TimeSpan.FromSeconds(10);
}).ConfigurePrimaryHttpMessageHandler(() => new SocketsHttpHandler
{
    SslOptions = new SslClientAuthenticationOptions
    {
        EnabledSslProtocols = SslProtocols.Tls12 | SslProtocols.Tls13,
        CertificateChainPolicy = new X509ChainPolicy
        {
            TrustMode = X509ChainTrustMode.CustomRootTrust,
            CustomTrustStore = { labRoot },
            RevocationMode = X509RevocationMode.NoCheck,
        },
    },
});
builder.Services.AddHttpContextAccessor();
builder.Services.Configure<PasswordHasherOptions>(o =>
{
    o.CompatibilityMode = PasswordHasherCompatibilityMode.IdentityV3;
    o.IterationCount = Passwords.Iterations;
});
builder.Services.AddSingleton<IPasswordHasher<object>, PasswordHasher<object>>();
builder.Services.AddSingleton<Passwords>();

var protection = X509Certificate2.CreateFromPemFile(settings.DataProtectionCertificate, settings.DataProtectionKey);
builder.Services.AddDataProtection()
    .SetApplicationName("sendera-lms")
    .PersistKeysToFileSystem(new DirectoryInfo(settings.KeysDirectory))
    .ProtectKeysWithCertificate(protection)
    .UnprotectKeysWithAnyCertificate(protection);

builder.Services.AddAuthentication(CookieAuthenticationDefaults.AuthenticationScheme)
    .AddCookie(o =>
    {
        o.Cookie.Name = "__Host-lms";
        o.Cookie.HttpOnly = true;
        o.Cookie.SecurePolicy = CookieSecurePolicy.Always;
        o.Cookie.SameSite = SameSiteMode.Strict;
        o.Cookie.Path = "/";
        o.ExpireTimeSpan = TimeSpan.FromMinutes(30);
        o.SlidingExpiration = true;
        o.LoginPath = "/Login";
        o.LogoutPath = "/Logout";
        o.AccessDeniedPath = "/AccessDenied";
        o.Events.OnValidatePrincipal = SessionValidator.ValidateAsync;
        o.Events.OnRedirectToAccessDenied = ctx =>
        {
            ctx.HttpContext.RequestServices.GetRequiredService<SecurityEvents>()
                .Denied(ctx.HttpContext.User.Identity?.Name ?? "", ctx.Request.Path, ctx.HttpContext.Connection.RemoteIpAddress?.ToString());
            ctx.Response.Redirect(ctx.RedirectUri);
            return Task.CompletedTask;
        };
    });
builder.Services.AddAuthorization();
builder.Services.AddAntiforgery(o =>
{
    o.Cookie.Name = "__Host-lms-af";
    o.Cookie.SecurePolicy = CookieSecurePolicy.Always;
    o.Cookie.SameSite = SameSiteMode.Strict;
    o.FormFieldName = "__RequestVerificationToken";
});
builder.Services.Configure<Microsoft.AspNetCore.Mvc.CookieTempDataProviderOptions>(o =>
{
    o.Cookie.Name = "__Host-lms-td";
    o.Cookie.SecurePolicy = CookieSecurePolicy.Always;
    o.Cookie.SameSite = SameSiteMode.Strict;
    o.Cookie.HttpOnly = true;
    o.Cookie.Path = "/";
});
builder.Services.AddRazorPages(o =>
{
    o.Conventions.AuthorizeFolder("/");
    o.Conventions.AllowAnonymousToPage("/Login");
    o.Conventions.AllowAnonymousToPage("/Error");
});
builder.Services.AddRateLimiter(o =>
{
    o.RejectionStatusCode = StatusCodes.Status429TooManyRequests;
    o.AddPolicy("login", ctx => HttpMethods.IsPost(ctx.Request.Method)
        ? RateLimitPartition.GetFixedWindowLimiter(
            ctx.Connection.RemoteIpAddress?.ToString() ?? "unknown",
            _ => new FixedWindowRateLimiterOptions { PermitLimit = 120, Window = TimeSpan.FromMinutes(1), QueueLimit = 0 })
        : RateLimitPartition.GetNoLimiter("read"));
});
builder.Services.Configure<ForwardedHeadersOptions>(o =>
{
    o.ForwardedHeaders = ForwardedHeaders.XForwardedFor | ForwardedHeaders.XForwardedProto | ForwardedHeaders.XForwardedHost;
    o.KnownIPNetworks.Clear();
    o.KnownProxies.Clear();
    foreach (var network in settings.TrustedProxyNetworks)
        o.KnownIPNetworks.Add(System.Net.IPNetwork.Parse(network));
    o.ForwardLimit = 1;
});

var app = builder.Build();
app.UseForwardedHeaders();
app.UseMiddleware<SecurityHeaders>();
app.UseExceptionHandler("/Error");
app.UseStatusCodePagesWithReExecute("/Error", "?code={0}");
app.UseHsts();
app.UseStaticFiles();
app.UseRouting();
app.UseRateLimiter();
app.UseAuthentication();
app.UseAuthorization();
app.UseMiddleware<PasswordChangeGate>();
app.MapGet("/healthz", async (Db db) =>
{
    await using var conn = await db.OpenAsync();
    await conn.ExecuteScalarAsync<int>("SELECT 1");
    return Results.Text("ok");
}).AllowAnonymous();
app.MapRazorPages();
await app.RunAsync();
return 0;
