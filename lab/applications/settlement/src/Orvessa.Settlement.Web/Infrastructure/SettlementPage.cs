using System.Globalization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Orvessa.Settlement.Data;

namespace Orvessa.Settlement.Web.Infrastructure;

public abstract class SettlementPage : PageModel
{
    protected SettlementService Service => HttpContext.RequestServices.GetRequiredService<SettlementService>();

    protected SettlementQueries Queries => HttpContext.RequestServices.GetRequiredService<SettlementQueries>();

    protected CurrentUser Me => HttpContext.RequestServices.GetRequiredService<CurrentUser>();

    protected async Task<IActionResult> DoAsync(string role, string back, Func<Actor, Task<string>> work)
    {
        ArgumentNullException.ThrowIfNull(work);
        if (!Me.Is(role)) return Forbid();
        try
        {
            TempData["Flash"] = await work(Me.Actor);
        }
        catch (SettlementException e)
        {
            TempData["FlashError"] = e.Message;
        }

        return LocalRedirect(back);
    }
}

public static class Show
{
    private static readonly CultureInfo Culture = CultureInfo.GetCultureInfo("en-IE");

    public static string Eur(decimal value) => value.ToString("N2", Culture);

    public static string Day(DateOnly value) => value.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);

    public static string At(DateTime? value) => value is { } v ? v.ToString("yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture) + " UTC" : "";

    public static string Status(string? status) => status switch
    {
        "Completed" or "Paid" or "Approved" => "ok",
        "Prepared" or "Pending" or "Released" => "warn",
        "Refused" or "Rejected" => "bad",
        _ => "",
    };
}
