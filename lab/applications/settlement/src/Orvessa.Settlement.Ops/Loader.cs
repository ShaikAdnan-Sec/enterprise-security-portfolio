using System.Globalization;
using System.Text;
using Dapper;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Ops;

public sealed class SteppedTime : TimeProvider
{
    public DateTimeOffset Current { get; set; } = DateTimeOffset.UtcNow;

    public override DateTimeOffset GetUtcNow() => Current;
}

public static class Loader
{
    public static async Task PublishAsync(string folder)
    {
        var files = OpsSettings.Files();
        await files.EnsureContainersAsync();
        var count = 0;
        foreach (var container in new[] { "onboarding", "captures" })
        {
            foreach (var path in Directory.EnumerateFiles(Path.Combine(folder, container)).Order(StringComparer.Ordinal))
            {
                await files.WriteOnceAsync($"{container}/{Path.GetFileName(path)}", await File.ReadAllBytesAsync(path));
                count++;
            }
        }

        Console.WriteLine($"published {count} files to storage");
    }

    private static readonly TimeSpan BankPatience = TimeSpan.FromMinutes(10);
    private static readonly string[] Needed = ["onboarding/merchants.csv", "onboarding/staff.csv", "onboarding/rates.csv"];

    public static async Task WaitForFilesAsync(TimeSpan patience, CancellationToken ct)
    {
        var files = OpsSettings.Files();
        var deadline = DateTime.UtcNow + patience;
        while (!Needed.All((await files.ListAsync("onboarding", ct)).Contains))
        {
            if (DateTime.UtcNow > deadline) throw new InvalidOperationException("The onboarding files did not reach storage in time");
            await Task.Delay(TimeSpan.FromSeconds(10), ct);
        }
    }

    public static async Task RunAsync()
    {
        var db = OpsSettings.Owner();
        var files = OpsSettings.Files();
        await using (var conn = await db.OpenAsync())
        {
            var merchants = (await RowsAsync(files, "onboarding/merchants.csv")).Select(r => new
            {
                code = r["code"], name = r["name"], country = r["country"], iban = r["iban"],
                bps = int.Parse(r["fee_bps"], CultureInfo.InvariantCulture), fee = Number(r["fee_per_sale"]),
                created = DateTime.Parse(r["onboarded"], CultureInfo.InvariantCulture),
            }).ToList();
            if (merchants.FirstOrDefault(m => !Iban.IsValid(m.iban)) is { } bad) throw new InvalidOperationException($"{bad.code} has an invalid IBAN");
            var known = (await conn.QueryAsync<string>("SELECT code FROM stl.merchants")).ToHashSet(StringComparer.Ordinal);
            var added = merchants.Where(m => !known.Contains(m.code)).ToList();
            await conn.ExecuteAsync("""
                INSERT INTO stl.merchants (code, name, country, iban, fee_bps, fee_per_sale, created_at) VALUES (@code, @name, @country, @iban, @bps, @fee, @created)
                """, added);
            Console.WriteLine($"registered {added.Count} of {merchants.Count} merchants");
        }

        var staff = await RowsAsync(files, "onboarding/staff.csv");
        var preparers = Actors(staff, Roles.Prepare);
        var approvers = Actors(staff, Roles.Approve);
        var time = new SteppedTime();
        var service = new SettlementService(db, files, OpsSettings.Signer("SETTLEMENT_SIGNING_KEY"), OpsSettings.Verifier("SETTLEMENT_BANK_PUBLIC_KEY"), OpsSettings.Debtor(), time);
        var queries = new SettlementQueries(db);
        var day = 0;
        var settled = 0;
        foreach (var rate in await RowsAsync(files, "onboarding/rates.csv"))
        {
            var date = DateOnly.ParseExact(rate["business_date"], "yyyy-MM-dd", CultureInfo.InvariantCulture);
            var preparer = preparers[day % preparers.Count];
            var approver = approvers[day % approvers.Count];
            var worked = BusinessDays.Next(date).ToDateTime(new TimeOnly(8, 10), DateTimeKind.Utc);
            var progress = await ProgressAsync(db, date);
            time.Current = worked;
            if (!progress.HasRates) await service.EnterRatesAsync(date, Number(rate["myr"]), Number(rate["sgd"]), preparer);
            if (rate["settled"] != "yes") continue;
            day++;
            if (progress.Status == "Completed") continue;
            if (!progress.HasCaptures) await service.ImportCapturesAsync(date, preparer);
            var batch = progress.Batch ?? await service.PrepareAsync(date, preparer);
            time.Current = worked.AddHours(2);
            if (progress.Status is null or "Prepared") await service.ApproveAsync(batch, (await queries.BatchAsync(batch))!.Fingerprint, approver);
            if (progress.Status == "Approved") await service.ReleaseAsync(batch, approver);
            time.Current = worked.AddHours(6);
            await WaitForBankAsync(service, preparer);
            settled++;
        }

        Console.WriteLine($"settled {settled} of {day} past business days");
    }

    private sealed record Progress(bool HasRates, bool HasCaptures, int? Batch, string? Status);

    private static async Task<Progress> ProgressAsync(Db db, DateOnly date)
    {
        await using var conn = await db.OpenAsync();
        var rates = await conn.ExecuteScalarAsync<int>("SELECT COUNT(*) FROM stl.rates WHERE business_date = @date", new { date });
        var captures = await conn.ExecuteScalarAsync<int>("SELECT COUNT(*) FROM stl.capture_files WHERE business_date = @date", new { date });
        var (batch, status) = await conn.QuerySingleOrDefaultAsync<(int?, string?)>("SELECT id, status FROM stl.batches WHERE business_date = @date AND status <> 'Refused'", new { date });
        return new Progress(rates > 0, captures > 0, batch, status);
    }

    private static async Task WaitForBankAsync(SettlementService service, Actor actor)
    {
        var deadline = DateTime.UtcNow + BankPatience;
        while (await service.ImportBankStatusAsync(actor) == 0)
        {
            if (DateTime.UtcNow > deadline) throw new InvalidOperationException("The bank did not report in time");
            await Task.Delay(TimeSpan.FromSeconds(1));
        }
    }

    private static List<Actor> Actors(IEnumerable<IReadOnlyDictionary<string, string>> staff, string role) =>
        staff.Where(s => s["role"] == role && s["history"] == "true").Select(s => new Actor(s["id"], s["username"], null)).ToList();

    private static decimal Number(string value) => decimal.Parse(value, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture);

    private static async Task<IReadOnlyList<IReadOnlyDictionary<string, string>>> RowsAsync(FileStore files, string path)
    {
        var content = await files.ReadAsync(path) ?? throw new InvalidOperationException($"{path} is not in storage");
        var lines = Encoding.UTF8.GetString(content).Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        var header = lines[0].Split(',');
        return lines.Skip(1).Select(l => l.Split(',')).Select(cells => cells.Length == header.Length
            ? (IReadOnlyDictionary<string, string>)header.Zip(cells).ToDictionary(p => p.First, p => p.Second, StringComparer.Ordinal)
            : throw new InvalidOperationException($"{path} has a malformed line")).ToList();
    }
}
