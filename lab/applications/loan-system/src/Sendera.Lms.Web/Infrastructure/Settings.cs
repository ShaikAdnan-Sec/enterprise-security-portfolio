using System.Data.Common;
using Dapper;
using Microsoft.Data.SqlClient;

namespace Sendera.Lms.Web.Infrastructure;

public sealed record LmsSettings(
    string ConnectionString,
    string BureauUrl,
    string BureauApiKey,
    string KeysDirectory,
    IReadOnlyList<string> TrustedProxyNetworks,
    string CaCertificate,
    string DataProtectionCertificate,
    string DataProtectionKey,
    byte[] LogKey)
{
    public static LmsSettings From(IConfiguration config)
    {
        ArgumentNullException.ThrowIfNull(config);
        string Required(string key) => config[key] is { Length: > 0 } v ? v : throw new InvalidOperationException($"{key} is not set");
        var connection = new SqlConnectionStringBuilder
        {
            DataSource = config["LMS_DB_HOST"] ?? "sqlserver",
            InitialCatalog = config["LMS_DB_NAME"] ?? "lms",
            UserID = config["LMS_DB_USER"] ?? "lms_app",
            Password = Required("LMS_DB_PASSWORD"),
            ApplicationName = "Sendera LMS",
            Encrypt = SqlConnectionEncryptOption.Strict,
            ServerCertificate = Required("LMS_DB_SERVER_CERTIFICATE"),
            ConnectTimeout = 15,
            MaxPoolSize = 50,
        };
        return new LmsSettings(
            connection.ConnectionString,
            Required("BUREAU_URL"),
            Required("BUREAU_API_KEY"),
            config["LMS_KEYS_DIR"] ?? "/var/lib/lms/keys",
            (config["LMS_TRUSTED_PROXIES"] ?? "172.16.0.0/12").Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries),
            Required("LMS_CA_CERTIFICATE"),
            Required("LMS_DATA_PROTECTION_CERTIFICATE"),
            Required("LMS_DATA_PROTECTION_KEY"),
            System.Text.Encoding.UTF8.GetBytes(Required("LMS_LOG_KEY")));
    }
}

public sealed class Db(LmsSettings settings)
{
    public async Task<SqlConnection> OpenAsync(CancellationToken ct = default)
    {
        var conn = new SqlConnection(settings.ConnectionString);
        await conn.OpenAsync(ct);
        return conn;
    }
}

public sealed class Clock
{
    private static readonly TimeZoneInfo Kuching = TimeZoneInfo.FindSystemTimeZoneById("Asia/Kuching");

    public DateTime UtcNow => DateTime.UtcNow;
    public DateOnly Today => DateOnly.FromDateTime(TimeZoneInfo.ConvertTimeFromUtc(DateTime.UtcNow, Kuching));
    public static DateTime Local(DateTime utc) => TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(utc, DateTimeKind.Utc), Kuching);
}

public sealed class DateOnlyHandler : SqlMapper.TypeHandler<DateOnly>
{
    public override DateOnly Parse(object value) => value switch
    {
        DateOnly d => d,
        DateTime dt => DateOnly.FromDateTime(dt),
        _ => DateOnly.Parse(value.ToString()!, System.Globalization.CultureInfo.InvariantCulture),
    };

    public override void SetValue(System.Data.IDbDataParameter parameter, DateOnly value)
    {
        ArgumentNullException.ThrowIfNull(parameter);
        parameter.DbType = System.Data.DbType.Date;
        parameter.Value = value.ToDateTime(TimeOnly.MinValue);
    }
}

public sealed class NullableDateOnlyHandler : SqlMapper.TypeHandler<DateOnly?>
{
    public override DateOnly? Parse(object value) => value is null or DBNull ? null : new DateOnlyHandler().Parse(value);

    public override void SetValue(System.Data.IDbDataParameter parameter, DateOnly? value)
    {
        ArgumentNullException.ThrowIfNull(parameter);
        parameter.DbType = System.Data.DbType.Date;
        parameter.Value = value is { } d ? d.ToDateTime(TimeOnly.MinValue) : DBNull.Value;
    }
}

public static class HealthProbe
{
    public static async Task<int> RunAsync()
    {
        try
        {
            using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(4) };
            using var response = await http.GetAsync(new Uri("http://127.0.0.1:8080/healthz"));
            return response.IsSuccessStatusCode ? 0 : 1;
        }
        catch (HttpRequestException)
        {
            return 1;
        }
        catch (TaskCanceledException)
        {
            return 1;
        }
    }
}

public static class DbExtensions
{
    public static async Task<T> InTransactionAsync<T>(this DbConnection conn, Func<DbTransaction, Task<T>> work)
    {
        ArgumentNullException.ThrowIfNull(conn);
        ArgumentNullException.ThrowIfNull(work);
        await using var tx = await conn.BeginTransactionAsync();
        var result = await work(tx);
        await tx.CommitAsync();
        return result;
    }
}
