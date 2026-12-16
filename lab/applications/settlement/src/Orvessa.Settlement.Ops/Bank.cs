using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Ops;

public sealed record BankPass(int Answered, int Failed);

public sealed record ExecutedFile(string Sha256, string Report, string Signature);

public sealed class Bank(FileStore files, FileStore ledger, IFileSigner signer, IFileVerifier customer)
{
    public const string ClosedAccountEnding = "404";

    public async Task<BankPass> ProcessAsync(DateTime nowUtc, CancellationToken ct = default)
    {
        var answered = (await files.ListAsync("bank-status", ct)).ToHashSet(StringComparer.Ordinal);
        var processed = 0;
        var failed = 0;
        foreach (var path in (await files.ListAsync("payments", ct)).Where(p => p.EndsWith(".xml", StringComparison.Ordinal)).Order(StringComparer.Ordinal))
        {
            var name = path["payments/".Length..];
            if ((answered.Contains($"bank-status/{name}") && answered.Contains($"bank-status/{name}.jws")) || answered.Contains($"bank-status/{name}.refused")) continue;
            try
            {
                if (await AnswerAsync(path, name, nowUtc, ct)) processed++;
            }
            catch (SettlementException e)
            {
                await RefuseAsync(name, $"file cannot be used: {e.Message}", ct);
            }
            catch (Exception e) when (e is not OperationCanceledException)
            {
                failed++;
                await Console.Error.WriteLineAsync($"bank could not finish {name}: {e.GetType().Name} {e.Message}");
            }
        }

        return new BankPass(processed, failed);
    }

    public static PaymentOutcome Decide(PaymentInstruction payment)
    {
        ArgumentNullException.ThrowIfNull(payment);
        return Iban.IsValid(payment.Iban) && !payment.Iban.EndsWith(ClosedAccountEnding, StringComparison.Ordinal)
            ? new PaymentOutcome(payment.EndToEndId, true, null)
            : new PaymentOutcome(payment.EndToEndId, false, "AC04");
    }

    private async Task<bool> AnswerAsync(string path, string name, DateTime nowUtc, CancellationToken ct)
    {
        var content = await files.ReadAsync(path, ct);
        var signature = await files.ReadAsync($"{path}.jws", ct);
        if (content is null || signature is null) return false;
        using var key = await customer.PublicKeyAsync(ct);
        if (!DetachedSignature.Verify(Encoding.ASCII.GetString(signature), content, key)) return await RefuseAsync(name, "signature not valid", ct);

        var (messageId, payments) = Iso20022.ReadCreditTransfer(content);
        if (name != $"{messageId}.xml") return await RefuseAsync(name, "file name does not match the message", ct);

        var entry = $"ledger/{messageId}.json";
        var sha256 = Convert.ToHexStringLower(SHA256.HashData(content));
        var stored = await ledger.ReadAsync(entry, ct);
        if (stored is null)
        {
            var report = Iso20022.StatusReport(new PaymentStatusReport($"BANK-{messageId}", messageId, payments.Select(Decide).ToList()), nowUtc);
            stored = JsonSerializer.SerializeToUtf8Bytes(new ExecutedFile(sha256, Convert.ToBase64String(report), await DetachedSignature.SignAsync(signer, report, ct)));
            await ledger.WriteOnceAsync(entry, stored, ct);
            Console.WriteLine($"bank executed {name}: {payments.Count} payments");
        }

        var executed = JsonSerializer.Deserialize<ExecutedFile>(stored) ?? throw new InvalidOperationException($"{entry} is empty");
        if (executed.Sha256 != sha256) return await RefuseAsync(name, "message already executed with other content", ct);
        await files.ReplaceAsync($"bank-status/{name}.jws", Encoding.ASCII.GetBytes(executed.Signature), ct);
        await files.ReplaceAsync($"bank-status/{name}", Convert.FromBase64String(executed.Report), ct);
        return true;
    }

    private async Task<bool> RefuseAsync(string name, string reason, CancellationToken ct)
    {
        await files.WriteOnceAsync($"bank-status/{name}.refused", Encoding.ASCII.GetBytes(reason), ct);
        Console.WriteLine($"bank refused {name}: {reason}");
        return false;
    }
}
