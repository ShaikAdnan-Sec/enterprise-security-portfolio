using Sendera.Lms.Domain;

namespace Sendera.Lms.Tests;

public class ScheduleTests
{
    private static readonly DateOnly Disbursed = new(2026, 1, 31);

    [Fact]
    public void Flat_interest_is_charged_on_the_full_amount_for_the_whole_term()
    {
        var quote = FlatRateSchedule.Quote(10_000m, 18m, 12, Disbursed);
        Assert.Equal(1_800m, quote.TotalInterest);
        Assert.Equal(11_800m, quote.TotalRepayable);
        Assert.Equal(983.33m, quote.MonthlyInstalment);
    }

    [Fact]
    public void Instalments_add_up_exactly_to_principal_and_interest()
    {
        var quote = FlatRateSchedule.Quote(4_700m, 16m, 7, Disbursed);
        Assert.Equal(7, quote.Instalments.Count);
        Assert.Equal(4_700m, quote.Instalments.Sum(i => i.Principal));
        Assert.Equal(quote.TotalInterest, quote.Instalments.Sum(i => i.Interest));
    }

    [Fact]
    public void Due_dates_fall_monthly_and_clamp_to_month_end()
    {
        var quote = FlatRateSchedule.Quote(1_200m, 14m, 3, Disbursed);
        Assert.Equal([new DateOnly(2026, 2, 28), new DateOnly(2026, 3, 31), new DateOnly(2026, 4, 30)],
            quote.Instalments.Select(i => i.DueDate).ToArray());
    }

    [Fact]
    public void Effective_rate_matches_the_published_example_for_eighteen_percent_flat_over_a_year()
    {
        var quote = FlatRateSchedule.Quote(10_000m, 18m, 12, Disbursed);
        Assert.Equal(31.72m, quote.EffectiveAnnualRate);
    }

    [Fact]
    public void Effective_rate_of_an_interest_free_loan_is_zero()
    {
        Assert.Equal(0m, FlatRateSchedule.EffectiveRate(1_000m, [500m, 500m]));
    }

    [Theory]
    [InlineData("MBU")]
    [InlineData("MAG")]
    [InlineData("MBS")]
    public void Every_product_is_priced_within_the_statutory_cap(string code)
    {
        var product = Catalogue.Find(code);
        Assert.True(product.AnnualFlatRate <= Statute.RateCap(product.Secured));
        Assert.Empty(Catalogue.Validate(product, product.MinAmount, product.MinTermMonths));
    }

    [Fact]
    public void A_product_priced_above_the_cap_is_rejected()
    {
        var unlawful = Catalogue.MikroUsahawan with { AnnualFlatRate = 19m };
        Assert.Contains(Catalogue.Validate(unlawful, 5_000m, 12), e => e.Contains("statutory cap", StringComparison.Ordinal));
        var securedHigh = Catalogue.MikroAset with { AnnualFlatRate = 12.5m };
        Assert.Contains(Catalogue.Validate(securedHigh, 10_000m, 24), e => e.Contains("12%", StringComparison.Ordinal));
    }

    [Theory]
    [InlineData(900, 12, "between")]
    [InlineData(20_100, 12, "between")]
    [InlineData(5_050, 12, "multiples")]
    [InlineData(5_000, 48, "Term")]
    public void Amounts_and_terms_outside_the_product_are_rejected(int amount, int term, string message)
    {
        Assert.Contains(Catalogue.Validate(Catalogue.MikroUsahawan, amount, term), e => e.Contains(message, StringComparison.Ordinal));
    }
}
