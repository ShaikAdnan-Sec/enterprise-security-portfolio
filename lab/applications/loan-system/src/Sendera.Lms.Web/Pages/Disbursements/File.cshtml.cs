using System.Text;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages.Disbursements;

[Authorize(Roles = Roles.Finance)]
public sealed class FileModel(DisbursementStore store, AuditLog audit, Db db) : LmsPage
{
    public async Task<IActionResult> OnGetAsync(int id)
    {
        var file = await store.FileAsync(id);
        if (file is null) return NotFound();
        await using var conn = await db.OpenAsync();
        await audit.WriteAsync(conn, "disbursement.file_downloaded", "batch", id, new { file.Value.FileName });
        return File(Encoding.UTF8.GetBytes(file.Value.Content), "text/csv", file.Value.FileName);
    }
}
