using System.Globalization;
using System.Text;
using System.Xml;
using System.Xml.Linq;

namespace Orvessa.Settlement.Domain;

public sealed record PaymentInstruction(string EndToEndId, string Creditor, string Country, string Iban, decimal Amount);

public sealed record Debtor(string Name, string Iban, string Bic);

public sealed record PaymentOutcome(string EndToEndId, bool Accepted, string? Reason);

public sealed record PaymentStatusReport(string MessageId, string OriginalMessageId, IReadOnlyList<PaymentOutcome> Outcomes);

public static class Iso20022
{
    public static readonly XNamespace Initiation = "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09";
    public static readonly XNamespace Status = "urn:iso:std:iso:20022:tech:xsd:pain.002.001.10";

    private static readonly XmlReaderSettings Safe = new()
    {
        DtdProcessing = DtdProcessing.Prohibit,
        XmlResolver = null,
        MaxCharactersInDocument = 20_000_000,
    };

    public static byte[] CreditTransfer(string messageId, DateTime createdUtc, DateOnly executeOn, Debtor debtor, IReadOnlyList<PaymentInstruction> payments)
    {
        ArgumentNullException.ThrowIfNull(debtor);
        ArgumentNullException.ThrowIfNull(payments);
        if (payments.Count == 0) throw new ArgumentException("A payment file needs at least one payment", nameof(payments));
        var total = Amount(payments.Sum(p => p.Amount));
        var count = payments.Count.ToString(CultureInfo.InvariantCulture);
        XElement E(string name, params object[] content) => new(Initiation + name, content);

        return Serialise(E("Document",
            E("CstmrCdtTrfInitn",
                E("GrpHdr",
                    E("MsgId", messageId),
                    E("CreDtTm", createdUtc.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture)),
                    E("NbOfTxs", count),
                    E("CtrlSum", total),
                    E("InitgPty", E("Nm", Name(debtor.Name)))),
                E("PmtInf",
                    E("PmtInfId", $"{messageId}-1"),
                    E("PmtMtd", "TRF"),
                    E("NbOfTxs", count),
                    E("CtrlSum", total),
                    E("PmtTpInf", E("SvcLvl", E("Cd", "SEPA"))),
                    E("ReqdExctnDt", E("Dt", executeOn.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture))),
                    E("Dbtr", E("Nm", Name(debtor.Name))),
                    E("DbtrAcct", E("Id", E("IBAN", debtor.Iban))),
                    E("DbtrAgt", E("FinInstnId", E("BICFI", debtor.Bic))),
                    E("ChrgBr", "SLEV"),
                    payments.Select(p => E("CdtTrfTxInf",
                        E("PmtId", E("EndToEndId", p.EndToEndId)),
                        E("Amt", new XElement(Initiation + "InstdAmt", new XAttribute("Ccy", "EUR"), Amount(p.Amount))),
                        E("Cdtr", E("Nm", Name(p.Creditor)), E("PstlAdr", E("Ctry", p.Country))),
                        E("CdtrAcct", E("Id", E("IBAN", p.Iban))),
                        E("RmtInf", E("Ustrd", $"OrvessaPay settlement {p.EndToEndId}"))))))));
    }

    public static (string MessageId, IReadOnlyList<PaymentInstruction> Payments) ReadCreditTransfer(byte[] content)
    {
        var root = Load(content, Initiation + "Document").Element(Initiation + "CstmrCdtTrfInitn") ?? throw new FormatException("Not a credit transfer");
        var header = root.Element(Initiation + "GrpHdr")!;
        var payments = root.Descendants(Initiation + "CdtTrfTxInf").Select(t => new PaymentInstruction(
            t.Descendants(Initiation + "EndToEndId").Single().Value,
            t.Element(Initiation + "Cdtr")!.Element(Initiation + "Nm")!.Value,
            t.Descendants(Initiation + "Ctry").Single().Value,
            t.Element(Initiation + "CdtrAcct")!.Descendants(Initiation + "IBAN").Single().Value,
            decimal.Parse(t.Descendants(Initiation + "InstdAmt").Single().Value, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture))).ToList();
        if (header.Element(Initiation + "NbOfTxs")!.Value != payments.Count.ToString(CultureInfo.InvariantCulture)
            || header.Element(Initiation + "CtrlSum")!.Value != Amount(payments.Sum(p => p.Amount)))
            throw new FormatException("The control totals do not agree with the payments");
        return (header.Element(Initiation + "MsgId")!.Value, payments);
    }

    public static byte[] StatusReport(PaymentStatusReport report, DateTime createdUtc)
    {
        ArgumentNullException.ThrowIfNull(report);
        XElement E(string name, params object[] content) => new(Status + name, content);
        return Serialise(E("Document",
            E("CstmrPmtStsRpt",
                E("GrpHdr", E("MsgId", report.MessageId), E("CreDtTm", createdUtc.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture))),
                E("OrgnlGrpInfAndSts", E("OrgnlMsgId", report.OriginalMessageId), E("OrgnlMsgNmId", "pain.001.001.09")),
                E("OrgnlPmtInfAndSts",
                    E("OrgnlPmtInfId", $"{report.OriginalMessageId}-1"),
                    report.Outcomes.Select(o => o.Accepted
                        ? E("TxInfAndSts", E("OrgnlEndToEndId", o.EndToEndId), E("TxSts", "ACSC"))
                        : E("TxInfAndSts", E("OrgnlEndToEndId", o.EndToEndId), E("TxSts", "RJCT"), E("StsRsnInf", E("Rsn", E("Cd", o.Reason ?? "MS03")))))))));
    }

    public static PaymentStatusReport ReadStatusReport(byte[] content)
    {
        var root = Load(content, Status + "Document").Element(Status + "CstmrPmtStsRpt") ?? throw new FormatException("Not a payment status report");
        var outcomes = root.Descendants(Status + "TxInfAndSts").Select(t =>
        {
            var status = t.Element(Status + "TxSts")?.Value;
            if (status is not ("ACSC" or "RJCT")) throw new FormatException($"Unexpected status {status}");
            return new PaymentOutcome(t.Element(Status + "OrgnlEndToEndId")!.Value, status == "ACSC", t.Descendants(Status + "Cd").FirstOrDefault()?.Value);
        }).ToList();
        return new PaymentStatusReport(
            root.Element(Status + "GrpHdr")!.Element(Status + "MsgId")!.Value,
            root.Element(Status + "OrgnlGrpInfAndSts")!.Element(Status + "OrgnlMsgId")!.Value,
            outcomes);
    }

    public static string Name(string value)
    {
        ArgumentNullException.ThrowIfNull(value);
        var plain = new StringBuilder();
        foreach (var c in value.Normalize(NormalizationForm.FormD))
        {
            if (CharUnicodeInfo.GetUnicodeCategory(c) == UnicodeCategory.NonSpacingMark) continue;
            plain.Append(char.IsAsciiLetterOrDigit(c) || "/-?:().,'+ ".Contains(c, StringComparison.Ordinal) ? c : ' ');
        }

        var text = string.Join(' ', plain.ToString().Split(' ', StringSplitOptions.RemoveEmptyEntries));
        return text.Length <= 70 ? text : text[..70].TrimEnd();
    }

    private static string Amount(decimal value) => value.ToString("F2", CultureInfo.InvariantCulture);

    private static XElement Load(byte[] content, XName expected)
    {
        using var stream = new MemoryStream(content);
        using var reader = XmlReader.Create(stream, Safe);
        var root = XDocument.Load(reader).Root;
        return root?.Name == expected ? root : throw new FormatException($"Expected {expected.LocalName} in {expected.NamespaceName}");
    }

    private static byte[] Serialise(XElement root)
    {
        using var stream = new MemoryStream();
        using (var writer = XmlWriter.Create(stream, new XmlWriterSettings { Encoding = new UTF8Encoding(false), Indent = true, NewLineChars = "\n" }))
            new XDocument(root).Save(writer);
        return stream.ToArray();
    }
}
