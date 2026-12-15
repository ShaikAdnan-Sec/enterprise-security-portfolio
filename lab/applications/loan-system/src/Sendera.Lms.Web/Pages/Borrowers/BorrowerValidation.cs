using System.Text.RegularExpressions;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages.Borrowers;

public static partial class BorrowerValidation
{
    [GeneratedRegex(@"^01\d-?\d{7,8}$")]
    private static partial Regex Mobile();

    [GeneratedRegex(@"^\d{8,20}$")]
    private static partial Regex Account();

    [GeneratedRegex(@"^\d{12}$")]
    private static partial Regex Ssm();

    public static IEnumerable<string> Name(string name)
    {
        if (string.IsNullOrWhiteSpace(name)) yield return "Enter the borrower's full name";
        if (Text.HasControl(name)) yield return "The name contains characters that are not allowed";
        if (Text.TooLong("The name", name, 120) is { } e) yield return e;
    }

    public static IEnumerable<string> Contact(string phone, string? email, string address, string town, string branch)
    {
        if (Text.HasControl(address) || Text.HasControl(email)) yield return "The address or email contains characters that are not allowed";
        if (Text.TooLong("The address", address, 160) is { } a) yield return a;
        if (Text.TooLong("The email", email, 120) is { } m) yield return m;
        if (!Mobile().IsMatch(phone ?? "")) yield return "Enter a Malaysian mobile number such as 012-8123456";
        if (!string.IsNullOrWhiteSpace(email) && !email.Contains('@', StringComparison.Ordinal)) yield return "Enter a valid email address";
        if (string.IsNullOrWhiteSpace(address)) yield return "Enter the address";
        if (!Reference.Towns.TryGetValue(branch, out var towns) || !towns.Contains(town)) yield return "Choose a town served by the branch";
    }

    public static IEnumerable<string> Money(decimal income, decimal expenses)
    {
        if (income <= 0 || income > 1_000_000) yield return "Monthly income must be between RM 1 and RM 1,000,000";
        if (expenses < 0 || expenses > 1_000_000) yield return "Monthly expenses must be between RM 0 and RM 1,000,000";
    }

    public static IEnumerable<string> Bank(string bank, string account, string holder)
    {
        if (!Reference.Banks.Contains(bank)) yield return "Choose a bank from the list";
        if (!Account().IsMatch(account ?? "")) yield return "The account number must be 8 to 20 digits";
        if (!Text.IsAccountHolder(holder)) yield return "Enter the account holder name as the bank holds it: letters, digits, spaces and . ' / @ ( ) & - only";
    }

    public static IEnumerable<string> Business(string name, string type, string? ssm)
    {
        if (string.IsNullOrWhiteSpace(name)) yield return "Enter the business name";
        if (Text.HasControl(name)) yield return "The business name contains characters that are not allowed";
        if (Text.TooLong("The business name", name, 120) is { } e) yield return e;
        if (!Reference.BusinessTypes.Contains(type)) yield return "Choose a business type from the list";
        if (!string.IsNullOrWhiteSpace(ssm) && !Ssm().IsMatch(ssm)) yield return "The SSM registration number has 12 digits";
    }
}
