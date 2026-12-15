using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;

namespace Sendera.Lms.Web.Pages;

[IgnoreAntiforgeryToken]
public sealed class ErrorModel : PageModel
{
    public string Title { get; private set; } = "Something went wrong";
    public string Message { get; private set; } = "The request could not be completed. The error has been logged.";

    public void OnGet(int? code) => Describe(code);

    public void OnPost(int? code) => Describe(code);

    private void Describe(int? code)
    {
        switch (code)
        {
            case 400:
                Title = "Request rejected";
                Message = "The form could not be accepted. Reload the page and try again.";
                break;
            case 403:
                Title = "Not permitted";
                Message = "Your role does not allow this action.";
                break;
            case 404:
                Title = "Not found";
                Message = "That record does not exist.";
                break;
            case 429:
                Title = "Too many attempts";
                Message = "Wait a minute before trying again.";
                break;
        }

        if (code is { } c) Response.StatusCode = c;
    }
}
