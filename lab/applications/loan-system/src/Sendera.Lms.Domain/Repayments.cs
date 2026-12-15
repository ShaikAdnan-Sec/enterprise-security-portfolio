namespace Sendera.Lms.Domain;

public sealed class Instalment
{
    public required int Number { get; init; }
    public required DateOnly DueDate { get; init; }
    public required decimal PrincipalDue { get; init; }
    public decimal InterestDue { get; set; }
    public decimal PrincipalPaid { get; set; }
    public decimal InterestPaid { get; set; }
    public decimal LateChargePaid { get; set; }
    public decimal LateChargeAccrued { get; set; }
    public DateOnly? LateAccruedTo { get; set; }
    public DateOnly? PeriodStart { get; init; }
    public DateOnly? PaidOn { get; set; }

    public decimal Outstanding => PrincipalDue + InterestDue - PrincipalPaid - InterestPaid;
    public bool IsPaid => Outstanding <= 0m;
}

public sealed record Allocation(int Number, decimal LateCharge, decimal Interest, decimal Principal);

public sealed record AllocationResult(IReadOnlyList<Allocation> Lines, decimal Unapplied, decimal RebatedInterest, bool Settled);

public enum ArrearsBucket { Current, Days1To30, Days31To60, Days61To90, Days91To180, Over180 }

public sealed record ArrearsPosition(int DaysPastDue, ArrearsBucket Bucket, decimal OverdueAmount, decimal LateChargeAccrued, int InstalmentsInArrears);

public static class Arrears
{
    public static ArrearsBucket BucketFor(int daysPastDue) => daysPastDue switch
    {
        <= 0 => ArrearsBucket.Current,
        <= 30 => ArrearsBucket.Days1To30,
        <= 60 => ArrearsBucket.Days31To60,
        <= 90 => ArrearsBucket.Days61To90,
        <= 180 => ArrearsBucket.Days91To180,
        _ => ArrearsBucket.Over180,
    };

    public static string Label(ArrearsBucket bucket) => bucket switch
    {
        ArrearsBucket.Current => "Current",
        ArrearsBucket.Days1To30 => "1-30 days",
        ArrearsBucket.Days31To60 => "31-60 days",
        ArrearsBucket.Days61To90 => "61-90 days",
        ArrearsBucket.Days91To180 => "91-180 days",
        _ => "Over 180 days",
    };

    public static decimal LateCharge(Instalment instalment, DateOnly asOf)
    {
        ArgumentNullException.ThrowIfNull(instalment);
        return Math.Max(0m, instalment.LateChargeAccrued + Pending(instalment, asOf) - instalment.LateChargePaid);
    }

    public static void Accrue(Instalment instalment, DateOnly asOf)
    {
        ArgumentNullException.ThrowIfNull(instalment);
        var pending = Pending(instalment, asOf);
        if (instalment.IsPaid || asOf <= AccrualStart(instalment)) return;
        instalment.LateChargeAccrued += pending;
        instalment.LateAccruedTo = asOf;
    }

    private static DateOnly AccrualStart(Instalment instalment) =>
        instalment.LateAccruedTo is { } to && to > instalment.DueDate ? to : instalment.DueDate;

    private static decimal Pending(Instalment instalment, DateOnly asOf)
    {
        var start = AccrualStart(instalment);
        if (instalment.IsPaid || asOf <= start) return 0m;
        var days = asOf.DayNumber - start.DayNumber;
        return Math.Round(instalment.Outstanding * Statute.LateChargeAnnualRate / 100m * days / 365m, 2, MidpointRounding.AwayFromZero);
    }

    public static ArrearsPosition Position(IReadOnlyList<Instalment> instalments, DateOnly asOf)
    {
        ArgumentNullException.ThrowIfNull(instalments);
        var overdue = instalments.Where(i => !i.IsPaid && i.DueDate < asOf).OrderBy(i => i.DueDate).ToList();
        if (overdue.Count == 0) return new ArrearsPosition(0, ArrearsBucket.Current, 0m, 0m, 0);
        var dpd = asOf.DayNumber - overdue[0].DueDate.DayNumber;
        return new ArrearsPosition(dpd, BucketFor(dpd), overdue.Sum(i => i.Outstanding), overdue.Sum(i => LateCharge(i, asOf)), overdue.Count);
    }
}

public static class Settlement
{
    public static decimal Quote(IReadOnlyList<Instalment> instalments, DateOnly asOf)
    {
        ArgumentNullException.ThrowIfNull(instalments);
        var unpaid = instalments.Where(i => !i.IsPaid).ToList();
        var principal = unpaid.Sum(i => i.PrincipalDue - i.PrincipalPaid);
        var earnedInterest = unpaid.Where(i => !IsUnearned(i, asOf)).Sum(i => i.InterestDue - i.InterestPaid);
        var late = unpaid.Sum(i => Arrears.LateCharge(i, asOf));
        return principal + earnedInterest + late;
    }

    public static decimal Rebate(IReadOnlyList<Instalment> instalments, DateOnly asOf)
    {
        ArgumentNullException.ThrowIfNull(instalments);
        var unpaid = instalments.Where(i => !i.IsPaid).ToList();
        return unpaid.Where(i => IsUnearned(i, asOf)).Sum(i => i.InterestDue - i.InterestPaid);
    }

    public static bool IsUnearned(Instalment instalment, DateOnly asOf)
    {
        ArgumentNullException.ThrowIfNull(instalment);
        var start = instalment.PeriodStart ?? instalment.DueDate.AddMonths(-1).AddDays(1);
        return instalment.DueDate > asOf && start > asOf;
    }
}

public static class PaymentAllocator
{
    public static AllocationResult Apply(IList<Instalment> instalments, decimal amount, DateOnly receivedOn)
    {
        ArgumentNullException.ThrowIfNull(instalments);
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(amount);

        var ordered = instalments.Where(i => !i.IsPaid).OrderBy(i => i.Number).ToList();
        var rebate = 0m;
        if (amount >= Settlement.Quote(ordered, receivedOn))
        {
            rebate = Settlement.Rebate(ordered, receivedOn);
            foreach (var future in ordered.Where(i => Settlement.IsUnearned(i, receivedOn)).ToList())
                future.InterestDue = future.InterestPaid;
        }

        var remaining = amount;
        var lines = new List<Allocation>();
        foreach (var inst in ordered)
        {
            if (remaining <= 0) break;
            Arrears.Accrue(inst, receivedOn);
            var late = Math.Min(remaining, Arrears.LateCharge(inst, receivedOn));
            remaining -= late;
            var interest = Math.Min(remaining, inst.InterestDue - inst.InterestPaid);
            remaining -= interest;
            var principal = Math.Min(remaining, inst.PrincipalDue - inst.PrincipalPaid);
            remaining -= principal;
            if (late + interest + principal == 0) continue;
            inst.LateChargePaid += late;
            inst.InterestPaid += interest;
            inst.PrincipalPaid += principal;
            if (inst.IsPaid) inst.PaidOn = receivedOn;
            lines.Add(new Allocation(inst.Number, late, interest, principal));
        }

        return new AllocationResult(lines, remaining, rebate, instalments.All(i => i.IsPaid));
    }
}
