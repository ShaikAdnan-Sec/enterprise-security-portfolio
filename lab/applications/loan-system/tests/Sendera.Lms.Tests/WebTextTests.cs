using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Tests;

public class WebTextTests
{
    [Theory]
    [InlineData("Lim Ah Kow", "Lim Ah Kow")]
    [InlineData("=HYPERLINK(\"http://x\")", "\"'=HYPERLINK(\"\"http://x\"\")\"")]
    [InlineData("+60 12", "'+60 12")]
    [InlineData("-1", "'-1")]
    [InlineData("@SUM(A1)", "'@SUM(A1)")]
    [InlineData("Tan, Mei Ling", "\"Tan, Mei Ling\"")]
    [InlineData("Ali\n=cmd|'/C calc'!A0", "\"Ali\n=cmd|'/C calc'!A0\"")]
    [InlineData("\r=1+1", "\"'\r=1+1\"")]
    public void Csv_cells_are_quoted_and_neutralised(string input, string expected) => Assert.Equal(expected, Text.Cell(input));

    [Theory]
    [InlineData("Ah Seng Trading", "Ah Seng Trading")]
    [InlineData("=evil,\"x\"\r\nD,next", "evilxDnext")]
    [InlineData("  -Lim  ", "Lim")]
    public void Bank_file_fields_cannot_break_the_record_or_start_a_formula(string input, string expected) =>
        Assert.Equal(expected, Text.BankField(input));

    [Theory]
    [InlineData("Jenny anak Ugak", true)]
    [InlineData("Ali @ Abu bin Hassan", true)]
    [InlineData("O'Neil Sdn. Bhd. (Kuching)", true)]
    [InlineData("=HYPERLINK(1)", false)]
    [InlineData("Ali\nBin", false)]
    [InlineData("", false)]
    public void Account_holders_follow_the_bank_name_pattern(string holder, bool valid) => Assert.Equal(valid, Text.IsAccountHolder(holder));

    [Fact]
    public void Control_characters_and_lengths_are_detected()
    {
        Assert.True(Text.HasControl("a\u0000b"));
        Assert.False(Text.HasControl("Kuching"));
        Assert.Null(Text.TooLong("Name", "abc", 3));
        Assert.Equal("Name must be at most 3 characters", Text.TooLong("Name", "abcd", 3));
    }

    [Fact]
    public void Unknown_usernames_are_recorded_as_a_fingerprint_not_as_typed()
    {
        var fingerprint = Text.Fingerprint("harvest-river-lantern-42");
        Assert.StartsWith("unknown:", fingerprint, StringComparison.Ordinal);
        Assert.DoesNotContain("harvest", fingerprint, StringComparison.Ordinal);
        Assert.Equal(fingerprint, Text.Fingerprint("harvest-river-lantern-42"));
    }

    [Theory]
    [InlineData("short", "jtan", "at least 12")]
    [InlineData("jtan-is-the-best-1", "jtan", "username")]
    [InlineData("Sendera@2026", "ali", "too common")]
    [InlineData("aaaaaaaaaaaaaaab", "ali", "repetitive")]
    public void Weak_passwords_are_refused(string password, string username, string reason) =>
        Assert.Contains(reason, Passwords.Weakness(password, username), StringComparison.Ordinal);

    [Fact]
    public void A_passphrase_is_accepted() => Assert.Null(Passwords.Weakness("harvest-river-lantern-42", "jtan"));
}
