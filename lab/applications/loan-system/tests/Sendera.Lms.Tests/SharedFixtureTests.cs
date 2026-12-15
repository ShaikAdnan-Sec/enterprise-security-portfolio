using System.Globalization;
using System.Text.Json;
using Sendera.Lms.Domain;

namespace Sendera.Lms.Tests;

public class SharedFixtureTests
{
    public static TheoryData<int> Cases()
    {
        var data = new TheoryData<int>();
        for (var i = 0; i < Load().GetArrayLength(); i++) data.Add(i);
        return data;
    }

    private static JsonElement Load() =>
        JsonDocument.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "loan-cases.json"))).RootElement.GetProperty("cases");

    private static decimal Dec(JsonElement e) => decimal.Parse(e.GetString()!, CultureInfo.InvariantCulture);

    private static DateOnly Day(JsonElement e) => DateOnly.Parse(e.GetString()!, CultureInfo.InvariantCulture);

    [Theory]
    [MemberData(nameof(Cases))]
    public void The_domain_agrees_with_the_loan_book_generator(int index)
    {
        var c = Load()[index];
        var expect = c.GetProperty("expect");
        var quote = FlatRateSchedule.Quote(Dec(c.GetProperty("amount")), Dec(c.GetProperty("annual_flat_rate")), c.GetProperty("term_months").GetInt32(), Day(c.GetProperty("disbursed_on")));
        Assert.Equal(Dec(expect.GetProperty("total_interest")), quote.TotalInterest);
        Assert.Equal(Dec(expect.GetProperty("first_instalment")), quote.Instalments[0].Total);
        Assert.Equal(Dec(expect.GetProperty("effective_rate")), quote.EffectiveAnnualRate);

        var rows = quote.Instalments.Select(i => new Instalment { Number = i.Number, DueDate = i.DueDate, PrincipalDue = i.Principal, InterestDue = i.Interest }).ToList();
        var payments = c.GetProperty("payments").EnumerateArray().ToList();
        var allocations = expect.GetProperty("allocations").EnumerateArray().ToList();
        for (var p = 0; p < payments.Count; p++)
        {
            var result = PaymentAllocator.Apply(rows, Dec(payments[p].GetProperty("amount")), Day(payments[p].GetProperty("on")));
            var want = allocations[p];
            Assert.Equal(Dec(want.GetProperty("late_charge")), result.Lines.Sum(l => l.LateCharge));
            Assert.Equal(Dec(want.GetProperty("interest")), result.Lines.Sum(l => l.Interest));
            Assert.Equal(Dec(want.GetProperty("principal")), result.Lines.Sum(l => l.Principal));
            Assert.Equal(Dec(want.GetProperty("rebate")), result.RebatedInterest);
            Assert.Equal(Dec(want.GetProperty("unapplied")), result.Unapplied);
            Assert.Equal(want.GetProperty("settled").GetBoolean(), result.Settled);
        }

        var asOf = Day(c.GetProperty("as_of"));
        Assert.Equal(expect.GetProperty("days_past_due").GetInt32(), Arrears.Position(rows, asOf).DaysPastDue);
        Assert.Equal(Dec(expect.GetProperty("late_charge_owed")), rows.Sum(i => Arrears.LateCharge(i, asOf)));
        Assert.Equal(Dec(expect.GetProperty("settlement_quote")), Settlement.Quote(rows, asOf));
    }
}
