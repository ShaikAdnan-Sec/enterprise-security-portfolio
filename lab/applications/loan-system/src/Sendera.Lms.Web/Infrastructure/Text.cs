using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace Sendera.Lms.Web.Infrastructure;

public static partial class Text
{
    private const string FormulaStarts = "=+-@\t\r\n";

    [GeneratedRegex(@"^[A-Za-z][A-Za-z0-9 .'/@()&-]{0,119}$")]
    private static partial Regex AccountHolder();

    public static bool HasControl(string? value) => value is not null && value.Any(char.IsControl);

    public static bool IsAccountHolder(string? value) => value is not null && AccountHolder().IsMatch(value);

    public static string? TooLong(string label, string? value, int max) =>
        value is not null && value.Length > max ? $"{label} must be at most {max} characters" : null;

    public static string Cell(string? value)
    {
        var text = value ?? "";
        if (text.Length > 0 && FormulaStarts.Contains(text[0], StringComparison.Ordinal)) text = "'" + text;
        return text.IndexOfAny([',', '"', '\r', '\n']) >= 0 ? "\"" + text.Replace("\"", "\"\"", StringComparison.Ordinal) + "\"" : text;
    }

    public static string BankField(string? value)
    {
        var text = new string((value ?? "").Where(c => !char.IsControl(c) && c is not (',' or '"')).ToArray()).Trim();
        return text.TrimStart('=', '+', '-', '@');
    }

    public static string Flatten(string? value) =>
        value is null ? "" : string.Join(' ', value.Split(['\r', '\n', '\t'], StringSplitOptions.RemoveEmptyEntries)).Trim();

    public static string Fingerprint(string value, byte[] key) =>
        "unknown:" + Convert.ToHexStringLower(HMACSHA256.HashData(key, Encoding.UTF8.GetBytes(value)))[..16];
}
