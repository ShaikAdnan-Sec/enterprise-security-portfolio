using Orvessa.Settlement.Data;
using Orvessa.Settlement.Ops;

Db.Configure();
Bank CreateBank() => new(OpsSettings.Files(), OpsSettings.BankLedger(), OpsSettings.Signer("SETTLEMENT_BANK_SIGNING_KEY"), OpsSettings.Verifier("SETTLEMENT_PUBLIC_KEY"));

switch (args)
{
    case ["install"]:
        await Installer.RunAsync();
        return 0;
    case ["load", var folder]:
        await Loader.PublishAsync(folder);
        await Loader.RunAsync();
        return 0;
    case ["healthcheck"]:
        return await Probe.RunAsync();
    case ["prepare"]:
        return await Probe.ServeAsync(async (progress, ct) =>
        {
            await Installer.RunAsync();
            progress("waiting for the onboarding files");
            await Loader.WaitForFilesAsync(TimeSpan.FromMinutes(30), ct);
            progress("loading");
            await Loader.RunAsync();
            progress("ready");
        });
    case ["bank"]:
        return await Probe.ServeAsync(async (progress, ct) =>
        {
            var bank = CreateBank();
            var opened = false;
            while (!ct.IsCancellationRequested)
            {
                try
                {
                    if (!opened) await OpsSettings.BankLedger().EnsureContainersAsync(["ledger"], ct);
                    opened = true;
                    var pass = await bank.ProcessAsync(DateTime.UtcNow, ct);
                    progress(pass.Failed == 0 ? "ready" : "retrying");
                }
                catch (Exception e) when (e is not OperationCanceledException)
                {
                    progress("retrying");
                    await Console.Error.WriteLineAsync($"bank could not reach storage or the vault: {e.GetType().Name} {e.Message}");
                }

                await Task.Delay(TimeSpan.FromSeconds(int.Parse(OpsSettings.Get("BANK_INTERVAL_SECONDS") ?? "15", System.Globalization.CultureInfo.InvariantCulture)), ct);
            }
        });
    default:
        Console.Error.WriteLine("usage: install | load <folder> | prepare | bank | healthcheck");
        return 2;
}
