namespace Sendera.Lms.Domain;

public sealed record ScheduledInstalment(int Number, DateOnly DueDate, decimal Principal, decimal Interest, DateOnly PeriodStart)
{
    public decimal Total => Principal + Interest;
}

public sealed record LoanQuote(
    decimal Amount,
    int TermMonths,
    decimal AnnualFlatRate,
    decimal TotalInterest,
    decimal MonthlyInstalment,
    decimal EffectiveAnnualRate,
    IReadOnlyList<ScheduledInstalment> Instalments)
{
    public decimal TotalRepayable => Amount + TotalInterest;

    public List<Instalment> ToInstalments() =>
        Instalments.Select(i => new Instalment
        {
            Number = i.Number, DueDate = i.DueDate, PrincipalDue = i.Principal, InterestDue = i.Interest, PeriodStart = i.PeriodStart,
        }).ToList();
}

public static class FlatRateSchedule
{
    public static decimal TotalInterest(decimal amount, decimal annualFlatRate, int termMonths) =>
        Math.Round(amount * annualFlatRate / 100m * termMonths / 12m, 2, MidpointRounding.AwayFromZero);

    public static LoanQuote Quote(decimal amount, decimal annualFlatRate, int termMonths, DateOnly disbursedOn)
    {
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(amount);
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(termMonths);
        ArgumentOutOfRangeException.ThrowIfNegative(annualFlatRate);

        var interest = TotalInterest(amount, annualFlatRate, termMonths);
        var principalEach = Math.Round(amount / termMonths, 2, MidpointRounding.AwayFromZero);
        var interestEach = Math.Round(interest / termMonths, 2, MidpointRounding.AwayFromZero);
        var lines = new List<ScheduledInstalment>(termMonths);
        for (var n = 1; n <= termMonths; n++)
        {
            var principal = n < termMonths ? principalEach : amount - principalEach * (termMonths - 1);
            var monthInterest = n < termMonths ? interestEach : interest - interestEach * (termMonths - 1);
            lines.Add(new ScheduledInstalment(n, disbursedOn.AddMonths(n), principal, monthInterest, n == 1 ? disbursedOn : disbursedOn.AddMonths(n - 1).AddDays(1)));
        }

        return new LoanQuote(amount, termMonths, annualFlatRate, interest, principalEach + interestEach,
            EffectiveRate(amount, lines.Select(l => l.Total).ToList()), lines);
    }

    public static decimal EffectiveRate(decimal amount, IReadOnlyList<decimal> payments)
    {
        ArgumentNullException.ThrowIfNull(payments);
        double Npv(double monthly) =>
            payments.Select((p, i) => (double)p / Math.Pow(1 + monthly, i + 1)).Sum() - (double)amount;

        double low = 0, high = 1;
        if (Npv(low) <= 0) return 0;
        for (var i = 0; i < 200; i++)
        {
            var mid = (low + high) / 2;
            if (Npv(mid) > 0) low = mid; else high = mid;
        }

        return Math.Round((decimal)(low * 12 * 100), 2, MidpointRounding.AwayFromZero);
    }
}
