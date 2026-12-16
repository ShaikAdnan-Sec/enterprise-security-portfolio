using System.Buffers.Text;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace Orvessa.Settlement.Domain;

public interface IFileSigner
{
    Task<string> KeyIdAsync(CancellationToken ct = default);

    Task<byte[]> SignDigestAsync(byte[] sha256, CancellationToken ct = default);
}

public interface IFileVerifier
{
    Task<RSA> PublicKeyAsync(CancellationToken ct = default);
}

public static class DetachedSignature
{
    public const string Algorithm = "PS256";

    public static async Task<string> SignAsync(IFileSigner signer, byte[] payload, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(signer);
        var header = JsonSerializer.SerializeToUtf8Bytes(new SortedDictionary<string, string>(StringComparer.Ordinal)
        {
            ["alg"] = Algorithm,
            ["kid"] = await signer.KeyIdAsync(ct),
        });
        var encoded = Base64Url.EncodeToString(header);
        var signature = await signer.SignDigestAsync(Digest(encoded, payload), ct);
        return $"{encoded}..{Base64Url.EncodeToString(signature)}";
    }

    public static bool Verify(string? jws, byte[] payload, RSA key)
    {
        ArgumentNullException.ThrowIfNull(key);
        if (jws?.Trim().Split('.') is not [var header, "", var signature]) return false;
        try
        {
            using var parsed = JsonDocument.Parse(Base64Url.DecodeFromChars(header));
            return parsed.RootElement.TryGetProperty("alg", out var alg) && alg.GetString() == Algorithm
                && !parsed.RootElement.TryGetProperty("crit", out _)
                && key.VerifyHash(Digest(header, payload), Base64Url.DecodeFromChars(signature), HashAlgorithmName.SHA256, RSASignaturePadding.Pss);
        }
        catch (Exception e) when (e is FormatException or JsonException or CryptographicException or InvalidOperationException)
        {
            return false;
        }
    }

    private static byte[] Digest(string header, byte[] payload) =>
        SHA256.HashData(Encoding.ASCII.GetBytes($"{header}.{Base64Url.EncodeToString(payload)}"));
}

public sealed class PemSigner(string path) : IFileSigner, IDisposable
{
    private readonly RSA key = Load(path);

    public Task<string> KeyIdAsync(CancellationToken ct = default) => Task.FromResult(Thumbprint(key));

    public Task<byte[]> SignDigestAsync(byte[] sha256, CancellationToken ct = default) =>
        Task.FromResult(key.SignHash(sha256, HashAlgorithmName.SHA256, RSASignaturePadding.Pss));

    public void Dispose() => key.Dispose();

    public static string Thumbprint(RSA key)
    {
        ArgumentNullException.ThrowIfNull(key);
        var p = key.ExportParameters(false);
        var json = $$"""{"e":"{{Base64Url.EncodeToString(p.Exponent)}}","kty":"RSA","n":"{{Base64Url.EncodeToString(p.Modulus)}}"}""";
        return Base64Url.EncodeToString(SHA256.HashData(Encoding.ASCII.GetBytes(json)));
    }

    private static RSA Load(string path)
    {
        var rsa = RSA.Create();
        rsa.ImportFromPem(File.ReadAllText(path));
        return rsa;
    }
}

public sealed class PemVerifier(string path) : IFileVerifier
{
    public async Task<RSA> PublicKeyAsync(CancellationToken ct = default)
    {
        var rsa = RSA.Create();
        rsa.ImportFromPem(await File.ReadAllTextAsync(path, ct));
        return rsa;
    }
}
