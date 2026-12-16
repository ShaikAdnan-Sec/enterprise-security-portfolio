using System.Globalization;
using System.Security.Cryptography;
using System.Text;

namespace Orvessa.Settlement.Domain;

public sealed record FeePlan(int BasisPoints, decimal PerSale);

public sealed record MerchantPosition(string Code, string Name, string Country, string Iban, FeePlan Fees, bool OnHold, decimal OpeningBalance);

public sealed record SettlementItem(
    string MerchantCode,
    string MerchantName,
    string Country,
    string Iban,
    bool OnHold,
    int Sales,
    decimal SalesEur,
    decimal RefundsEur,
    decimal ChargebacksEur,
    decimal FeesEur,
    decimal OpeningBalance,
    decimal PayoutEur)
{
    public decimal NetEur => SalesEur - RefundsEur - ChargebacksEur - FeesEur;
    public decimal ClosingBalance => OpeningBalance + NetEur - PayoutEur;
}

public static class Netting
{
    public const decimal MinimumPayout = 10.00m;
    public const decimal ChargebackFee = 15.00m;

    public static decimal Round(decimal value) => decimal.Round(value, 2, MidpointRounding.ToEven);

    public static IReadOnlyList<SettlementItem> Compute(
        IEnumerable<CaptureLine> lines,
        IReadOnlyDictionary<string, decimal> eurPerUnit,
        IEnumerable<MerchantPosition> merchants)
    {
        ArgumentNullException.ThrowIfNull(lines);
        ArgumentNullException.ThrowIfNull(eurPerUnit);
        ArgumentNullException.ThrowIfNull(merchants);

        var byMerchant = lines.ToLookup(l => l.MerchantCode, StringComparer.Ordinal);
        var known = merchants.ToDictionary(m => m.Code, StringComparer.Ordinal);
        var unknown = byMerchant.Select(g => g.Key).FirstOrDefault(code => !known.ContainsKey(code));
        if (unknown is not null) throw new InvalidOperationException($"Merchant {unknown} is not registered");

        var items = new List<SettlementItem>();
        foreach (var merchant in known.Values.OrderBy(m => m.Code, StringComparer.Ordinal))
        {
            var own = byMerchant[merchant.Code].ToList();
            if (own.Count == 0 && merchant.OpeningBalance < MinimumPayout) continue;

            decimal Total(CaptureKind kind) => own.Where(l => l.Kind == kind)
                .GroupBy(l => l.Currency, StringComparer.Ordinal)
                .Sum(g => Round(g.Sum(l => l.Amount) * Rate(g.Key)));

            decimal Rate(string currency) => eurPerUnit.TryGetValue(currency, out var rate)
                ? rate
                : throw new InvalidOperationException($"No rate for {currency}");

            var sales = own.Count(l => l.Kind == CaptureKind.Sale);
            var salesEur = Total(CaptureKind.Sale);
            var chargebacks = own.Count(l => l.Kind == CaptureKind.Chargeback);
            var fees = Round(salesEur * merchant.Fees.BasisPoints / 10_000m) + sales * merchant.Fees.PerSale + chargebacks * ChargebackFee;
            var item = new SettlementItem(merchant.Code, merchant.Name, merchant.Country, merchant.Iban, merchant.OnHold, sales, salesEur,
                Total(CaptureKind.Refund), Total(CaptureKind.Chargeback), fees, merchant.OpeningBalance, 0m);
            var available = item.OpeningBalance + item.NetEur;
            items.Add(item with { PayoutEur = merchant.OnHold || available < MinimumPayout ? 0m : available });
        }

        return items;
    }

    public static string Fingerprint(IEnumerable<SettlementItem> items)
    {
        ArgumentNullException.ThrowIfNull(items);
        var text = new StringBuilder();
        foreach (var i in items.OrderBy(i => i.MerchantCode, StringComparer.Ordinal))
            text.Append(CultureInfo.InvariantCulture, $"{i.MerchantCode}|{i.Iban}|{i.OnHold}|{i.SalesEur:F2}|{i.RefundsEur:F2}|{i.ChargebacksEur:F2}|{i.FeesEur:F2}|{i.OpeningBalance:F2}|{i.PayoutEur:F2}\n");
        return Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(text.ToString())));
    }
}
