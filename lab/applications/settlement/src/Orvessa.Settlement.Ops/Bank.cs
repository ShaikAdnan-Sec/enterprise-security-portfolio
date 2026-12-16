using System.Text;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Ops;

public sealed class Bank(FileStore files, IFileSigner signer, IFileVerifier customer)
{
    public const string ClosedAccountEnding = "404";

    public async Task<int> ProcessAsync(DateTime nowUtc, CancellationToken ct = default)
    {
        var answered = (await files.ListAsync("bank-status", ct)).ToHashSet(StringComparer.Ordinal);
        var processed = 0;
        foreach (var path in (await files.ListAsync("payments", ct)).Where(p => p.EndsWith(".xml", StringComparison.Ordinal)).Order(StringComparer.Ordinal))
        {
            var name = path["payments/".Length..];
            if (answered.Contains($"bank-status/{name}") || answered.Contains($"bank-status/{name}.refused")) continue;
            var content = await files.ReadAsync(path, ct);
            var signature = await files.ReadAsync($"{path}.jws", ct);
            if (content is null || signature is null) continue;
            using var key = await customer.PublicKeyAsync(ct);
            if (!DetachedSignature.Verify(Encoding.ASCII.GetString(signature), content, key))
            {
                await files.WriteOnceAsync($"bank-status/{name}.refused", Encoding.ASCII.GetBytes("signature not valid"), ct);
                Console.WriteLine($"bank refused {name}: signature not valid");
                continue;
            }

            var (messageId, payments) = Iso20022.ReadCreditTransfer(content);
            var report = Iso20022.StatusReport(new PaymentStatusReport($"BANK-{messageId}", messageId, payments.Select(Decide).ToList()), nowUtc);
            await files.WriteOnceAsync($"bank-status/{name}.jws", Encoding.ASCII.GetBytes(await DetachedSignature.SignAsync(signer, report, ct)), ct);
            await files.WriteOnceAsync($"bank-status/{name}", report, ct);
            Console.WriteLine($"bank executed {name}: {payments.Count} payments");
            processed++;
        }

        return processed;
    }

    public static PaymentOutcome Decide(PaymentInstruction payment)
    {
        ArgumentNullException.ThrowIfNull(payment);
        return Iban.IsValid(payment.Iban) && !payment.Iban.EndsWith(ClosedAccountEnding, StringComparison.Ordinal)
            ? new PaymentOutcome(payment.EndToEndId, true, null)
            : new PaymentOutcome(payment.EndToEndId, false, "AC04");
    }
}
