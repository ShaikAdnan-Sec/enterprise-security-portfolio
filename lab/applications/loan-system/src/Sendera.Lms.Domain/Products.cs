namespace Sendera.Lms.Domain;

public sealed record Product(
    string Code,
    string Name,
    string Description,
    bool Secured,
    decimal AnnualFlatRate,
    decimal MinAmount,
    decimal MaxAmount,
    int MinTermMonths,
    int MaxTermMonths,
    decimal? FastTrackLimit);

public static class Statute
{
    public const decimal UnsecuredRateCap = 18m;
    public const decimal SecuredRateCap = 12m;
    public const decimal LateChargeAnnualRate = 8m;
    public const int MinimumBorrowerAge = 18;
    public const int MaximumBorrowerAgeAtMaturity = 70;

    public static decimal RateCap(bool secured) => secured ? SecuredRateCap : UnsecuredRateCap;
}

public static class Catalogue
{
    public static readonly Product MikroUsahawan = new(
        "MBU", "Mikro Usahawan", "Unsecured working capital for micro-businesses",
        false, 16.0m, 1_000m, 20_000m, 6, 36, 5_000m);

    public static readonly Product TaniLestari = new(
        "MAG", "Tani Lestari", "Unsecured seasonal financing for smallholders and fish farmers",
        false, 14.0m, 1_000m, 15_000m, 6, 24, 5_000m);

    public static readonly Product MikroAset = new(
        "MBS", "Mikro Aset", "Equipment and vehicle financing secured on the asset",
        true, 10.5m, 5_000m, 50_000m, 12, 60, null);

    public static IReadOnlyList<Product> All { get; } = [MikroUsahawan, TaniLestari, MikroAset];

    public static Product Find(string code) =>
        All.FirstOrDefault(p => p.Code == code) ?? throw new ArgumentException($"Unknown product {code}", nameof(code));

    public static IEnumerable<string> Validate(Product product, decimal amount, int termMonths)
    {
        ArgumentNullException.ThrowIfNull(product);
        if (product.AnnualFlatRate > Statute.RateCap(product.Secured))
            yield return $"Product rate {product.AnnualFlatRate}% exceeds the {Statute.RateCap(product.Secured)}% statutory cap";
        if (amount < product.MinAmount || amount > product.MaxAmount)
            yield return $"Amount must be between RM{product.MinAmount:N0} and RM{product.MaxAmount:N0}";
        if (amount % 100m != 0)
            yield return "Amount must be in multiples of RM100";
        if (termMonths < product.MinTermMonths || termMonths > product.MaxTermMonths)
            yield return $"Term must be between {product.MinTermMonths} and {product.MaxTermMonths} months";
    }
}
