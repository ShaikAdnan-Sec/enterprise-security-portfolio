using System.Globalization;
using Microsoft.AspNetCore.Mvc;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;
using Orvessa.Settlement.Web.Infrastructure;

namespace Orvessa.Settlement.Web.Pages.Rates;

public sealed class IndexModel : SettlementPage
{
    public IReadOnlyList<RateRow> Rates { get; private set; } = [];

    public async Task OnGetAsync() => Rates = await Queries.RatesAsync();

    public Task<IActionResult> OnPostAsync(DateOnly date, string? myr, string? sgd) => DoAsync(Roles.Prepare, "/Rates", async actor =>
    {
        if (date == default) throw new SettlementException("Choose the business date");
        return await Service.EnterRatesAsync(date, Parse(myr), Parse(sgd), actor) == 1
            ? $"Rates entered for {Show.Day(date)}."
            : $"Rates replaced for {Show.Day(date)}.";
    });

    private static decimal Parse(string? value) =>
        decimal.TryParse(value, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out var parsed) ? parsed : 0m;
}
