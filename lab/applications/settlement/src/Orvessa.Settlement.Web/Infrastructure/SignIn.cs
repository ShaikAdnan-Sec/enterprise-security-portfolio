using System.Security.Claims;
using Azure.Core;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authentication.OpenIdConnect;
using Microsoft.IdentityModel.Protocols.OpenIdConnect;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Web.Infrastructure;

public static class SignIn
{
    private static readonly HashSet<string> Kept = new(["oid", "sub", "preferred_username", "name", "roles"], StringComparer.Ordinal);

    public static void AddStaffSignIn(this IServiceCollection services, WebSettings settings)
    {
        ArgumentNullException.ThrowIfNull(settings);
        services.AddMemoryCache();
        services.AddSingleton<ITicketStore, SessionStore>();
        services.AddOptions<CookieAuthenticationOptions>(CookieAuthenticationDefaults.AuthenticationScheme)
            .Configure<ITicketStore>((o, store) => o.SessionStore = store);
        services.AddAuthentication(o =>
            {
                o.DefaultScheme = CookieAuthenticationDefaults.AuthenticationScheme;
                o.DefaultChallengeScheme = OpenIdConnectDefaults.AuthenticationScheme;
            })
            .AddCookie(o =>
            {
                o.Cookie.Name = "__Host-settlement";
                o.Cookie.HttpOnly = true;
                o.Cookie.SecurePolicy = CookieSecurePolicy.Always;
                o.Cookie.SameSite = SameSiteMode.Lax;
                o.Cookie.Path = "/";
                o.ExpireTimeSpan = SessionStore.Idle;
                o.SlidingExpiration = true;
                o.AccessDeniedPath = "/AccessDenied";
                o.Events.OnRedirectToAccessDenied = ctx =>
                {
                    Events(ctx.HttpContext).Denied(ctx.HttpContext.User.FindFirstValue("preferred_username") ?? "", ctx.Request.Path, Ip(ctx.HttpContext));
                    ctx.Response.Redirect(ctx.RedirectUri);
                    return Task.CompletedTask;
                };
            })
            .AddOpenIdConnect(o => Configure(o, settings));
        services.AddAuthorizationBuilder()
            .AddPolicy("Staff", p => p.RequireAuthenticatedUser().RequireClaim("roles", Roles.All));
    }

    private static void Configure(OpenIdConnectOptions o, WebSettings settings)
    {
        o.Authority = settings.Authority;
        if (!string.IsNullOrEmpty(settings.MetadataAddress)) o.MetadataAddress = settings.MetadataAddress;
        o.ClientId = settings.ClientId;
        o.ClientSecret = settings.ClientSecret;
        o.ResponseType = OpenIdConnectResponseType.Code;
        o.ResponseMode = OpenIdConnectResponseMode.Query;
        o.UsePkce = true;
        o.MapInboundClaims = false;
        o.GetClaimsFromUserInfoEndpoint = false;
        o.SaveTokens = false;
        o.DisableTelemetry = true;
        o.Scope.Clear();
        o.Scope.Add("openid");
        o.Scope.Add("profile");
        o.TokenValidationParameters.NameClaimType = "preferred_username";
        o.TokenValidationParameters.RoleClaimType = "roles";
        o.TokenValidationParameters.ValidIssuer = settings.Authority;
        o.NonceCookie.SameSite = SameSiteMode.Lax;
        o.CorrelationCookie.SameSite = SameSiteMode.Lax;
        if (string.IsNullOrEmpty(settings.ClientSecret))
        {
            var identity = settings.Identity();
            o.Events.OnAuthorizationCodeReceived = async ctx =>
            {
                var assertion = await identity.GetTokenAsync(new TokenRequestContext(["api://AzureADTokenExchange/.default"]), ctx.HttpContext.RequestAborted);
                ctx.TokenEndpointRequest!.ClientAssertionType = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer";
                ctx.TokenEndpointRequest.ClientAssertion = assertion.Token;
            };
        }

        o.Events.OnTokenValidated = ctx =>
        {
            var identity = (ClaimsIdentity)ctx.Principal!.Identity!;
            foreach (var claim in identity.Claims.Where(c => !Kept.Contains(c.Type)).ToList()) identity.RemoveClaim(claim);
            ctx.Properties!.StoreTokens([new AuthenticationToken { Name = "id_token", Value = ctx.TokenEndpointResponse!.IdToken }]);
            Events(ctx.HttpContext).SignedIn(identity.FindFirst("preferred_username")?.Value ?? "", Ip(ctx.HttpContext));
            return Task.CompletedTask;
        };
        o.Events.OnRemoteFailure = ctx =>
        {
            Events(ctx.HttpContext).SignInFailed(ctx.Failure?.GetType().Name ?? "unknown", Ip(ctx.HttpContext));
            ctx.Response.Redirect("/Error?code=401");
            ctx.HandleResponse();
            return Task.CompletedTask;
        };
    }

    private static SecurityEvents Events(HttpContext context) => context.RequestServices.GetRequiredService<SecurityEvents>();

    private static string? Ip(HttpContext context) => context.Connection.RemoteIpAddress?.ToString();
}
