using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Tests;

public sealed class RuleTests
{
    [Theory]
    [InlineData("NL91 ABNA 0417 1643 00", true)]
    [InlineData("DE89370400440532013000", true)]
    [InlineData("FR1420041010050500013M02606", true)]
    [InlineData("IE29AIBK93115212345678", true)]
    [InlineData("nl91abna0417164300", true)]
    [InlineData("NL91ABNA0417164301", false)]
    [InlineData("NL91ABNA041716430", false)]
    [InlineData("GB82WEST12345698765432", false)]
    [InlineData("", false)]
    [InlineData(null, false)]
    public void Ibans_are_checked_for_country_length_and_check_digits(string? value, bool valid) => Assert.Equal(valid, Iban.IsValid(value));

    [Fact]
    public void A_masked_iban_hides_the_account()
    {
        var masked = Iban.Mask("NL91ABNA0417164300");
        Assert.DoesNotContain("041716", masked, StringComparison.Ordinal);
        Assert.EndsWith("4300", masked, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData("2026-12-24", "2026-12-28")]
    [InlineData("2026-04-02", "2026-04-07")]
    [InlineData("2026-12-31", "2027-01-04")]
    [InlineData("2026-12-15", "2026-12-16")]
    public void Payments_execute_on_the_next_target_day(string from, string expected) =>
        Assert.Equal(DateOnly.Parse(expected, null), BusinessDays.Next(DateOnly.Parse(from, null)));

    [Fact]
    public void Nobody_approves_their_own_work()
    {
        Assert.NotNull(FourEyes.Refusal("a1", "A1"));
        Assert.Null(FourEyes.Refusal("a1", "b2"));
    }

    [Fact]
    public void The_entra_user_is_created_from_the_client_id_without_asking_the_directory()
    {
        var sql = Migrator.EntraUser("id-app]x", Guid.Parse("01020304-0506-0708-090a-0b0c0d0e0f10"));
        Assert.Equal("CREATE USER [id-app]]x] WITH SID = 0x0403020106050807090A0B0C0D0E0F10, TYPE = E", sql);
    }

    [Fact]
    public void In_azure_the_database_is_reached_with_the_managed_identity_and_no_password()
    {
        string? Setting(string key) => key switch { "SETTLEMENT_DB_HOST" => "sql.example", "AZURE_CLIENT_ID" => "id", _ => null };
        var text = Db.ConnectionString(Setting, "unused", "test");
        Assert.Contains("Active Directory Managed Identity", text.Replace("ActiveDirectoryManagedIdentity", "Active Directory Managed Identity", StringComparison.Ordinal), StringComparison.Ordinal);
        Assert.Contains("Encrypt=Strict", text, StringComparison.Ordinal);
        Assert.DoesNotContain("Password=", text, StringComparison.Ordinal);
    }
}
