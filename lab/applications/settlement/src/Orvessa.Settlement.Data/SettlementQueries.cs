using Dapper;

namespace Orvessa.Settlement.Data;

public sealed class SettlementQueries(Db db)
{
    private const string BatchColumns = "id, business_date, status, fingerprint, payout_total, payments, rate_revision, prepared_by, prepared_by_id, prepared_at, decided_by, decided_at, note, message_id, released_at, completed_at";

    private const string MerchantSelect = """
        SELECT m.code, m.name, m.country, m.iban, m.fee_bps, m.fee_per_sale, m.on_hold, m.hold_reason,
               COALESCE((SELECT SUM(b.amount) FROM stl.balance_entries b WHERE b.merchant_code = m.code), 0) AS balance
        FROM stl.merchants m
        """;

    public Task<IReadOnlyList<MerchantRow>> MerchantsAsync(string? search) => ListAsync<MerchantRow>(
        $"{MerchantSelect} WHERE @search IS NULL OR CHARINDEX(@search, m.name) > 0 OR m.code = @search ORDER BY m.code", new { search = Blank(search) });

    public async Task<MerchantRow?> MerchantAsync(string code) =>
        (await ListAsync<MerchantRow>($"{MerchantSelect} WHERE m.code = @code", new { code })).SingleOrDefault();

    public Task<IReadOnlyList<BankChangeRow>> BankChangesAsync(string code) => ListAsync<BankChangeRow>("""
        SELECT TOP 20 id, merchant_code, old_iban, new_iban, reason, status, requested_by, requested_by_id, requested_at, decided_by, decided_at
        FROM stl.bank_changes WHERE merchant_code = @code ORDER BY id DESC
        """, new { code });

    public Task<IReadOnlyList<BankChangeRow>> PendingBankChangesAsync() => ListAsync<BankChangeRow>(
        "SELECT id, merchant_code, old_iban, new_iban, reason, status, requested_by, requested_by_id, requested_at FROM stl.bank_changes WHERE status = 'Pending' ORDER BY id");

    public Task<IReadOnlyList<RateRow>> RatesAsync() => ListAsync<RateRow>(
        "SELECT TOP 40 business_date, currency, eur_per_unit, entered_by, revision FROM stl.current_rates ORDER BY business_date DESC, currency");

    public Task<IReadOnlyList<RateRow>> RatesForAsync(DateOnly date, int revision) => ListAsync<RateRow>(
        "SELECT business_date, currency, eur_per_unit, entered_by, revision FROM stl.rates WHERE business_date = @date AND revision = @revision ORDER BY currency", new { date, revision });

    public Task<IReadOnlyList<CaptureFileRow>> CaptureFilesAsync() => ListAsync<CaptureFileRow>("""
        SELECT TOP 60 f.business_date, f.sha256, f.lines, f.imported_by, f.imported_at,
               (SELECT b.status FROM stl.batches b WHERE b.business_date = f.business_date AND b.status <> 'Refused') AS batch_status
        FROM stl.capture_files f ORDER BY f.business_date DESC
        """);

    public Task<IReadOnlyList<BatchRow>> BatchesAsync() => ListAsync<BatchRow>($"SELECT TOP 60 {BatchColumns} FROM stl.batches ORDER BY id DESC");

    public async Task<BatchRow?> BatchAsync(int id) =>
        (await ListAsync<BatchRow>($"SELECT {BatchColumns} FROM stl.batches WHERE id = @id", new { id })).SingleOrDefault();

    public Task<IReadOnlyList<BatchItemRow>> ItemsAsync(int batchId) => ListAsync<BatchItemRow>("""
        SELECT merchant_code, merchant_name, country, iban, on_hold, sales, sales_eur, refunds_eur, chargebacks_eur, fees_eur, opening_balance, payout_eur,
               end_to_end_id, outcome, reason
        FROM stl.batch_items WHERE batch_id = @batchId ORDER BY merchant_code
        """, new { batchId });

    public Task<IReadOnlyList<AuditRow>> AuditAsync(string? actor) => ListAsync<AuditRow>(
        "SELECT TOP 200 at, actor, client_ip, action, entity, details FROM stl.audit_log WHERE @actor IS NULL OR actor = @actor ORDER BY id DESC",
        new { actor = Blank(actor) });

    public async Task<bool> ReadyAsync()
    {
        await using var conn = await db.OpenAsync();
        return await conn.ExecuteScalarAsync<int>("SELECT COUNT(*) FROM sys.tables WHERE schema_id = SCHEMA_ID('stl')") > 0;
    }

    private static string? Blank(string? value) => string.IsNullOrWhiteSpace(value) ? null : value.Trim();

    private async Task<IReadOnlyList<T>> ListAsync<T>(string sql, object? args = null)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<T>(sql, args)).AsList();
    }
}
