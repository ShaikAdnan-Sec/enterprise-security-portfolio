using Microsoft.AspNetCore.Mvc.RazorPages;

namespace Sendera.Lms.Web.Pages;

public sealed class AccessDeniedModel : PageModel
{
    public void OnGet() => Response.StatusCode = StatusCodes.Status403Forbidden;
}
