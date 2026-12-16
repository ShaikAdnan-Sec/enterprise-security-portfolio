using System.Security.Cryptography;
using Azure.Core;
using Azure.Security.KeyVault.Keys;
using Azure.Security.KeyVault.Keys.Cryptography;
using Orvessa.Settlement.Domain;

namespace Orvessa.Settlement.Data;

public sealed class KeyVaultKeyPair(Uri keyId, TokenCredential credential) : IFileSigner, IFileVerifier
{
    private readonly KeyClient keys = new(new Uri(keyId.GetLeftPart(UriPartial.Authority)), credential);
    private readonly string name = keyId.Segments[2].TrimEnd('/');

    public async Task<string> KeyIdAsync(CancellationToken ct = default)
    {
        using var rsa = await PublicKeyAsync(ct);
        return PemSigner.Thumbprint(rsa);
    }

    public async Task<byte[]> SignDigestAsync(byte[] sha256, CancellationToken ct = default)
    {
        var result = await keys.GetCryptographyClient(name).SignAsync(SignatureAlgorithm.PS256, sha256, ct);
        return result.Signature;
    }

    public async Task<RSA> PublicKeyAsync(CancellationToken ct = default)
    {
        KeyVaultKey key = await keys.GetKeyAsync(name, cancellationToken: ct);
        return key.Key.ToRSA();
    }
}
