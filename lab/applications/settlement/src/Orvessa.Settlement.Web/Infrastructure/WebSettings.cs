using Azure.Core;
using Azure.Identity;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Web.Infrastructure;

public sealed record WebSettings(
    string Authority,
    string? MetadataAddress,
    string ClientId,
    string? ClientSecret,
    string? IdentityClientId,
    string StorageSasUrl,
    string SigningKey,
    string BankPublicKey,
    string DataProtectionKey,
    string? DataProtectionCertificate,
    Debtor Debtor,
    IReadOnlyList<string> TrustedProxies)
{
    public static WebSettings From(Func<string, string?> setting)
    {
        ArgumentNullException.ThrowIfNull(setting);
        return new WebSettings(
            Db.Require(setting, "OIDC_AUTHORITY"),
            setting("OIDC_METADATA_ADDRESS"),
            Db.Require(setting, "OIDC_CLIENT_ID"),
            setting("OIDC_CLIENT_SECRET"),
            setting("AZURE_CLIENT_ID"),
            Db.Require(setting, "SETTLEMENT_STORAGE_SAS_URL"),
            Db.Require(setting, "SETTLEMENT_SIGNING_KEY"),
            Db.Require(setting, "SETTLEMENT_BANK_PUBLIC_KEY"),
            Db.Require(setting, "SETTLEMENT_DATA_PROTECTION_KEY"),
            setting("SETTLEMENT_DATA_PROTECTION_CERTIFICATE"),
            new Debtor("Orvessa Europe B.V.", Db.Require(setting, "SETTLEMENT_DEBTOR_IBAN"), Db.Require(setting, "SETTLEMENT_DEBTOR_BIC")),
            Db.Require(setting, "SETTLEMENT_TRUSTED_PROXIES").Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries));
    }

    public TokenCredential Identity() => new ManagedIdentityCredential(ManagedIdentityId.FromUserAssignedClientId(
        IdentityClientId ?? throw new InvalidOperationException("AZURE_CLIENT_ID is not set")));

    public IFileSigner Signer() => IsVault(SigningKey) ? new KeyVaultKeyPair(new Uri(SigningKey), Identity()) : new PemSigner(SigningKey);

    public IFileVerifier Bank() => IsVault(BankPublicKey) ? new KeyVaultKeyPair(new Uri(BankPublicKey), Identity()) : new PemVerifier(BankPublicKey);

    public static bool IsVault(string key) => key?.StartsWith("https://", StringComparison.Ordinal) == true;
}
