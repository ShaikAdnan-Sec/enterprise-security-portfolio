using System.Collections;
using System.Reflection;
using System.Text.RegularExpressions;
using Dapper;
using Microsoft.Data.SqlClient;

namespace Sendera.Lms.Web.Infrastructure;

public static partial class Migrator
{
    [GeneratedRegex(@"^\s*GO\s*$", RegexOptions.Multiline | RegexOptions.IgnoreCase)]
    private static partial Regex BatchSeparator();

    public static async Task<int> RunAsync(IDictionary env)
    {
        ArgumentNullException.ThrowIfNull(env);
        string Get(string key) => env[key] as string is { Length: > 0 } v ? v : throw new InvalidOperationException($"{key} is not set");
        var database = env["LMS_DB_NAME"] as string ?? "lms";
        var admin = new SqlConnectionStringBuilder
        {
            DataSource = env["LMS_DB_HOST"] as string ?? "sqlserver",
            InitialCatalog = "master",
            UserID = "sa",
            Password = Get("MSSQL_SA_PASSWORD"),
            Encrypt = SqlConnectionEncryptOption.Mandatory,
            ServerCertificate = Get("LMS_DB_SERVER_CERTIFICATE"),
            ConnectTimeout = 10,
            ApplicationName = "Sendera LMS migrator",
        };

        await using var conn = await ConnectWithRetryAsync(admin.ConnectionString);
        await conn.ExecuteAsync($"""
            IF DB_ID(N'{database}') IS NULL CREATE DATABASE [{database}];
            """);
        await conn.ExecuteAsync($"ALTER DATABASE [{database}] SET READ_COMMITTED_SNAPSHOT ON WITH ROLLBACK IMMEDIATE;");
        await EnsureLoginAsync(conn, "lms_owner", Get("LMS_OWNER_PASSWORD"));
        await EnsureLoginAsync(conn, "lms_app", Get("LMS_DB_PASSWORD"));
        await conn.ChangeDatabaseAsync(database);
        await conn.ExecuteAsync("""
            IF USER_ID('lms_owner') IS NULL CREATE USER lms_owner FOR LOGIN lms_owner;
            IF USER_ID('lms_app') IS NULL CREATE USER lms_app FOR LOGIN lms_app;
            ALTER ROLE db_owner ADD MEMBER lms_owner;
            IF OBJECT_ID('dbo.schema_migrations') IS NULL
                CREATE TABLE dbo.schema_migrations (version varchar(64) NOT NULL PRIMARY KEY, applied_at datetime2(0) NOT NULL DEFAULT sysutcdatetime());
            """);

        var applied = (await conn.QueryAsync<string>("SELECT version FROM dbo.schema_migrations")).ToHashSet();
        var assembly = Assembly.GetExecutingAssembly();
        foreach (var name in assembly.GetManifestResourceNames().Where(n => n.EndsWith(".sql", StringComparison.Ordinal)).Order(StringComparer.Ordinal))
        {
            var version = name.Split('.')[^2];
            if (applied.Contains(version)) continue;
            await using var stream = assembly.GetManifestResourceStream(name)!;
            using var reader = new StreamReader(stream);
            var script = await reader.ReadToEndAsync();
            await using var tx = await conn.BeginTransactionAsync();
            foreach (var batch in BatchSeparator().Split(script).Where(b => !string.IsNullOrWhiteSpace(b)))
                await conn.ExecuteAsync(batch, transaction: tx, commandTimeout: 120);
            await conn.ExecuteAsync("INSERT INTO dbo.schema_migrations (version) VALUES (@version)", new { version }, tx);
            await tx.CommitAsync();
            Console.WriteLine($"applied migration {version}");
        }

        await conn.ExecuteAsync("""
            GRANT SELECT, INSERT, UPDATE ON SCHEMA::lms TO lms_app;
            DENY UPDATE, DELETE ON lms.audit_log TO lms_app;
            DENY DELETE ON SCHEMA::lms TO lms_app;
            DENY ALTER ON SCHEMA::lms TO lms_app;
            """);
        Console.WriteLine("database ready");
        return 0;
    }

    private static async Task EnsureLoginAsync(SqlConnection conn, string login, string password)
    {
        var quoted = password.Replace("'", "''", StringComparison.Ordinal);
        await conn.ExecuteAsync($"""
            IF SUSER_ID(N'{login}') IS NULL
                CREATE LOGIN [{login}] WITH PASSWORD = N'{quoted}', CHECK_POLICY = ON, CHECK_EXPIRATION = OFF;
            ELSE
                ALTER LOGIN [{login}] WITH PASSWORD = N'{quoted}';
            """);
    }

    private static async Task<SqlConnection> ConnectWithRetryAsync(string connectionString)
    {
        for (var attempt = 1; ; attempt++)
        {
            var conn = new SqlConnection(connectionString);
            try
            {
                await conn.OpenAsync();
                return conn;
            }
            catch (SqlException) when (attempt < 60)
            {
                await conn.DisposeAsync();
                await Task.Delay(TimeSpan.FromSeconds(2));
            }
        }
    }
}
