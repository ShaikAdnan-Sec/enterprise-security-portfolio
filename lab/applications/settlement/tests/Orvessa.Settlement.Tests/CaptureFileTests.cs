using System.Text;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Tests;

public sealed class CaptureFileTests
{
    private static readonly DateOnly Day = new(2026, 12, 15);
    private const string Header = "H,ORVESSAPAY,2026-12-15";
    private const string Sale = "D,OPX261215-0000001,EU00001,SALE,MYR,120.50";
    private const string Refund = "D,OPX261215-0000002,EU00002,REFUND,SGD,20.00";

    private static CaptureFile Parse(params string[] lines) => CaptureFiles.Parse(Encoding.UTF8.GetBytes(string.Join('\n', lines) + "\n"), Day);

    [Fact]
    public void A_balanced_file_is_read()
    {
        var file = Parse(Header, Sale, Refund, "T,2,140.50");
        Assert.Equal(2, file.Lines.Count);
        Assert.Equal(140.50m, file.Total);
        Assert.Equal(CaptureKind.Refund, file.Lines[1].Kind);
        Assert.Equal(64, file.Sha256.Length);
    }

    [Theory]
    [InlineData("T,1,140.50")]
    [InlineData("T,2,140.49")]
    [InlineData("T,two,140.50")]
    [InlineData("D,OPX261215-0000003,EU00001,SALE,MYR,1.00")]
    public void A_trailer_that_does_not_agree_is_refused(string trailer) =>
        Assert.Throws<CaptureFileException>(() => Parse(Header, Sale, Refund, trailer));

    [Theory]
    [InlineData("D,OPX261215-0000001,EU00001,SALE,MYR")]
    [InlineData("D,OPX26-1,EU00001,SALE,MYR,120.50")]
    [InlineData("D,OPX261215-0000001,XX00001,SALE,MYR,120.50")]
    [InlineData("D,OPX261215-0000001,EU00001,GIFT,MYR,120.50")]
    [InlineData("D,OPX261215-0000001,EU00001,SALE,USD,120.50")]
    [InlineData("D,OPX261215-0000001,EU00001,SALE,MYR,120.5")]
    [InlineData("D,OPX261215-0000001,EU00001,SALE,MYR,-120.50")]
    [InlineData("D,OPX261215-0000001,EU00001,SALE,MYR,0.00")]
    [InlineData("D,OPX261215-0000001,EU00001,SALE,MYR,250000.01")]
    public void A_malformed_line_is_refused(string line) =>
        Assert.Throws<CaptureFileException>(() => Parse(Header, line, "T,1,120.50"));

    [Fact]
    public void A_repeated_reference_is_refused() =>
        Assert.Throws<CaptureFileException>(() => Parse(Header, Sale, Sale, "T,2,241.00"));

    [Fact]
    public void A_file_for_another_day_is_refused() =>
        Assert.Throws<CaptureFileException>(() => Parse("H,ORVESSAPAY,2026-12-14", Sale, "T,1,120.50"));

    [Theory]
    [InlineData("captures/2026-12-15.csv", true)]
    [InlineData("captures/2026-13-15.csv", false)]
    [InlineData("captures/../2026-12-15.csv", false)]
    [InlineData("payments/2026-12-15.csv", false)]
    public void Only_dated_names_are_capture_files(string name, bool expected) => Assert.Equal(expected, CaptureFiles.TryDate(name, out _));
}
