using System.Data;
using System.Globalization;
using System.Text;
using System.Text.Json;
using Dapper;
using Microsoft.Data.SqlClient;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Data;

public sealed class SettlementService(Db db, FileStore files, IFileSigner signer, IFileVerifier bank, Debtor debtor, TimeProvider time)
{
    private DateTime Now => time.GetUtcNow().UtcDateTime;

    public async Task<IReadOnlyList<DateOnly>> WaitingCapturesAsync()
    {
        await using var conn = await db.OpenAsync();
        var imported = (await conn.QueryAsync<DateOnly>("SELECT business_date FROM stl.capture_files")).ToHashSet();
        var setAside = (await conn.QueryAsync<(DateOnly Date, string Version)>("SELECT business_date, file_version FROM stl.set_aside_files")).ToHashSet();
        var waiting = new List<DateOnly>();
        foreach (var path in await files.ListAsync("captures"))
        {
            if (!CaptureFiles.TryDate(path, out var date) || imported.Contains(date) || (imported.Count > 0 && date < imported.Min())) continue;
            if (setAside.Any(s => s.Date == date) && await files.VersionAsync(path) is { } version && setAside.Contains((date, version))) continue;
            waiting.Add(date);
        }

        return waiting.Order().ToList();
    }

    public async Task<int> SetAsideAsync(DateOnly date, string? reason, Actor actor)
    {
        var stated = RequireReason(reason, "Give a reason of up to 200 characters");
        var path = CaptureFiles.NameFor(date);
        var version = await files.VersionAsync(path) ?? throw new SettlementException($"There is no capture file for {date:yyyy-MM-dd}");
        if (!(await WaitingCapturesAsync()).Contains(date)) throw new SettlementException("That file is not waiting");
        return await db.ExclusiveAsync(async (conn, tx) =>
        {
            await conn.ExecuteAsync("INSERT INTO stl.set_aside_files (business_date, file_version, reason, set_aside_by, set_aside_at) VALUES (@date, @version, @stated, @by, @now)",
                new { date, version, stated, by = actor.Name, now = Now }, tx);
            await AuditAsync(conn, tx, actor, "captures.set_aside", path, new { reason = stated, version });
            return 1;
        });
    }

    public async Task<int> ImportCapturesAsync(DateOnly date, Actor actor)
    {
        if (date > DateOnly.FromDateTime(Now)) throw new SettlementException("That business date is in the future");
        var content = await files.ReadAsync(CaptureFiles.NameFor(date)) ?? throw new SettlementException($"There is no capture file for {date:yyyy-MM-dd}");
        CaptureFile file;
        try
        {
            file = CaptureFiles.Parse(content, date);
        }
        catch (CaptureFileException e)
        {
            await RecordAsync(actor, "captures.refused", CaptureFiles.NameFor(date), new { reason = e.Message });
            throw new SettlementException($"The capture file was refused. {e.Message}");
        }

        return await db.ExclusiveAsync(async (conn, tx) =>
        {
            if (await CountAsync(conn, tx, "stl.capture_files WHERE business_date = @date", new { date }) > 0)
                throw new SettlementException("That business date is already imported");
            if (await CountAsync(conn, tx, "stl.capture_files HAVING MIN(business_date) > @date", new { date }) > 0)
                throw new SettlementException("That business date is before settlement began");
            var known = (await conn.QueryAsync<string>("SELECT code FROM stl.merchants", transaction: tx)).ToHashSet(StringComparer.Ordinal);
            if (file.Lines.FirstOrDefault(l => !known.Contains(l.MerchantCode)) is { } stranger)
                throw new SettlementException($"Merchant {stranger.MerchantCode} is not registered");
            await conn.ExecuteAsync("INSERT INTO stl.capture_files (business_date, sha256, lines, imported_by, imported_at) VALUES (@date, @sha, @lines, @by, @now)",
                new { date, sha = file.Sha256, lines = file.Lines.Count, by = actor.Name, now = Now }, tx);
            try
            {
                await BulkInsertAsync(conn, tx, file);
            }
            catch (SqlException e) when (e.Number is 2627 or 2601)
            {
                throw new SettlementException("The file repeats a reference that was already imported");
            }

            await AuditAsync(conn, tx, actor, "captures.imported", CaptureFiles.NameFor(date), new { lines = file.Lines.Count, sha256 = file.Sha256 });
            return file.Lines.Count;
        });
    }

    public Task<int> EnterRatesAsync(DateOnly date, decimal myr, decimal sgd, Actor actor) => db.ExclusiveAsync(async (conn, tx) =>
    {
        myr = decimal.Round(myr, 6);
        sgd = decimal.Round(sgd, 6);
        if (myr is <= 0 or >= 1 || sgd is <= 0 or >= 2)
            throw new SettlementException("Enter each rate as euro for one unit, for example 0.2105 for MYR and 0.6690 for SGD");
        if (await CountAsync(conn, tx, "stl.batches WHERE business_date = @date AND status <> 'Refused'", new { date }) > 0)
            throw new SettlementException("A batch already uses the rates for that date; finance must refuse it before they can be replaced");
        var revision = 1 + await conn.ExecuteScalarAsync<int>("SELECT COALESCE(MAX(revision), 0) FROM stl.rates WHERE business_date = @date", new { date }, tx);
        await conn.ExecuteAsync("INSERT INTO stl.rates (business_date, currency, eur_per_unit, entered_by, entered_at, revision) VALUES (@date, 'MYR', @myr, @by, @now, @revision), (@date, 'SGD', @sgd, @by, @now, @revision)",
            new { date, myr, sgd, by = actor.Name, now = Now, revision }, tx);
        await AuditAsync(conn, tx, actor, revision == 1 ? "rates.entered" : "rates.replaced", $"rates/{date:yyyy-MM-dd}", new { myr, sgd, revision });
        return revision;
    });

    public async Task<int> PrepareAsync(DateOnly date, Actor actor)
    {
        var waiting = await WaitingCapturesAsync();
        return await db.ExclusiveAsync((conn, tx) => PrepareAsync(conn, tx, date, waiting, actor));
    }

    private async Task<int> PrepareAsync(SqlConnection conn, SqlTransaction tx, DateOnly date, IReadOnlyList<DateOnly> waiting, Actor actor)
    {
        if (await CountAsync(conn, tx, "stl.capture_files WHERE business_date = @date", new { date }) == 0)
            throw new SettlementException("Import the capture file first");
        if (await CountAsync(conn, tx, "stl.batches WHERE business_date = @date AND status <> 'Refused'", new { date }) > 0)
            throw new SettlementException("That business date already has a batch");
        if (await CountAsync(conn, tx, "stl.batches WHERE status = 'Prepared'", null) > 0)
            throw new SettlementException("Another batch is waiting for approval");
        if (await CountAsync(conn, tx, """
            stl.capture_files f WHERE f.business_date < @date
            AND NOT EXISTS (SELECT 1 FROM stl.batches b WHERE b.business_date = f.business_date AND b.status <> 'Refused')
            """, new { date }) > 0)
            throw new SettlementException("Settle the earlier business dates first");
        if (waiting.Any(w => w < date)) throw new SettlementException("Import the earlier capture files first, or have finance set them aside");

        var items = await ComputeAsync(conn, tx, date);
        var total = items.Sum(i => i.PayoutEur);
        var id = await conn.ExecuteScalarAsync<int>("""
            INSERT INTO stl.batches (business_date, status, fingerprint, payout_total, payments, rate_revision, prepared_by, prepared_by_id, prepared_at)
            OUTPUT INSERTED.id VALUES (@date, 'Prepared', @fingerprint, @total, @payments, (SELECT MAX(revision) FROM stl.rates WHERE business_date = @date), @by, @byId, @now)
            """, new { date, fingerprint = Netting.Fingerprint(items), total, payments = items.Count(i => i.PayoutEur > 0), by = actor.Name, byId = actor.Id, now = Now }, tx);
        await conn.ExecuteAsync("""
            INSERT INTO stl.batch_items (batch_id, merchant_code, merchant_name, country, iban, on_hold, sales, sales_eur, refunds_eur, chargebacks_eur, fees_eur, opening_balance, payout_eur)
            VALUES (@id, @MerchantCode, @MerchantName, @Country, @Iban, @OnHold, @Sales, @SalesEur, @RefundsEur, @ChargebacksEur, @FeesEur, @OpeningBalance, @PayoutEur)
            """, items.Select(i => new
        {
            id, i.MerchantCode, i.MerchantName, i.Country, i.Iban, i.OnHold, i.Sales, i.SalesEur, i.RefundsEur, i.ChargebacksEur, i.FeesEur, i.OpeningBalance, i.PayoutEur,
        }), tx);
        await AuditAsync(conn, tx, actor, "batch.prepared", $"batch/{id}", new { date, total });
        return id;
    }

    public Task<int> RefuseAsync(int id, string? note, Actor actor) => db.ExclusiveAsync(async (conn, tx) =>
    {
        var reason = RequireReason(note, "Give a reason of up to 200 characters");
        var changed = await conn.ExecuteAsync("UPDATE stl.batches SET status = 'Refused', decided_by = @by, decided_by_id = @byId, decided_at = @now, note = @reason WHERE id = @id AND status = 'Prepared'",
            new { id, by = actor.Name, byId = actor.Id, now = Now, reason }, tx);
        if (changed == 0) throw new SettlementException("The batch is not waiting for approval");
        await AuditAsync(conn, tx, actor, "batch.refused", $"batch/{id}", new { reason });
        return changed;
    });

    public async Task ApproveAsync(int id, string? fingerprint, Actor actor)
    {
        await db.ExclusiveAsync(async (conn, tx) =>
        {
            var batch = await conn.QuerySingleOrDefaultAsync<BatchRow>("SELECT id, business_date, status, fingerprint, prepared_by, prepared_by_id FROM stl.batches WHERE id = @id", new { id }, tx)
                ?? throw new SettlementException("There is no such batch");
            if (batch.Status != "Prepared") throw new SettlementException("The batch is not waiting for approval");
            if (FourEyes.Refusal(batch.PreparedById, actor.Id) is { } refusal) throw new SettlementException(refusal);
            var items = await ComputeAsync(conn, tx, batch.BusinessDate);
            if (batch.Fingerprint != fingerprint || batch.Fingerprint != Netting.Fingerprint(items))
                throw new SettlementException("Balances, holds or bank accounts changed after the batch was prepared; refuse it and prepare it again");

            var now = Now;
            var number = id.ToString("D6", CultureInfo.InvariantCulture);
            var messageId = $"OEBV-{batch.BusinessDate:yyyyMMdd}-{number}";
            var paid = items.Where(i => i.PayoutEur > 0).ToList();
            byte[]? file = null;
            string? signature = null;
            if (paid.Count > 0)
            {
                file = Iso20022.CreditTransfer(messageId, now, BusinessDays.Next(DateOnly.FromDateTime(now)), debtor,
                    paid.Select(i => new PaymentInstruction(Reference(number, i), i.MerchantName, i.Country, i.Iban, i.PayoutEur)).ToList());
                signature = await DetachedSignature.SignAsync(signer, file);
            }

            var entries = items.Select(i => new { code = i.MerchantCode, id, kind = "Net", amount = i.NetEur, now })
                .Concat(paid.Select(i => new { code = i.MerchantCode, id, kind = "Payout", amount = -i.PayoutEur, now }))
                .Where(e => e.amount != 0);
            await conn.ExecuteAsync("INSERT INTO stl.balance_entries (merchant_code, batch_id, kind, amount, created_at) VALUES (@code, @id, @kind, @amount, @now)", entries, tx);
            await conn.ExecuteAsync("UPDATE stl.batch_items SET end_to_end_id = @reference WHERE batch_id = @id AND merchant_code = @code",
                paid.Select(i => new { reference = Reference(number, i), id, code = i.MerchantCode }), tx);
            await conn.ExecuteAsync("""
                UPDATE stl.batches SET status = @status, decided_by = @by, decided_by_id = @byId, decided_at = @now, message_id = @messageId, payment_file = @file, signature = @signature, completed_at = @completed
                WHERE id = @id
                """, new { id, status = file is null ? "Completed" : "Approved", by = actor.Name, byId = actor.Id, now, messageId, file, signature, completed = file is null ? now : (DateTime?)null }, tx);
            await AuditAsync(conn, tx, actor, "batch.approved", $"batch/{id}", new { messageId, payments = paid.Count, total = paid.Sum(i => i.PayoutEur) });
            return id;
        });
        await ReleaseAsync(id, actor);
    }

    public async Task ReleaseAsync(int id, Actor actor)
    {
        await using var conn = await db.OpenAsync();
        var batch = await conn.QuerySingleOrDefaultAsync<PaymentFileRow>(
            "SELECT message_id, payment_file, signature FROM stl.batches WHERE id = @id AND status = 'Approved'", new { id });
        if (batch is null) return;
        var path = $"payments/{batch.MessageId}.xml";
        await files.WriteOnceAsync($"{path}.jws", Encoding.ASCII.GetBytes(batch.Signature));
        await files.WriteOnceAsync(path, batch.PaymentFile);
        if (await conn.ExecuteAsync("UPDATE stl.batches SET status = 'Released', released_at = @now WHERE id = @id AND status = 'Approved'", new { id, now = Now }) > 0)
            await RecordAsync(actor, "batch.released", $"batch/{id}", new { file = path });
    }

    public async Task<int> ImportBankStatusAsync(Actor actor)
    {
        await using var conn = await db.OpenAsync();
        var waiting = (await conn.QueryAsync<BatchRow>("SELECT id, message_id FROM stl.batches WHERE status = 'Released' ORDER BY id")).AsList();
        var imported = 0;
        foreach (var batch in waiting)
        {
            var path = $"bank-status/{batch.MessageId}.xml";
            var content = await files.ReadAsync(path);
            var signature = await files.ReadAsync($"{path}.jws");
            if (content is null || signature is null) continue;
            using var key = await bank.PublicKeyAsync();
            if (!DetachedSignature.Verify(Encoding.ASCII.GetString(signature), content, key))
            {
                await RecordAsync(actor, "status.refused", $"batch/{batch.Id}", new { reason = "signature" });
                throw new SettlementException($"The bank's signature on {batch.MessageId} is not valid; nothing was recorded for it");
            }

            imported += await ApplyStatusAsync(batch.Id, batch.MessageId!, Iso20022.ReadStatusReport(content), actor);
        }

        return imported;
    }

    public Task<int> RequestBankChangeAsync(string code, string? iban, string? reason, Actor actor) => db.ExclusiveAsync(async (conn, tx) =>
    {
        var normalised = Iban.Normalise(iban);
        if (!Iban.IsValid(normalised)) throw new SettlementException("That IBAN is not valid");
        var confirmed = RequireReason(reason, "Say how the merchant confirmed the change, in up to 200 characters");
        var current = await conn.ExecuteScalarAsync<string?>("SELECT iban FROM stl.merchants WHERE code = @code", new { code }, tx) ?? throw new SettlementException("There is no such merchant");
        if (current == normalised) throw new SettlementException("That is already the merchant's account");
        if (await CountAsync(conn, tx, "stl.bank_changes WHERE merchant_code = @code AND status = 'Pending'", new { code }) > 0)
            throw new SettlementException("A change is already waiting for approval");
        var id = await conn.ExecuteScalarAsync<int>("""
            INSERT INTO stl.bank_changes (merchant_code, old_iban, new_iban, reason, status, requested_by, requested_by_id, requested_at)
            OUTPUT INSERTED.id VALUES (@code, @current, @normalised, @confirmed, 'Pending', @by, @byId, @now)
            """, new { code, current, normalised, confirmed, by = actor.Name, byId = actor.Id, now = Now }, tx);
        await AuditAsync(conn, tx, actor, "bank_change.requested", $"merchant/{code}", new { id, iban = Iban.Mask(normalised) });
        return id;
    });

    public Task<int> DecideBankChangeAsync(int id, bool approve, Actor actor) => db.ExclusiveAsync(async (conn, tx) =>
    {
        var change = await conn.QuerySingleOrDefaultAsync<BankChangeRow>("SELECT id, merchant_code, new_iban, status, requested_by_id FROM stl.bank_changes WHERE id = @id", new { id }, tx);
        if (change is not { Status: "Pending" }) throw new SettlementException("The change is not waiting for approval");
        if (FourEyes.Refusal(change.RequestedById, actor.Id) is { } refusal) throw new SettlementException(refusal);
        await conn.ExecuteAsync("UPDATE stl.bank_changes SET status = @status, decided_by = @by, decided_by_id = @byId, decided_at = @now WHERE id = @id",
            new { id, status = approve ? "Approved" : "Refused", by = actor.Name, byId = actor.Id, now = Now }, tx);
        if (approve) await conn.ExecuteAsync("UPDATE stl.merchants SET iban = @NewIban WHERE code = @MerchantCode", new { change.NewIban, change.MerchantCode }, tx);
        await AuditAsync(conn, tx, actor, approve ? "bank_change.approved" : "bank_change.refused", $"merchant/{change.MerchantCode}", new { id, iban = Iban.Mask(change.NewIban) });
        return id;
    });

    public Task<int> SetHoldAsync(string code, bool hold, string? reason, Actor actor) => db.ExclusiveAsync(async (conn, tx) =>
    {
        var stated = RequireReason(reason, "Give a reason of up to 200 characters");
        var changed = await conn.ExecuteAsync("UPDATE stl.merchants SET on_hold = @hold, hold_reason = @shown WHERE code = @code AND on_hold <> @hold",
            new { code, hold, shown = hold ? stated : null }, tx);
        if (changed == 0) throw new SettlementException(hold ? "Payouts are already on hold" : "Payouts are not on hold");
        await AuditAsync(conn, tx, actor, hold ? "merchant.held" : "merchant.released", $"merchant/{code}", new { reason = stated });
        return changed;
    });

    public async Task RecordAsync(Actor actor, string action, string entity, object? details = null)
    {
        await using var conn = await db.OpenAsync();
        await AuditAsync(conn, null, actor, action, entity, details);
    }

    private static string Reference(string batchNumber, SettlementItem item) => $"STL{batchNumber}{item.MerchantCode}";

    private static string RequireReason(string? value, string message) =>
        string.IsNullOrWhiteSpace(value) || value.Trim().Length > 200 || value.Any(char.IsControl) ? throw new SettlementException(message) : value.Trim();

    private static Task<int> CountAsync(SqlConnection conn, SqlTransaction tx, string from, object? args) =>
        conn.ExecuteScalarAsync<int>($"SELECT COUNT(*) FROM {from}", args, tx);

    private Task<int> ApplyStatusAsync(int id, string messageId, PaymentStatusReport report, Actor actor) => db.ExclusiveAsync(async (conn, tx) =>
    {
        if (await CountAsync(conn, tx, "stl.batches WHERE id = @id AND status = 'Released'", new { id }) == 0) return 0;
        var expected = (await conn.QueryAsync<BatchItemRow>("SELECT merchant_code, end_to_end_id, payout_eur FROM stl.batch_items WHERE batch_id = @id AND end_to_end_id IS NOT NULL", new { id }, tx))
            .ToDictionary(e => e.EndToEndId!, StringComparer.Ordinal);
        if (report.OriginalMessageId != messageId || report.Outcomes.Count != expected.Count
            || !report.Outcomes.Select(o => o.EndToEndId).ToHashSet(StringComparer.Ordinal).SetEquals(expected.Keys))
            throw new SettlementException($"The bank's report does not match the payments in {messageId}");
        await conn.ExecuteAsync("UPDATE stl.batch_items SET outcome = @outcome, reason = @reason WHERE batch_id = @id AND end_to_end_id = @reference",
            report.Outcomes.Select(o => new { id, reference = o.EndToEndId, outcome = o.Accepted ? "Paid" : "Rejected", reason = o.Accepted ? null : o.Reason }), tx);
        var rejected = report.Outcomes.Where(o => !o.Accepted).Select(o => expected[o.EndToEndId]).ToList();
        await conn.ExecuteAsync("INSERT INTO stl.balance_entries (merchant_code, batch_id, kind, amount, created_at) VALUES (@code, @id, 'Returned', @amount, @now)",
            rejected.Select(r => new { code = r.MerchantCode, id, amount = r.PayoutEur, now = Now }), tx);
        await conn.ExecuteAsync("UPDATE stl.batches SET status = 'Completed', completed_at = @now WHERE id = @id", new { id, now = Now }, tx);
        await AuditAsync(conn, tx, actor, "status.imported", $"batch/{id}", new { paid = report.Outcomes.Count - rejected.Count, rejected = rejected.Count });
        return 1;
    });

    private static async Task<IReadOnlyList<SettlementItem>> ComputeAsync(SqlConnection conn, SqlTransaction tx, DateOnly date)
    {
        var rates = (await conn.QueryAsync<RateRow>("SELECT currency, eur_per_unit FROM stl.current_rates WHERE business_date = @date", new { date }, tx))
            .ToDictionary(r => r.Currency, r => r.EurPerUnit, StringComparer.Ordinal);
        if (rates.Count < CaptureFiles.Currencies.Count) throw new SettlementException("Enter the exchange rates for that date first");
        var lines = (await conn.QueryAsync<(string Reference, string Merchant, string Kind, string Currency, decimal Amount)>(
            "SELECT reference, merchant_code, kind, currency, amount FROM stl.captures WHERE business_date = @date", new { date }, tx))
            .Select(c => new CaptureLine(c.Reference, c.Merchant, Enum.Parse<CaptureKind>(c.Kind), c.Currency, c.Amount));
        var merchants = (await conn.QueryAsync<MerchantRow>("""
            SELECT m.code, m.name, m.country, m.iban, m.fee_bps, m.fee_per_sale, m.on_hold, COALESCE(b.balance, 0) AS balance
            FROM stl.merchants m LEFT JOIN (SELECT merchant_code, SUM(amount) AS balance FROM stl.balance_entries GROUP BY merchant_code) b ON b.merchant_code = m.code
            """, transaction: tx)).Select(m => new MerchantPosition(m.Code, m.Name, m.Country, m.Iban, new FeePlan(m.FeeBps, m.FeePerSale), m.OnHold, m.Balance));
        return Netting.Compute(lines, rates, merchants);
    }

    private static async Task BulkInsertAsync(SqlConnection conn, SqlTransaction tx, CaptureFile file)
    {
        using var table = new DataTable { Locale = CultureInfo.InvariantCulture };
        table.Columns.Add("reference", typeof(string));
        table.Columns.Add("business_date", typeof(DateTime));
        table.Columns.Add("merchant_code", typeof(string));
        table.Columns.Add("kind", typeof(string));
        table.Columns.Add("currency", typeof(string));
        table.Columns.Add("amount", typeof(decimal));
        foreach (var l in file.Lines) table.Rows.Add(l.Reference, file.BusinessDate.ToDateTime(TimeOnly.MinValue), l.MerchantCode, l.Kind.ToString(), l.Currency, l.Amount);
        using var bulk = new SqlBulkCopy(conn, SqlBulkCopyOptions.CheckConstraints, tx) { DestinationTableName = "stl.captures", BatchSize = 5000 };
        foreach (DataColumn column in table.Columns) bulk.ColumnMappings.Add(column.ColumnName, column.ColumnName);
        await bulk.WriteToServerAsync(table);
    }

    private Task<int> AuditAsync(SqlConnection conn, SqlTransaction? tx, Actor actor, string action, string entity, object? details)
    {
        var json = details is null ? null : JsonSerializer.Serialize(details);
        if (json is { Length: > 1000 }) json = json[..1000];
        return conn.ExecuteAsync("INSERT INTO stl.audit_log (at, actor, actor_id, client_ip, action, entity, details) VALUES (@now, @name, @actorId, @ip, @action, @entity, @json)",
            new { now = Now, name = actor.Name, actorId = actor.Id, ip = actor.ClientIp, action, entity, json }, tx);
    }
}
