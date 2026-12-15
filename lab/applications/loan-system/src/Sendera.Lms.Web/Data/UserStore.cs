using Dapper;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Data;

public sealed class UserStore(Db db)
{
    public const int LockoutThreshold = 5;
    public static readonly TimeSpan LockoutDuration = TimeSpan.FromMinutes(15);
    private const string Columns = "id, username, display_name, employee_id, title, role, branch_code, password_hash, must_change_password, is_active, failed_logins, locked_until, last_login_at, security_stamp";

    public async Task<AppUser?> FindAsync(string username)
    {
        await using var conn = await db.OpenAsync();
        return await conn.QuerySingleOrDefaultAsync<AppUser>($"SELECT {Columns} FROM lms.app_users WHERE username = @username", new { username });
    }

    public async Task<AppUser?> GetAsync(int id)
    {
        await using var conn = await db.OpenAsync();
        return await conn.QuerySingleOrDefaultAsync<AppUser>($"SELECT {Columns} FROM lms.app_users WHERE id = @id", new { id });
    }

    public async Task<IReadOnlyList<Branch>> BranchesAsync()
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<Branch>("SELECT code, name, town, division FROM lms.branches ORDER BY code")).ToList();
    }

    public async Task RecordSuccessAsync(int id, string? newHash)
    {
        await using var conn = await db.OpenAsync();
        await conn.ExecuteAsync("""
            UPDATE lms.app_users SET failed_logins = 0, locked_until = NULL, last_login_at = sysutcdatetime(),
                password_hash = COALESCE(@newHash, password_hash)
            WHERE id = @id
            """, new { id, newHash });
    }

    public async Task<bool> RecordFailureAsync(int id)
    {
        await using var conn = await db.OpenAsync();
        var failures = await conn.ExecuteScalarAsync<int>("""
            UPDATE lms.app_users SET
                failed_logins = CASE WHEN locked_until IS NOT NULL AND locked_until <= sysutcdatetime() THEN 1 ELSE failed_logins + 1 END,
                locked_until = CASE
                    WHEN locked_until IS NOT NULL AND locked_until <= sysutcdatetime() THEN NULL
                    WHEN failed_logins + 1 >= @threshold THEN DATEADD(minute, @minutes, sysutcdatetime())
                    ELSE locked_until END
            OUTPUT inserted.failed_logins
            WHERE id = @id
            """, new { id, threshold = LockoutThreshold, minutes = (int)LockoutDuration.TotalMinutes });
        return failures >= LockoutThreshold;
    }

    public async Task<IReadOnlyList<AppUser>> ListAsync(string? search, string? role, bool includeInactive)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<AppUser>($"""
            SELECT {Columns} FROM lms.app_users
            WHERE (@search IS NULL OR username LIKE '%' + @search + '%' OR display_name LIKE '%' + @search + '%')
              AND (@role IS NULL OR role = @role)
              AND (@includeInactive = 1 OR is_active = 1)
            ORDER BY branch_code, role, display_name
            """, new { search = string.IsNullOrWhiteSpace(search) ? null : search.Trim(), role = string.IsNullOrWhiteSpace(role) ? null : role, includeInactive })).ToList();
    }

    public async Task UnlockAsync(int id)
    {
        await using var conn = await db.OpenAsync();
        await conn.ExecuteAsync("UPDATE lms.app_users SET failed_logins = 0, locked_until = NULL WHERE id = @id", new { id });
    }

    public async Task SetActiveAsync(int id, bool active)
    {
        await using var conn = await db.OpenAsync();
        await conn.ExecuteAsync("UPDATE lms.app_users SET is_active = @active, security_stamp = newid() WHERE id = @id", new { id, active });
    }

    public async Task SetPasswordAsync(int id, string hash, bool mustChange)
    {
        await using var conn = await db.OpenAsync();
        await conn.ExecuteAsync("""
            UPDATE lms.app_users SET password_hash = @hash, must_change_password = @mustChange, password_changed_at = sysutcdatetime(),
                security_stamp = newid(), failed_logins = 0, locked_until = NULL
            WHERE id = @id
            """, new { id, hash, mustChange });
    }

    public async Task<int> CreateAsync(string username, string displayName, string title, string role, string branch, string hash)
    {
        await using var conn = await db.OpenAsync();
        return await conn.ExecuteScalarAsync<int>("""
            INSERT INTO lms.app_users (username, display_name, title, role, branch_code, password_hash, must_change_password)
            OUTPUT inserted.id
            VALUES (@username, @displayName, @title, @role, @branch, @hash, 1)
            """, new { username, displayName, title, role, branch, hash });
    }

    public async Task<IReadOnlyList<AuditEntry>> AuditAsync(string? username, string? action, string? entity, string? entityId, int limit = 300)
    {
        await using var conn = await db.OpenAsync();
        return (await conn.QueryAsync<AuditEntry>("""
            SELECT TOP (@limit) id, at, username, action, entity, entity_id, details, client_ip FROM lms.audit_log
            WHERE (@username IS NULL OR username = @username) AND (@action IS NULL OR action = @action)
              AND (@entity IS NULL OR entity = @entity) AND (@entityId IS NULL OR entity_id = @entityId)
            ORDER BY id DESC
            """, new { limit, username = Blank(username), action = Blank(action), entity = Blank(entity), entityId = Blank(entityId) })).ToList();
    }

    private static string? Blank(string? s) => string.IsNullOrWhiteSpace(s) ? null : s.Trim();
}
