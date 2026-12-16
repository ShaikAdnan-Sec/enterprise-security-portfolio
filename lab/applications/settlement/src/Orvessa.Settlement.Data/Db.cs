using Dapper;
using Microsoft.Data.SqlClient;

namespace Orvessa.Settlement.Data;

public sealed class Db(string connectionString)
{
    public static Db From(Func<string, string?> setting, string user, string applicationName) =>
        new(ConnectionString(setting, user, applicationName));

    public static string ConnectionString(Func<string, string?> setting, string user, string applicationName)
    {
        ArgumentNullException.ThrowIfNull(setting);
        var builder = new SqlConnectionStringBuilder
        {
            DataSource = Require(setting, "SETTLEMENT_DB_HOST"),
            InitialCatalog = setting("SETTLEMENT_DB_NAME") ?? "settlement",
            ApplicationName = applicationName,
            Encrypt = SqlConnectionEncryptOption.Strict,
            ConnectTimeout = 60,
            ConnectRetryCount = 5,
            ConnectRetryInterval = 10,
            MaxPoolSize = 30,
        };
        if (setting("AZURE_CLIENT_ID") is { Length: > 0 } clientId)
        {
            builder.Authentication = SqlAuthenticationMethod.ActiveDirectoryManagedIdentity;
            builder.UserID = clientId;
        }
        else
        {
            builder.UserID = user;
            builder.Password = Require(setting, "SETTLEMENT_DB_PASSWORD");
            builder.ServerCertificate = Require(setting, "SETTLEMENT_DB_SERVER_CERTIFICATE");
        }

        return builder.ConnectionString;
    }

    public static string Require(Func<string, string?> setting, string key)
    {
        ArgumentNullException.ThrowIfNull(setting);
        return setting(key) is { Length: > 0 } value ? value : throw new InvalidOperationException($"{key} is not set");
    }

    public static void Configure()
    {
        DefaultTypeMap.MatchNamesWithUnderscores = true;
        SqlMapper.AddTypeHandler(new DateOnlyHandler());
    }

    public async Task<SqlConnection> OpenAsync(CancellationToken ct = default)
    {
        var conn = new SqlConnection(connectionString);
        await conn.OpenAsync(ct);
        return conn;
    }

    public async Task<T> ExclusiveAsync<T>(Func<SqlConnection, SqlTransaction, Task<T>> work)
    {
        ArgumentNullException.ThrowIfNull(work);
        await using var conn = await OpenAsync();
        await using var tx = (SqlTransaction)await conn.BeginTransactionAsync();
        var granted = await conn.ExecuteScalarAsync<int>("""
            DECLARE @r int;
            EXEC @r = sp_getapplock @Resource = 'settlement', @LockMode = 'Exclusive', @LockOwner = 'Transaction', @LockTimeout = 30000;
            SELECT @r;
            """, transaction: tx);
        if (granted < 0) throw new SettlementException("Another settlement change is in progress; try again");
        var result = await work(conn, tx);
        await tx.CommitAsync();
        return result;
    }
}

public sealed class SettlementException(string message) : Exception(message);

public sealed class DateOnlyHandler : SqlMapper.TypeHandler<DateOnly>
{
    public override DateOnly Parse(object value) => value is DateOnly d ? d : DateOnly.FromDateTime((DateTime)value);

    public override void SetValue(System.Data.IDbDataParameter parameter, DateOnly value)
    {
        ArgumentNullException.ThrowIfNull(parameter);
        parameter.DbType = System.Data.DbType.Date;
        parameter.Value = value.ToDateTime(TimeOnly.MinValue);
    }
}
