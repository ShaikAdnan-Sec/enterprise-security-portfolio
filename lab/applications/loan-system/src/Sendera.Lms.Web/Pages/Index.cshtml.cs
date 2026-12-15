using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages;

public sealed class IndexModel(LoanStore loans, Clock clock) : LmsPage
{
    public DashboardFigures? Figures { get; private set; }
    public string? Scope { get; private set; }
    public DateOnly Today => clock.Today;
    public string FirstName => Me.DisplayName.Split(' ')[0];
    public bool Is(params string[] roles) => Me.Is(roles);

    public async Task OnGetAsync()
    {
        Scope = Me.BranchScope;
        if (Me.Role != Roles.Administrator)
            Figures = await loans.DashboardAsync(Scope);
    }
}
