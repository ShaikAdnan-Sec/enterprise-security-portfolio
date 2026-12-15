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
        if (instalment.IsPaid || asOf <= instalment.DueDate) return 0m;
        var days = asOf.DayNumber - instalment.DueDate.DayNumber;
        var accrued = Math.Round(instalment.Outstanding * Statute.LateChargeAnnualRate / 100m * days / 365m, 2, MidpointRounding.AwayFromZero);
        return Math.Max(0m, accrued - instalment.LateChargePaid);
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
        var earnedInterest = unpaid.Where(i => !IsUnearned(unpaid, i, asOf)).Sum(i => i.InterestDue - i.InterestPaid);
        var late = unpaid.Sum(i => Arrears.LateCharge(i, asOf));
        return principal + earnedInterest + late;
    }

    public static decimal Rebate(IReadOnlyList<Instalment> instalments, DateOnly asOf)
    {
        ArgumentNullException.ThrowIfNull(instalments);
        var unpaid = instalments.Where(i => !i.IsPaid).ToList();
        return unpaid.Where(i => IsUnearned(unpaid, i, asOf)).Sum(i => i.InterestDue - i.InterestPaid);
    }

    public static bool IsUnearned(IReadOnlyList<Instalment> unpaid, Instalment instalment, DateOnly asOf)
    {
        ArgumentNullException.ThrowIfNull(unpaid);
        ArgumentNullException.ThrowIfNull(instalment);
        if (instalment.DueDate <= asOf) return false;
        var current = unpaid.Where(i => i.DueDate > asOf).MinBy(i => i.Number);
        return !ReferenceEquals(current, instalment);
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
            foreach (var future in ordered.Where(i => Settlement.IsUnearned(ordered, i, receivedOn)).ToList())
                future.InterestDue = future.InterestPaid;
        }

        var remaining = amount;
        var lines = new List<Allocation>();
        foreach (var inst in ordered)
        {
            if (remaining <= 0) break;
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
