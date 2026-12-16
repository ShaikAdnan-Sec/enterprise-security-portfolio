namespace Orvessa.Settlement.Domain;

public static class BusinessDays
{
    public static bool Is(DateOnly date) =>
        date.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday) && !TargetClosed(date);

    public static DateOnly Next(DateOnly date)
    {
        do date = date.AddDays(1);
        while (!Is(date));
        return date;
    }

    private static bool TargetClosed(DateOnly date)
    {
        var easter = Easter(date.Year);
        return (date.Month, date.Day) is (1, 1) or (5, 1) or (12, 25) or (12, 26) || date == easter.AddDays(-2) || date == easter.AddDays(1);
    }

    private static DateOnly Easter(int year)
    {
        var a = year % 19;
        var b = year / 100;
        var c = year % 100;
        var h = ((19 * a) + b - (b / 4) - ((b - ((b + 8) / 25) + 1) / 3) + 15) % 30;
        var l = (32 + (2 * (b % 4)) + (2 * (c / 4)) - h - (c % 4)) % 7;
        var m = (a + (11 * h) + (22 * l)) / 451;
        var n = h + l - (7 * m) + 114;
        return new DateOnly(year, n / 31, (n % 31) + 1);
    }
}
