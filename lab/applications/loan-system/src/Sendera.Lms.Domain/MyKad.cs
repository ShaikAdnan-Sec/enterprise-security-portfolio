using System.Globalization;
using System.Text.RegularExpressions;

namespace Sendera.Lms.Domain;

public sealed record MyKadNumber(string Value, DateOnly DateOfBirth, string BirthPlaceCode, char Gender);

public static partial class MyKad
{
    private static readonly HashSet<string> BirthPlaceCodes = BuildCodes();

    [GeneratedRegex(@"^(\d{2})(\d{2})(\d{2})-(\d{2})-(\d{4})$")]
    private static partial Regex Pattern();

    private static HashSet<string> BuildCodes()
    {
        var codes = new HashSet<string>();
        for (var i = 1; i <= 16; i++) codes.Add(i.ToString("00", CultureInfo.InvariantCulture));
        for (var i = 21; i <= 59; i++) codes.Add(i.ToString("00", CultureInfo.InvariantCulture));
        codes.Add("82");
        for (var i = 60; i <= 99; i++) codes.Add(i.ToString("00", CultureInfo.InvariantCulture));
        return codes;
    }

    public static string Normalise(string input)
    {
        ArgumentNullException.ThrowIfNull(input);
        var compact = input.Trim().Replace("-", "", StringComparison.Ordinal).Replace(" ", "", StringComparison.Ordinal);
        return compact.Length == 12 && compact.All(char.IsAsciiDigit)
            ? $"{compact[..6]}-{compact[6..8]}-{compact[8..]}"
            : input.Trim();
    }

    public static bool TryParse(string input, DateOnly today, out MyKadNumber? result)
    {
        result = null;
        if (string.IsNullOrWhiteSpace(input)) return false;
        var value = Normalise(input);
        var m = Pattern().Match(value);
        if (!m.Success) return false;
        var yy = int.Parse(m.Groups[1].Value, CultureInfo.InvariantCulture);
        var month = int.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture);
        var day = int.Parse(m.Groups[3].Value, CultureInfo.InvariantCulture);
        var year = 2000 + yy > today.Year ? 1900 + yy : 2000 + yy;
        if (month is < 1 or > 12 || day < 1 || day > DateTime.DaysInMonth(year, month)) return false;
        var dob = new DateOnly(year, month, day);
        if (dob > today) return false;
        if (!BirthPlaceCodes.Contains(m.Groups[4].Value)) return false;
        var last = m.Groups[5].Value[3] - '0';
        result = new MyKadNumber(value, dob, m.Groups[4].Value, last % 2 == 1 ? 'M' : 'F');
        return true;
    }

    public static int AgeOn(DateOnly dateOfBirth, DateOnly date)
    {
        var age = date.Year - dateOfBirth.Year;
        if (date < dateOfBirth.AddYears(age)) age--;
        return age;
    }

    public static string Mask(string value) =>
        string.IsNullOrEmpty(value) || value.Length < 4 ? "••••" : $"••••••-••-{value[^4..]}";
}
