using Azure;
using Azure.Core;
using Azure.Storage.Blobs;
using Azure.Storage.Blobs.Models;

namespace Orvessa.Settlement.Data;

public sealed class FileStore(BlobServiceClient service)
{
    public static readonly IReadOnlyList<string> Containers = ["captures", "payments", "bank-status", "onboarding"];
    public const long MaximumSize = 50L * 1024 * 1024;

    public static FileStore FromSasUrl(string url) => new(new BlobServiceClient(new Uri(url)));

    public static FileStore FromConnectionString(string value) => new(new BlobServiceClient(value));

    public static FileStore FromIdentity(string url, TokenCredential credential) => new(new BlobServiceClient(new Uri(url), credential));

    public Task EnsureContainersAsync(CancellationToken ct = default) => EnsureContainersAsync(Containers, ct);

    public async Task EnsureContainersAsync(IEnumerable<string> names, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(names);
        foreach (var name in names)
            await service.GetBlobContainerClient(name).CreateIfNotExistsAsync(PublicAccessType.None, cancellationToken: ct);
    }

    public async Task<IReadOnlyList<string>> ListAsync(string container, CancellationToken ct = default)
    {
        var files = new List<string>();
        await foreach (var blob in service.GetBlobContainerClient(container).GetBlobsAsync(new GetBlobsOptions(), ct))
            files.Add($"{container}/{blob.Name}");
        return files;
    }

    public async Task<string?> VersionAsync(string path, CancellationToken ct = default)
    {
        try
        {
            return (await Blob(path).GetPropertiesAsync(cancellationToken: ct)).Value.ETag.ToString("G");
        }
        catch (RequestFailedException e) when (e.Status == 404)
        {
            return null;
        }
    }

    public async Task<byte[]?> ReadAsync(string path, CancellationToken ct = default)
    {
        try
        {
            var blob = Blob(path);
            var properties = await blob.GetPropertiesAsync(cancellationToken: ct);
            if (properties.Value.ContentLength > MaximumSize) throw new SettlementException($"{path} is larger than {MaximumSize / 1024 / 1024} MB");
            var content = await blob.DownloadContentAsync(ct);
            return content.Value.Content.ToArray();
        }
        catch (RequestFailedException e) when (e.Status == 404)
        {
            return null;
        }
    }

    public async Task WriteOnceAsync(string path, byte[] content, CancellationToken ct = default)
    {
        try
        {
            await Blob(path).UploadAsync(BinaryData.FromBytes(content), new BlobUploadOptions { Conditions = new BlobRequestConditions { IfNoneMatch = ETag.All } }, ct);
        }
        catch (RequestFailedException e) when (e.Status is 409 or 412)
        {
            var existing = await ReadAsync(path, ct);
            if (existing is null || !existing.AsSpan().SequenceEqual(content)) throw new SettlementException($"{path} already exists with different content");
        }
    }

    public Task ReplaceAsync(string path, byte[] content, CancellationToken ct = default) =>
        Blob(path).UploadAsync(BinaryData.FromBytes(content), overwrite: true, ct);

    private BlobClient Blob(string path)
    {
        var slash = path.IndexOf('/', StringComparison.Ordinal);
        return service.GetBlobContainerClient(path[..slash]).GetBlobClient(path[(slash + 1)..]);
    }
}
