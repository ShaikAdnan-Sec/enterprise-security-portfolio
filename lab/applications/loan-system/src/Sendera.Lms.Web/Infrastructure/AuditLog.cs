using System.Data.Common;
using System.Text.Json;
using Dapper;

namespace Sendera.Lms.Web.Infrastructure;

public sealed class AuditLog(CurrentUser user, IHttpContextAccessor accessor)
{
    public string? ClientIp => accessor.HttpContext?.Connection.RemoteIpAddress?.ToString();

    public Task WriteAsync(DbConnection conn, string action, string entity, object entityId, object? details = null, DbTransaction? tx = null) =>
        WriteAsAsync(conn, user.Id == 0 ? null : user.Id, user.Username, action, entity, entityId, details, tx);

    public Task WriteAsAsync(DbConnection conn, int? userId, string? username, string action, string? entity, object? entityId, object? details = null, DbTransaction? tx = null)
    {
        var json = details is null ? null : JsonSerializer.Serialize(details);
        if (json is { Length: > 2000 }) json = json[..2000];
        return conn.ExecuteAsync("""
            INSERT INTO lms.audit_log (user_id, username, action, entity, entity_id, details, client_ip)
            VALUES (@userId, @username, @action, @entity, @entityId, @json, @ip)
            """, new { userId, username, action, entity, entityId = entityId?.ToString(), json, ip = ClientIp }, tx);
    }
}
