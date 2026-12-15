using System.Globalization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages;

public static class Access
{
    public const string Lending = $"{Roles.LoanOfficer},{Roles.CreditAssessor},{Roles.CreditManager},{Roles.Collections},{Roles.Finance},{Roles.CustomerService}";
    public const string Reporting = $"{Roles.LoanOfficer},{Roles.CreditAssessor},{Roles.CreditManager},{Roles.Collections},{Roles.Finance}";
    public const string Collecting = $"{Roles.LoanOfficer},{Roles.CreditAssessor},{Roles.CreditManager},{Roles.Collections},{Roles.CustomerService}";
}

public abstract class LmsPage : PageModel
{
    protected CurrentUser Me => HttpContext.RequestServices.GetRequiredService<CurrentUser>();

    [TempData] public string? Flash { get; set; }
    [TempData] public string? FlashError { get; set; }

    protected IActionResult Denied(string action)
    {
        var events = HttpContext.RequestServices.GetRequiredService<SecurityEvents>();
        events.Denied(Me.Username, action, HttpContext.Connection.RemoteIpAddress?.ToString());
        return StatusCode(StatusCodes.Status403Forbidden);
    }

    protected IActionResult Back(string message, bool error = false)
    {
        if (error) FlashError = message; else Flash = message;
        return RedirectToPage();
    }
}

public static class Format
{
    private static readonly CultureInfo My = CultureInfo.GetCultureInfo("en-MY");

    public static string Money(decimal value) => "RM " + value.ToString("#,##0.00", My);
    public static string Money(decimal? value) => value is { } v ? Money(v) : "—";
    public static string Date(DateOnly? value) => value is { } d ? d.ToString("d MMM yyyy", My) : "—";
    public static string Date(DateTime? utc) => utc is { } d ? Clock.Local(d).ToString("d MMM yyyy", My) : "—";
    public static string Stamp(DateTime? utc) => utc is { } d ? Clock.Local(d).ToString("d MMM yyyy HH:mm", My) : "—";
    public static string Percent(decimal? value) => value is { } v ? v.ToString("0.00", My) + "%" : "—";

    public static string StatusClass(string status) => status switch
    {
        LoanStatus.Active => "pill ok",
        LoanStatus.Approved => "pill info",
        LoanStatus.Submitted or LoanStatus.Assessed => "pill warn",
        LoanStatus.Rejected or LoanStatus.WrittenOff => "pill bad",
        _ => "pill",
    };

    public static string StatusLabel(string status) => status == LoanStatus.WrittenOff ? "Written off" : status;

    public static string RouteLabel(string route) => route switch
    {
        nameof(ApprovalRoute.FastTrack) => "Fast-track (branch)",
        nameof(ApprovalRoute.Standard) => "Standard (credit)",
        _ => "Head of credit",
    };

    public static string BucketClass(ArrearsBucket bucket) => bucket switch
    {
        ArrearsBucket.Current => "pill ok",
        ArrearsBucket.Days1To30 => "pill warn",
        _ => "pill bad",
    };
}
