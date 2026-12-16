using Orvessa.Settlement.Data;

namespace Orvessa.Settlement.Ops;

public static class Installer
{
    private const string Database = "settlement";

    public static async Task RunAsync()
    {
        if (!OpsSettings.InAzure)
        {
            await Migrator.CreateDatabaseAsync(OpsSettings.ServerAdministrator(), Database,
                "settlement_owner", OpsSettings.Require("SETTLEMENT_DB_PASSWORD"), "settlement_app", OpsSettings.Require("SETTLEMENT_APP_PASSWORD"));
        }

        var db = OpsSettings.Owner();
        foreach (var version in await Migrator.ApplyAsync(db)) Console.WriteLine($"applied migration {version}");
        if (OpsSettings.InAzure)
        {
            var name = OpsSettings.Require("SETTLEMENT_APP_IDENTITY_NAME");
            await Migrator.AddApplicationUserAsync(db, name, Migrator.EntraUser(name, Guid.Parse(OpsSettings.Require("SETTLEMENT_APP_IDENTITY_CLIENT_ID"))));
        }
        else
        {
            await Migrator.AddApplicationUserAsync(db, "settlement_app", Migrator.LoginUser("settlement_app"));
            await OpsSettings.Files().EnsureContainersAsync();
        }

        Console.WriteLine("database ready");
    }
}
