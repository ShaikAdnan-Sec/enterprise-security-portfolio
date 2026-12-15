using Sendera.Lms.Domain;

namespace Sendera.Lms.Tests;

public class MyKadTests
{
    private static readonly DateOnly Today = new(2026, 12, 15);

    [Theory]
    [InlineData("880412-13-5527", 1988, 4, 12, 'M')]
    [InlineData("880412135528", 1988, 4, 12, 'F')]
    [InlineData("000229-29-0012", 2000, 2, 29, 'F')]
    public void Valid_numbers_parse_with_date_of_birth_and_gender(string input, int y, int m, int d, char gender)
    {
        Assert.True(MyKad.TryParse(input, Today, out var parsed));
        Assert.Equal(new DateOnly(y, m, d), parsed!.DateOfBirth);
        Assert.Equal(gender, parsed.Gender);
        Assert.Equal(14, parsed.Value.Length);
    }

    [Theory]
    [InlineData("881312-13-5527")]
    [InlineData("880412-17-5527")]
    [InlineData("880412-13-552")]
    [InlineData("010229-13-0012")]
    [InlineData("880412-69-5527")]
    [InlineData("880412-73-5527")]
    [InlineData("880412-80-5527")]
    [InlineData("880412-95-5527")]
    [InlineData("301231-13-0001x")]
    [InlineData("hello")]
    [InlineData("")]
    public void Invalid_numbers_are_rejected(string input) => Assert.False(MyKad.TryParse(input, Today, out _));

    [Fact]
    public void Two_digit_years_after_the_current_year_belong_to_the_previous_century()
    {
        Assert.True(MyKad.TryParse("300101-13-0001", Today, out var parsed));
        Assert.Equal(1930, parsed!.DateOfBirth.Year);
        Assert.True(MyKad.TryParse("050101-28-0002", Today, out var young));
        Assert.Equal(2005, young!.DateOfBirth.Year);
    }

    [Fact]
    public void Age_is_counted_in_whole_years()
    {
        Assert.Equal(16, MyKad.AgeOn(new DateOnly(2009, 12, 16), Today));
        Assert.Equal(18, MyKad.AgeOn(new DateOnly(2008, 12, 15), Today));
    }

    [Fact]
    public void Masking_keeps_only_the_last_four_digits() => Assert.Equal("••••••-••-5527", MyKad.Mask("880412-13-5527"));
}
