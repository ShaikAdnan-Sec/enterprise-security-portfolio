namespace Orvessa.Settlement.Domain;

public static class Roles
{
    public const string Prepare = "Settlement.Prepare";
    public const string Approve = "Settlement.Approve";
    public const string Compliance = "Settlement.Compliance";
    public const string Administer = "Settlement.Administer";

    public static readonly IReadOnlyList<string> All = [Prepare, Approve, Compliance, Administer];

    public static string Display(string role) => role switch
    {
        Prepare => "Settlement Operations",
        Approve => "Finance",
        Compliance => "Compliance",
        Administer => "Platform administration",
        _ => "No role",
    };
}

public static class FourEyes
{
    public static string? Refusal(string preparedBy, string approver) =>
        string.Equals(preparedBy, approver, StringComparison.OrdinalIgnoreCase) ? "Someone other than the person who prepared this must approve it" : null;
}
