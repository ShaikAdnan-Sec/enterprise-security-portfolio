namespace Orvessa.Settlement.Data;

public sealed record Actor(string Id, string Name, string? ClientIp);

public sealed class MerchantRow
{
    public string Code { get; init; } = "";
    public string Name { get; init; } = "";
    public string Country { get; init; } = "";
    public string Iban { get; init; } = "";
    public int FeeBps { get; init; }
    public decimal FeePerSale { get; init; }
    public bool OnHold { get; init; }
    public string? HoldReason { get; init; }
    public decimal Balance { get; init; }
}

public sealed class BankChangeRow
{
    public int Id { get; init; }
    public string MerchantCode { get; init; } = "";
    public string OldIban { get; init; } = "";
    public string NewIban { get; init; } = "";
    public string Reason { get; init; } = "";
    public string Status { get; init; } = "";
    public string RequestedBy { get; init; } = "";
    public string RequestedById { get; init; } = "";
    public DateTime RequestedAt { get; init; }
    public string? DecidedBy { get; init; }
    public DateTime? DecidedAt { get; init; }
}

public sealed class RateRow
{
    public DateOnly BusinessDate { get; init; }
    public string Currency { get; init; } = "";
    public decimal EurPerUnit { get; init; }
    public string EnteredBy { get; init; } = "";
    public int Revision { get; init; }
}

public sealed class CaptureFileRow
{
    public DateOnly BusinessDate { get; init; }
    public string Sha256 { get; init; } = "";
    public int Lines { get; init; }
    public string ImportedBy { get; init; } = "";
    public DateTime ImportedAt { get; init; }
    public string? BatchStatus { get; init; }
}

public sealed class BatchRow
{
    public int Id { get; init; }
    public DateOnly BusinessDate { get; init; }
    public string Status { get; init; } = "";
    public string Fingerprint { get; init; } = "";
    public decimal PayoutTotal { get; init; }
    public int Payments { get; init; }
    public int RateRevision { get; init; }
    public string PreparedBy { get; init; } = "";
    public string PreparedById { get; init; } = "";
    public DateTime PreparedAt { get; init; }
    public string? DecidedBy { get; init; }
    public DateTime? DecidedAt { get; init; }
    public string? Note { get; init; }
    public string? MessageId { get; init; }
    public DateTime? ReleasedAt { get; init; }
    public DateTime? CompletedAt { get; init; }
}

public sealed class BatchItemRow
{
    public string MerchantCode { get; init; } = "";
    public string MerchantName { get; init; } = "";
    public string Country { get; init; } = "";
    public string Iban { get; init; } = "";
    public bool OnHold { get; init; }
    public int Sales { get; init; }
    public decimal SalesEur { get; init; }
    public decimal RefundsEur { get; init; }
    public decimal ChargebacksEur { get; init; }
    public decimal FeesEur { get; init; }
    public decimal OpeningBalance { get; init; }
    public decimal PayoutEur { get; init; }
    public string? EndToEndId { get; init; }
    public string? Outcome { get; init; }
    public string? Reason { get; init; }
    public decimal ClosingBalance => OpeningBalance + SalesEur - RefundsEur - ChargebacksEur - FeesEur - PayoutEur;
}

public sealed class AuditRow
{
    public DateTime At { get; init; }
    public string Actor { get; init; } = "";
    public string? ClientIp { get; init; }
    public string Action { get; init; } = "";
    public string Entity { get; init; } = "";
    public string? Details { get; init; }
}

internal sealed class PaymentFileRow
{
    public string MessageId { get; init; } = "";
    public byte[] PaymentFile { get; init; } = [];
    public string Signature { get; init; } = "";
}
