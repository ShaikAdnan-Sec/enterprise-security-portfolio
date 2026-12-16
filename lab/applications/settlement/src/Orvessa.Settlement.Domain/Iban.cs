using System.Text.RegularExpressions;

namespace Orvessa.Settlement.Domain;

public static partial class Iban
{
    private static readonly Dictionary<string, int> Lengths = new(StringComparer.Ordinal)
    {
        ["AT"] = 20, ["BE"] = 16, ["DE"] = 22, ["ES"] = 24, ["FR"] = 27, ["IE"] = 22, ["IT"] = 27, ["LU"] = 20, ["NL"] = 18, ["PT"] = 25,
    };

    [GeneratedRegex("^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$")]
    private static partial Regex Shape();

    public static string Normalise(string? value) =>
        value is null ? "" : new string(value.Where(c => !char.IsWhiteSpace(c)).ToArray()).ToUpperInvariant();

    public static bool IsValid(string? value)
    {
        var iban = Normalise(value);
        return Shape().IsMatch(iban) && Lengths.TryGetValue(iban[..2], out var length) && iban.Length == length && Remainder(iban) == 1;
    }

    public static string Mask(string iban)
    {
        ArgumentNullException.ThrowIfNull(iban);
        return iban.Length < 10 ? "••••" : $"{iban[..4]} •••• {iban[^4..]}";
    }

    private static int Remainder(string iban)
    {
        var remainder = 0;
        foreach (var c in string.Concat(iban.AsSpan(4), iban.AsSpan(0, 4)))
        {
            var value = char.IsAsciiDigit(c) ? c - '0' : c - 'A' + 10;
            remainder = (remainder * (value > 9 ? 100 : 10) + value) % 97;
        }

        return remainder;
    }
}
