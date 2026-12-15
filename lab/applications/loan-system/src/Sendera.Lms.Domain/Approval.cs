namespace Sendera.Lms.Domain;

public static class Roles
{
    public const string LoanOfficer = "LoanOfficer";
    public const string CreditAssessor = "CreditAssessor";
    public const string CreditManager = "CreditManager";
    public const string Collections = "Collections";
    public const string Finance = "Finance";
    public const string CustomerService = "CustomerService";
    public const string Administrator = "Administrator";

    public static IReadOnlyList<string> All { get; } =
        [LoanOfficer, CreditAssessor, CreditManager, Collections, Finance, CustomerService, Administrator];

    public static string Display(string role) => role switch
    {
        LoanOfficer => "Loan officer",
        CreditAssessor => "Credit assessor",
        CreditManager => "Head of credit",
        Collections => "Collections officer",
        Finance => "Finance",
        CustomerService => "Customer service",
        Administrator => "System administrator",
        _ => role,
    };

    public static bool SeesAllBranches(string role) =>
        role is CreditAssessor or CreditManager or Finance or Administrator;
}

public static class LoanStatus
{
    public const string Draft = "Draft";
    public const string Submitted = "Submitted";
    public const string Assessed = "Assessed";
    public const string Approved = "Approved";
    public const string Rejected = "Rejected";
    public const string Active = "Active";
    public const string Settled = "Settled";
    public const string WrittenOff = "WrittenOff";
    public const string Cancelled = "Cancelled";
}

public enum ApprovalRoute { FastTrack, Standard, CreditManager }

public sealed record ApprovalCase(
    string Status,
    ApprovalRoute Route,
    int CreatedBy,
    int? AssessedBy,
    string? Recommendation,
    int? BureauScore,
    decimal? DebtServiceRatio);

public sealed record Approver(int UserId, string Role);

public sealed record Decision(bool Allowed, string Reason)
{
    public static Decision Allow() => new(true, "");
    public static Decision Deny(string reason) => new(false, reason);
}

public static class ApprovalPolicy
{
    public const decimal StandardLimit = 20_000m;
    public const int FastTrackMinimumScore = 600;
    public const decimal MaximumDebtServiceRatio = 60m;
    public const int WriteOffDaysPastDue = 180;

    public static ApprovalRoute RouteFor(Product product, decimal amount)
    {
        ArgumentNullException.ThrowIfNull(product);
        if (product.FastTrackLimit is { } limit && amount <= limit) return ApprovalRoute.FastTrack;
        return amount <= StandardLimit ? ApprovalRoute.Standard : ApprovalRoute.CreditManager;
    }

    public static decimal DebtServiceRatio(decimal monthlyInstalment, decimal monthlyIncome, decimal monthlyExpenses)
    {
        var disposable = monthlyIncome - monthlyExpenses;
        if (disposable <= 0) return 999.99m;
        return Math.Min(999.99m, Math.Round(monthlyInstalment * 100m / disposable, 2, MidpointRounding.AwayFromZero));
    }

    public static Decision CanAssess(ApprovalCase loan, Approver user)
    {
        ArgumentNullException.ThrowIfNull(loan);
        ArgumentNullException.ThrowIfNull(user);
        if (loan.Route == ApprovalRoute.FastTrack) return Decision.Deny("Fast-track loans are decided at the branch without assessment");
        if (loan.Status != LoanStatus.Submitted) return Decision.Deny("Only submitted applications can be assessed");
        if (user.Role is not (Roles.CreditAssessor or Roles.CreditManager)) return Decision.Deny("Only credit assessment can assess applications");
        if (user.UserId == loan.CreatedBy) return Decision.Deny("You captured this application and cannot assess it");
        if (loan.Route == ApprovalRoute.CreditManager && user.Role == Roles.CreditManager)
            return Decision.Deny("The head of credit approves this loan, so a credit assessor must assess it");
        return Decision.Allow();
    }

    public static Decision CanApprove(ApprovalCase loan, Approver user)
    {
        ArgumentNullException.ThrowIfNull(loan);
        ArgumentNullException.ThrowIfNull(user);
        return loan.Route switch
        {
            ApprovalRoute.FastTrack => CanApproveFastTrack(loan, user),
            ApprovalRoute.Standard => CanApproveAssessed(loan, user, Roles.CreditAssessor, Roles.CreditManager),
            _ => CanApproveAssessed(loan, user, Roles.CreditManager),
        };
    }

    private static Decision CanApproveFastTrack(ApprovalCase loan, Approver user)
    {
        if (loan.Status != LoanStatus.Submitted) return Decision.Deny("Only submitted applications can be approved");
        if (user.Role is not (Roles.LoanOfficer or Roles.CreditAssessor or Roles.CreditManager))
            return Decision.Deny("Your role cannot approve loans");
        if (loan.BureauScore is not { } score || score < FastTrackMinimumScore)
            return Decision.Deny($"Fast-track needs a bureau score of at least {FastTrackMinimumScore}; refer the application for assessment");
        if (loan.DebtServiceRatio is not { } dsr || dsr > MaximumDebtServiceRatio)
            return Decision.Deny($"Debt service ratio is above {MaximumDebtServiceRatio}%");
        return Decision.Allow();
    }

    private static Decision CanApproveAssessed(ApprovalCase loan, Approver user, params string[] roles)
    {
        if (loan.Status != LoanStatus.Assessed) return Decision.Deny("The application must be assessed before approval");
        if (loan.Recommendation != "Approve") return Decision.Deny("Credit assessment did not recommend approval");
        if (!roles.Contains(user.Role)) return Decision.Deny($"This amount needs approval by {string.Join(" or ", roles.Select(Roles.Display))}");
        if (user.UserId == loan.CreatedBy) return Decision.Deny("You captured this application and cannot approve it");
        if (user.UserId == loan.AssessedBy) return Decision.Deny("You assessed this application and cannot also approve it");
        if (loan.DebtServiceRatio is not { } dsr || dsr > MaximumDebtServiceRatio)
            return Decision.Deny($"Debt service ratio is above {MaximumDebtServiceRatio}%");
        return Decision.Allow();
    }

    public static Decision CanWriteOff(string status, int daysPastDue, Approver user)
    {
        ArgumentNullException.ThrowIfNull(user);
        if (status != LoanStatus.Active) return Decision.Deny("Only active loans can be written off");
        if (user.Role != Roles.CreditManager) return Decision.Deny("Only the head of credit can write off a loan");
        if (daysPastDue < WriteOffDaysPastDue) return Decision.Deny($"A loan must be at least {WriteOffDaysPastDue} days past due to be written off");
        return Decision.Allow();
    }
}
