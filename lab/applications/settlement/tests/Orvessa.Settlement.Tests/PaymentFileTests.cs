using System.Security.Cryptography;
using System.Text;
using System.Xml;
using Orvessa.Settlement.Domain;
using Orvessa.Settlement.Ops;

namespace Orvessa.Settlement.Tests;

public sealed class PaymentFileTests
{
    private static readonly Debtor Debtor = new("Orvessa Europe B.V.", "NL30XXLB0000000001", "XXLBNL2AXXX");
    private static readonly DateTime Created = new(2026, 12, 16, 9, 0, 0, DateTimeKind.Utc);

    private static byte[] File(params PaymentInstruction[] payments) => Iso20022.CreditTransfer("OEBV-20261215-000001", Created, new DateOnly(2026, 12, 17), Debtor, payments);

    private static PaymentInstruction Payment(decimal amount = 333.67m, string creditor = "Café Straße & Söhne", string id = "STL000001EU00001") =>
        new(id, creditor, "NL", "NL30XXLB0000000001", amount);

    [Fact]
    public void The_credit_transfer_reads_back_with_matching_totals()
    {
        var (message, payments) = Iso20022.ReadCreditTransfer(File(Payment(), Payment(10m, id: "STL000001EU00002")));
        Assert.Equal("OEBV-20261215-000001", message);
        Assert.Equal(343.67m, payments.Sum(p => p.Amount));
    }

    [Fact]
    public void Changed_totals_are_refused()
    {
        var text = Encoding.UTF8.GetString(File(Payment())).Replace(">333.67</InstdAmt>", ">933.67</InstdAmt>", StringComparison.Ordinal);
        Assert.Throws<FormatException>(() => Iso20022.ReadCreditTransfer(Encoding.UTF8.GetBytes(text)));
    }

    [Fact]
    public void Names_are_reduced_to_the_sepa_character_set()
    {
        Assert.Equal("Cafe Stra e Sohne", Iso20022.Name("Café Straße & Söhne"));
        Assert.Equal(70, Iso20022.Name(new string('a', 90)).Length);
    }

    [Fact]
    public void A_document_type_declaration_is_refused()
    {
        var hostile = "<!DOCTYPE d [<!ENTITY x SYSTEM \"file:///etc/passwd\">]><Document xmlns=\"urn:iso:std:iso:20022:tech:xsd:pain.002.001.10\">&x;</Document>";
        Assert.Throws<XmlException>(() => Iso20022.ReadStatusReport(Encoding.UTF8.GetBytes(hostile)));
    }

    [Fact]
    public void The_status_report_carries_acceptance_and_rejection()
    {
        var report = new PaymentStatusReport("BANK-1", "OEBV-1", [new("A", true, null), new("B", false, "AC04")]);
        var read = Iso20022.ReadStatusReport(Iso20022.StatusReport(report, Created));
        Assert.Equal(report.OriginalMessageId, read.OriginalMessageId);
        Assert.Equal(report.Outcomes, read.Outcomes);
    }

    [Fact]
    public async Task A_signature_holds_only_for_the_signed_bytes_and_key()
    {
        using var key = RSA.Create(3072);
        using var other = RSA.Create(3072);
        var path = Path.GetTempFileName();
        try
        {
            await System.IO.File.WriteAllTextAsync(path, key.ExportPkcs8PrivateKeyPem(), TestContext.Current.CancellationToken);
            using var signer = new PemSigner(path);
            var file = File(Payment());
            var jws = await DetachedSignature.SignAsync(signer, file, TestContext.Current.CancellationToken);
            Assert.True(DetachedSignature.Verify(jws, file, key));
            Assert.False(DetachedSignature.Verify(jws, File(Payment(333.68m)), key));
            Assert.False(DetachedSignature.Verify(jws, file, other));
            Assert.False(DetachedSignature.Verify("", file, key));
            Assert.False(DetachedSignature.Verify("e30..AAAA", file, key));
            Assert.False(DetachedSignature.Verify("not-a-signature", file, key));
        }
        finally
        {
            System.IO.File.Delete(path);
        }
    }

    [Theory]
    [InlineData("NL30XXLB0000000001", true)]
    [InlineData("NL31XXLB0000000001", false)]
    public void The_bank_pays_valid_accounts(string iban, bool paid) =>
        Assert.Equal(paid, Bank.Decide(new PaymentInstruction("X", "Y", "NL", iban, 1m)).Accepted);
}
