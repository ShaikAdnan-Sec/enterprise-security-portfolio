using System.Reflection;
using System.Text.RegularExpressions;
using Dapper;
using Microsoft.Data.SqlClient;

namespace Orvessa.Settlement.Data;

public static partial class Migrator
{
    [GeneratedRegex(@"^\s*GO\s*$", RegexOptions.Multiline)]
    private static partial Regex BatchSeparator();

    public static async Task<IReadOnlyList<string>> ApplyAsync(Db db)
    {
        ArgumentNullException.ThrowIfNull(db);
        await using var conn = await db.OpenAsync();
        await conn.ExecuteAsync("""
            IF OBJECT_ID('dbo.schema_migrations') IS NULL
                CREATE TABLE dbo.schema_migrations (version varchar(64) NOT NULL PRIMARY KEY, applied_at datetime2(0) NOT NULL DEFAULT sysutcdatetime());
            """);
        var applied = (await conn.QueryAsync<string>("SELECT version FROM dbo.schema_migrations")).ToHashSet(StringComparer.Ordinal);
        var assembly = Assembly.GetExecutingAssembly();
        var done = new List<string>();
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
            done.Add(version);
        }

        return done;
    }

    public static async Task AddApplicationUserAsync(Db db, string user, string createUser)
    {
        ArgumentNullException.ThrowIfNull(db);
        await using var conn = await db.OpenAsync();
        await conn.ExecuteAsync($"""
            IF USER_ID(N'{Quote(user)}') IS NULL EXEC(N'{Quote(createUser)}');
            ALTER ROLE settlement_service_role ADD MEMBER {Bracket(user)};
            """);
    }

    public static string LoginUser(string name) => $"CREATE USER {Bracket(name)} FOR LOGIN {Bracket(name)}";

    public static string EntraUser(string name, Guid clientId) =>
        $"CREATE USER {Bracket(name)} WITH SID = 0x{Convert.ToHexString(clientId.ToByteArray())}, TYPE = E";

    public static async Task CreateDatabaseAsync(string adminConnection, string database, string owner, string ownerPassword, string app, string appPassword)
    {
        await using var conn = await ConnectWithRetryAsync(adminConnection);
        await conn.ExecuteAsync($"IF DB_ID(N'{Quote(database)}') IS NULL CREATE DATABASE {Bracket(database)};");
        await conn.ExecuteAsync($"ALTER DATABASE {Bracket(database)} SET READ_COMMITTED_SNAPSHOT ON WITH ROLLBACK IMMEDIATE;");
        foreach (var (login, password) in new[] { (owner, ownerPassword), (app, appPassword) })
        {
            await conn.ExecuteAsync($"""
                IF SUSER_ID(N'{Quote(login)}') IS NULL CREATE LOGIN {Bracket(login)} WITH PASSWORD = N'{Quote(password)}', CHECK_POLICY = ON;
                ELSE ALTER LOGIN {Bracket(login)} WITH PASSWORD = N'{Quote(password)}';
                """);
        }

        await conn.ChangeDatabaseAsync(database);
        await conn.ExecuteAsync($"""
            IF USER_ID(N'{Quote(owner)}') IS NULL CREATE USER {Bracket(owner)} FOR LOGIN {Bracket(owner)};
            ALTER ROLE db_owner ADD MEMBER {Bracket(owner)};
            """);
    }

    private static string Quote(string value) => value.Replace("'", "''", StringComparison.Ordinal);

    private static string Bracket(string value) => $"[{value.Replace("]", "]]", StringComparison.Ordinal)}]";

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
            catch (SqlException) when (attempt < 30)
            {
                await conn.DisposeAsync();
                await Task.Delay(TimeSpan.FromSeconds(2));
            }
        }
    }
}
