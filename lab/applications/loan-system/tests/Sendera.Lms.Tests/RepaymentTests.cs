using Sendera.Lms.Domain;

namespace Sendera.Lms.Tests;

public class RepaymentTests
{
    private static List<Instalment> Loan(decimal amount = 6_000m, decimal rate = 16m, int term = 6, DateOnly? disbursed = null) =>
        FlatRateSchedule.Quote(amount, rate, term, disbursed ?? new DateOnly(2026, 1, 15)).Instalments
            .Select(i => new Instalment { Number = i.Number, DueDate = i.DueDate, PrincipalDue = i.Principal, InterestDue = i.Interest })
            .ToList();

    [Fact]
    public void A_loan_with_nothing_overdue_is_current()
    {
        var position = Arrears.Position(Loan(), new DateOnly(2026, 2, 10));
        Assert.Equal(ArrearsBucket.Current, position.Bucket);
        Assert.Equal(0, position.DaysPastDue);
    }

    [Fact]
    public void Days_past_due_count_from_the_oldest_unpaid_instalment()
    {
        var loan = Loan();
        var position = Arrears.Position(loan, new DateOnly(2026, 4, 20));
        Assert.Equal(64, position.DaysPastDue);
        Assert.Equal(ArrearsBucket.Days61To90, position.Bucket);
        Assert.Equal(3, position.InstalmentsInArrears);
        Assert.Equal(loan.Take(3).Sum(i => i.Outstanding), position.OverdueAmount);
    }

    [Theory]
    [InlineData(0, ArrearsBucket.Current)]
    [InlineData(1, ArrearsBucket.Days1To30)]
    [InlineData(30, ArrearsBucket.Days1To30)]
    [InlineData(31, ArrearsBucket.Days31To60)]
    [InlineData(90, ArrearsBucket.Days61To90)]
    [InlineData(91, ArrearsBucket.Days91To180)]
    [InlineData(181, ArrearsBucket.Over180)]
    public void Buckets_follow_the_ageing_bands(int days, ArrearsBucket bucket) => Assert.Equal(bucket, Arrears.BucketFor(days));

    [Fact]
    public void Late_charge_accrues_daily_at_eight_percent_a_year_on_the_overdue_instalment()
    {
        var first = Loan()[0];
        Assert.Equal(0m, Arrears.LateCharge(first, first.DueDate));
        var charge = Arrears.LateCharge(first, first.DueDate.AddDays(73));
        Assert.Equal(Math.Round(first.Outstanding * 0.08m * 73m / 365m, 2, MidpointRounding.AwayFromZero), charge);
    }

    [Fact]
    public void Late_charge_accrued_before_a_partial_payment_is_kept()
    {
        var loan = Loan();
        var first = loan[0];
        var outstandingAtStart = first.Outstanding;
        var partialOn = first.DueDate.AddDays(28);
        var accruedToPartial = Math.Round(outstandingAtStart * 0.08m * 28m / 365m, 2, MidpointRounding.AwayFromZero);
        PaymentAllocator.Apply(loan, accruedToPartial + 50m, partialOn);
        Assert.Equal(accruedToPartial, first.LateChargePaid);
        var later = partialOn.AddDays(31);
        var expected = Math.Round(first.Outstanding * 0.08m * 31m / 365m, 2, MidpointRounding.AwayFromZero);
        Assert.Equal(expected, Arrears.LateCharge(first, later));
        Assert.True(expected > 0m);
    }

    [Fact]
    public void A_backdated_payment_accrues_no_negative_late_charge()
    {
        var loan = Loan();
        var first = loan[0];
        Arrears.Accrue(first, first.DueDate.AddDays(40));
        var accrued = first.LateChargeAccrued;
        Assert.Equal(accrued, Arrears.LateCharge(first, first.DueDate.AddDays(10)));
    }

    [Fact]
    public void Settling_on_a_due_date_rebates_the_month_that_has_not_started()
    {
        var loan = Loan();
        var on = loan[0].DueDate;
        var expected = 6_000m + loan[0].InterestDue;
        Assert.Equal(expected, Settlement.Quote(loan, on));
        Assert.Equal(loan.Skip(1).Sum(i => i.InterestDue), Settlement.Rebate(loan, on));
    }

    [Fact]
    public void Payments_settle_late_charge_then_interest_then_principal_of_the_oldest_instalment()
    {
        var loan = Loan();
        var paidOn = loan[0].DueDate.AddDays(30);
        var late = Arrears.LateCharge(loan[0], paidOn);
        var result = PaymentAllocator.Apply(loan, late + loan[0].InterestDue + 100m, paidOn);
        var line = Assert.Single(result.Lines);
        Assert.Equal(late, line.LateCharge);
        Assert.Equal(loan[0].InterestDue, line.Interest);
        Assert.Equal(100m, line.Principal);
        Assert.False(loan[0].IsPaid);
    }

    [Fact]
    public void A_payment_covering_two_instalments_marks_both_paid()
    {
        var loan = Loan();
        var result = PaymentAllocator.Apply(loan, loan[0].Outstanding + loan[1].Outstanding, loan[0].DueDate);
        Assert.Equal(2, result.Lines.Count);
        Assert.True(loan[0].IsPaid && loan[1].IsPaid);
        Assert.False(result.Settled);
        Assert.Equal(0m, result.Unapplied);
    }

    [Fact]
    public void Early_settlement_charges_interest_to_the_next_due_date_and_rebates_the_rest()
    {
        var loan = Loan();
        PaymentAllocator.Apply(loan, loan[0].Outstanding, loan[0].DueDate);
        var asOf = loan[1].DueDate.AddDays(-5);
        var quote = Settlement.Quote(loan, asOf);
        var unearned = loan.Skip(2).Sum(i => i.InterestDue);
        Assert.Equal(6_000m - loan[0].PrincipalDue + loan[1].InterestDue, quote);
        var result = PaymentAllocator.Apply(loan, quote, asOf);
        Assert.True(result.Settled);
        Assert.Equal(unearned, result.RebatedInterest);
        Assert.Equal(0m, result.Unapplied);
    }

    [Fact]
    public void Settlement_quote_includes_overdue_interest_and_late_charges()
    {
        var loan = Loan();
        var asOf = loan[1].DueDate.AddDays(10);
        var expected = 6_000m + loan[0].InterestDue + loan[1].InterestDue + loan[2].InterestDue + Arrears.LateCharge(loan[0], asOf) + Arrears.LateCharge(loan[1], asOf);
        Assert.Equal(expected, Settlement.Quote(loan, asOf));
    }

    [Fact]
    public void Paying_the_final_instalment_early_is_not_treated_as_a_rebate()
    {
        var loan = Loan();
        foreach (var inst in loan.Take(5)) PaymentAllocator.Apply(loan, inst.Outstanding, inst.DueDate);
        var last = loan[^1];
        var result = PaymentAllocator.Apply(loan, last.Outstanding, last.DueDate.AddDays(-4));
        Assert.True(result.Settled);
        Assert.Equal(0m, result.RebatedInterest);
        Assert.Equal(0m, result.Unapplied);
    }

    [Fact]
    public void A_payment_above_the_settlement_quote_leaves_the_excess_unapplied()
    {
        var loan = Loan();
        var quote = Settlement.Quote(loan, loan[0].DueDate);
        var result = PaymentAllocator.Apply(loan, quote + 50m, loan[0].DueDate);
        Assert.True(result.Settled);
        Assert.Equal(50m, result.Unapplied);
    }
}
