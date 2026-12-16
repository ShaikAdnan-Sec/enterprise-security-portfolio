using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace Orvessa.Settlement.Domain;

public enum CaptureKind
{
    Sale,
    Refund,
    Chargeback,
}

public sealed record CaptureLine(string Reference, string MerchantCode, CaptureKind Kind, string Currency, decimal Amount);

public sealed record CaptureFile(DateOnly BusinessDate, IReadOnlyList<CaptureLine> Lines, string Sha256)
{
    public decimal Total => Lines.Sum(l => l.Amount);
}

public sealed class CaptureFileException(string message) : Exception(message);

public static partial class CaptureFiles
{
    public const int MaximumLines = 200_000;
    public const decimal MaximumAmount = 250_000m;
    public static readonly IReadOnlyList<string> Currencies = ["MYR", "SGD"];

    [GeneratedRegex("^captures/(?<date>[0-9]{4}-[0-9]{2}-[0-9]{2})[.]csv$")]
    private static partial Regex NamePattern();

    [GeneratedRegex("^OPX[0-9]{6}-[0-9]{7}$")]
    private static partial Regex ReferencePattern();

    [GeneratedRegex("^EU[0-9]{5}$")]
    private static partial Regex MerchantPattern();

    [GeneratedRegex("^[0-9]{1,6}[.][0-9]{2}$")]
    private static partial Regex AmountPattern();

    public static string NameFor(DateOnly date) => $"captures/{date.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture)}.csv";

    public static bool TryDate(string name, out DateOnly date)
    {
        var match = NamePattern().Match(name);
        date = default;
        return match.Success && DateOnly.TryParseExact(match.Groups["date"].Value, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out date);
    }

    public static CaptureFile Parse(byte[] content, DateOnly expectedDate)
    {
        ArgumentNullException.ThrowIfNull(content);
        var rows = Encoding.UTF8.GetString(content).Split('\n', StringSplitOptions.None).Select(r => r.TrimEnd('\r')).ToList();
        if (rows.Count > 0 && rows[^1].Length == 0) rows.RemoveAt(rows.Count - 1);
        if (rows.Count < 2) throw new CaptureFileException("The file has no header and trailer");
        if (rows.Count - 2 > MaximumLines) throw new CaptureFileException($"The file has more than {MaximumLines} lines");

        var header = rows[0].Split(',');
        if (header is not ["H", "ORVESSAPAY", var dateText] || dateText != expectedDate.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture))
            throw new CaptureFileException("The header does not match the file name");

        var lines = new List<CaptureLine>(rows.Count - 2);
        var seen = new HashSet<string>(StringComparer.Ordinal);
        for (var i = 1; i < rows.Count - 1; i++)
        {
            var line = ParseLine(rows[i], i + 1);
            if (!seen.Add(line.Reference)) throw new CaptureFileException($"Line {i + 1}: reference {line.Reference} appears twice");
            lines.Add(line);
        }

        var trailer = rows[^1].Split(',');
        if (trailer is not ["T", var count, var total]
            || !int.TryParse(count, NumberStyles.None, CultureInfo.InvariantCulture, out var declared)
            || !decimal.TryParse(total, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out var declaredTotal))
            throw new CaptureFileException("The trailer is missing or malformed");
        if (declared != lines.Count || declaredTotal != lines.Sum(l => l.Amount))
            throw new CaptureFileException("The trailer does not agree with the lines");

        return new CaptureFile(expectedDate, lines, Convert.ToHexStringLower(SHA256.HashData(content)));
    }

    private static CaptureLine ParseLine(string row, int number)
    {
        if (row.Split(',') is not ["D", var reference, var merchant, var kind, var currency, var amount])
            throw new CaptureFileException($"Line {number}: expected six fields");
        if (!ReferencePattern().IsMatch(reference)) throw new CaptureFileException($"Line {number}: bad reference");
        if (!MerchantPattern().IsMatch(merchant)) throw new CaptureFileException($"Line {number}: bad merchant code");
        var parsedKind = kind switch
        {
            "SALE" => CaptureKind.Sale,
            "REFUND" => CaptureKind.Refund,
            "CHARGEBACK" => CaptureKind.Chargeback,
            _ => throw new CaptureFileException($"Line {number}: unknown kind"),
        };
        if (!Currencies.Contains(currency)) throw new CaptureFileException($"Line {number}: unsupported currency");
        if (!AmountPattern().IsMatch(amount)) throw new CaptureFileException($"Line {number}: bad amount");
        var value = decimal.Parse(amount, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture);
        if (value is <= 0 or > MaximumAmount) throw new CaptureFileException($"Line {number}: amount out of range");
        return new CaptureLine(reference, merchant, parsedKind, currency, value);
    }
}
