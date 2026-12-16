using Azure.Core;
using Azure.Identity;
using Microsoft.Data.SqlClient;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Ops;

public static class OpsSettings
{
    public static string? Get(string key) => Environment.GetEnvironmentVariable(key);

    public static string Require(string key) => Db.Require(Get, key);

    public static TokenCredential Identity() =>
        new ManagedIdentityCredential(ManagedIdentityId.FromUserAssignedClientId(Require("AZURE_CLIENT_ID")));

    public static bool InAzure => Get("AZURE_CLIENT_ID") is { Length: > 0 };

    public static FileStore Files() => InAzure
        ? FileStore.FromIdentity(Require("SETTLEMENT_STORAGE_URL"), Identity())
        : FileStore.FromConnectionString(Require("SETTLEMENT_STORAGE_CONNECTION"));

    public static FileStore BankLedger() => InAzure
        ? FileStore.FromIdentity(Require("BANK_STORAGE_URL"), Identity())
        : FileStore.FromConnectionString(Require("BANK_STORAGE_CONNECTION"));

    public static IFileSigner Signer(string key) => IsVault(Require(key)) ? new KeyVaultKeyPair(new Uri(Require(key)), Identity()) : new PemSigner(Require(key));

    public static IFileVerifier Verifier(string key) => IsVault(Require(key)) ? new KeyVaultKeyPair(new Uri(Require(key)), Identity()) : new PemVerifier(Require(key));

    public static Debtor Debtor() => new("Orvessa Europe B.V.", Require("SETTLEMENT_DEBTOR_IBAN"), Require("SETTLEMENT_DEBTOR_BIC"));

    public static Db Owner() => Db.From(Get, "settlement_owner", "Settlement operations");

    public static string ServerAdministrator() => new SqlConnectionStringBuilder
    {
        DataSource = Require("SETTLEMENT_DB_HOST"),
        InitialCatalog = "master",
        UserID = "sa",
        Password = Require("MSSQL_SA_PASSWORD"),
        Encrypt = SqlConnectionEncryptOption.Strict,
        ServerCertificate = Require("SETTLEMENT_DB_SERVER_CERTIFICATE"),
        ConnectTimeout = 10,
    }.ConnectionString;

    private static bool IsVault(string key) => key.StartsWith("https://", StringComparison.Ordinal);
}
