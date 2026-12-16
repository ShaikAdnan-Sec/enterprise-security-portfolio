using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;

namespace Orvessa.Settlement.Web.Pages;

[IgnoreAntiforgeryToken]
public sealed class ErrorModel : PageModel
{
    public string Heading { get; private set; } = "";

    public void OnGet(int? code) => Heading = Describe(code);

    public void OnPost(int? code) => Heading = Describe(code);

    private static string Describe(int? code) => code switch
    {
        400 => "That request was not valid",
        401 => "Sign-in did not complete",
        404 => "There is nothing at that address",
        _ => "Something went wrong",
    };
}
