using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Tests;

public sealed class NettingTests
{
    private static readonly Dictionary<string, decimal> Rates = new() { ["MYR"] = 0.2100m, ["SGD"] = 0.6700m };

    private static MerchantPosition Merchant(decimal opening = 0, bool hold = false, string code = "EU00001") =>
        new(code, "Gouden Molen Hotel B.V.", "NL", "NL30XXLB0000000001", new FeePlan(150, 0.20m), hold, opening);

    private static CaptureLine Line(CaptureKind kind, decimal amount, string currency = "MYR", string code = "EU00001") =>
        new($"OPX261215-{Random.Shared.Next(10_000_000):D7}", code, kind, currency, amount);

    private static SettlementItem Single(MerchantPosition merchant, params CaptureLine[] lines) => Assert.Single(Netting.Compute(lines, Rates, [merchant]));

    [Fact]
    public void A_day_is_netted_converted_and_charged_to_the_cent()
    {
        var item = Single(Merchant(), Line(CaptureKind.Sale, 1000m), Line(CaptureKind.Sale, 500m), Line(CaptureKind.Sale, 100m, "SGD"), Line(CaptureKind.Refund, 200m));
        Assert.Equal(382.00m, item.SalesEur);
        Assert.Equal(42.00m, item.RefundsEur);
        Assert.Equal(5.73m + 0.60m, item.FeesEur);
        Assert.Equal(333.67m, item.PayoutEur);
        Assert.Equal(0m, item.ClosingBalance);
    }

    [Fact]
    public void A_chargeback_returns_the_sale_and_costs_a_fee()
    {
        var item = Single(Merchant(100m), Line(CaptureKind.Chargeback, 100m));
        Assert.Equal(21.00m, item.ChargebacksEur);
        Assert.Equal(15.00m, item.FeesEur);
        Assert.Equal(64.00m, item.PayoutEur);
    }

    [Fact]
    public void A_negative_day_is_carried_forward_and_recovered_from_the_next()
    {
        var first = Single(Merchant(), Line(CaptureKind.Refund, 1000m));
        Assert.Equal(0m, first.PayoutEur);
        Assert.Equal(-210.00m, first.ClosingBalance);
        var second = Single(Merchant(first.ClosingBalance), Line(CaptureKind.Sale, 2000m));
        Assert.Equal(420.00m - 6.30m - 0.20m - 210.00m, second.PayoutEur);
    }

    [Theory]
    [InlineData(9.99, 0)]
    [InlineData(10.00, 10.00)]
    public void Payouts_start_at_ten_euro(decimal opening, decimal paid)
    {
        var items = Netting.Compute([], Rates, [Merchant(opening)]);
        Assert.Equal(paid, items.Sum(i => i.PayoutEur));
    }

    [Fact]
    public void A_merchant_on_hold_is_settled_but_not_paid()
    {
        var item = Single(Merchant(hold: true), Line(CaptureKind.Sale, 1000m));
        Assert.Equal(0m, item.PayoutEur);
        Assert.Equal(item.NetEur, item.ClosingBalance);
    }

    [Fact]
    public void Conversion_rounds_each_currency_total_half_to_even()
    {
        Assert.Equal(0.02m, Netting.Round(0.025m));
        Assert.Equal(0.04m, Netting.Round(0.035m));
        var item = Single(Merchant(), Line(CaptureKind.Sale, 0.07m), Line(CaptureKind.Sale, 0.05m));
        Assert.Equal(0.03m, item.SalesEur);
    }

    [Fact]
    public void An_unregistered_merchant_or_a_missing_rate_stops_the_batch()
    {
        Assert.Throws<InvalidOperationException>(() => Netting.Compute([Line(CaptureKind.Sale, 1m, code: "EU99999")], Rates, [Merchant()]));
        Assert.Throws<InvalidOperationException>(() => Netting.Compute([Line(CaptureKind.Sale, 1m, "SGD")], new Dictionary<string, decimal> { ["MYR"] = 0.2m }, [Merchant()]));
    }

    [Fact]
    public void The_fingerprint_changes_with_the_account_the_hold_and_the_amount()
    {
        var item = Single(Merchant(), Line(CaptureKind.Sale, 1000m));
        var original = Netting.Fingerprint([item]);
        Assert.Equal(original, Netting.Fingerprint([item with { }]));
        Assert.NotEqual(original, Netting.Fingerprint([item with { Iban = "NL03XXLB0000000002" }]));
        Assert.NotEqual(original, Netting.Fingerprint([item with { OnHold = true }]));
        Assert.NotEqual(original, Netting.Fingerprint([item with { PayoutEur = item.PayoutEur + 0.01m }]));
    }
}
