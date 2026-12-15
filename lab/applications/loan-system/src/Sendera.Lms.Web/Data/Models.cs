using Sendera.Lms.Domain;

namespace Sendera.Lms.Web.Data;

public sealed class AppUser
{
    public int Id { get; init; }
    public string Username { get; init; } = "";
    public string DisplayName { get; init; } = "";
    public string? EmployeeId { get; init; }
    public string Title { get; init; } = "";
    public string Role { get; init; } = "";
    public string BranchCode { get; init; } = "";
    public string PasswordHash { get; init; } = "";
    public bool MustChangePassword { get; init; }
    public bool IsActive { get; init; }
    public int FailedLogins { get; init; }
    public DateTime? LockedUntil { get; init; }
    public DateTime? LastLoginAt { get; init; }
    public Guid SecurityStamp { get; init; }
}

public sealed class Branch
{
    public string Code { get; init; } = "";
    public string Name { get; init; } = "";
    public string Town { get; init; } = "";
    public string Division { get; init; } = "";
}

public sealed class BorrowerRow
{
    public int Id { get; init; }
    public string Reference { get; init; } = "";
    public string FullName { get; init; } = "";
    public string Mykad { get; init; } = "";
    public string Town { get; init; } = "";
    public string BranchCode { get; init; } = "";
    public string? BusinessName { get; init; }
    public int ActiveLoans { get; init; }
}

public sealed class Borrower
{
    public int Id { get; init; }
    public string Reference { get; init; } = "";
    public string FullName { get; init; } = "";
    public string Mykad { get; init; } = "";
    public DateOnly DateOfBirth { get; init; }
    public string Gender { get; init; } = "";
    public string Phone { get; init; } = "";
    public string? Email { get; init; }
    public string AddressLine { get; init; } = "";
    public string Town { get; init; } = "";
    public string BranchCode { get; init; } = "";
    public string BranchName { get; init; } = "";
    public string BusinessName { get; init; } = "";
    public string BusinessType { get; init; } = "";
    public string? SsmNumber { get; init; }
    public decimal MonthlyIncome { get; init; }
    public decimal MonthlyExpenses { get; init; }
    public string BankName { get; init; } = "";
    public string BankAccount { get; init; } = "";
    public string BankAccountHolder { get; init; } = "";
    public DateTime? BankChangedAt { get; init; }
    public string? BankChangedByName { get; init; }
    public int CreatedBy { get; init; }
    public string CreatedByName { get; init; } = "";
    public DateTime CreatedAt { get; init; }
}

public sealed class BureauReport
{
    public int Id { get; init; }
    public int BorrowerId { get; init; }
    public string ReportId { get; init; } = "";
    public DateTime PulledAt { get; init; }
    public int Score { get; init; }
    public string Grade { get; init; } = "";
    public int OpenFacilities { get; init; }
    public decimal MonthlyCommitments { get; init; }
    public int WorstArrearsMonths { get; init; }
    public int Enquiries12m { get; init; }
    public bool SpecialAttention { get; init; }
    public string ConsentReference { get; init; } = "";
}

public sealed class LoanRow
{
    public int Id { get; init; }
    public string Reference { get; init; } = "";
    public int BorrowerId { get; init; }
    public string BorrowerName { get; init; } = "";
    public string ProductCode { get; init; } = "";
    public string BranchCode { get; init; } = "";
    public decimal Amount { get; init; }
    public int TermMonths { get; init; }
    public string Status { get; init; } = "";
    public string Route { get; init; } = "";
    public DateTime CreatedAt { get; init; }
    public DateOnly? DisbursedOn { get; init; }
    public decimal OutstandingPrincipal { get; init; }
    public int DaysPastDue { get; init; }
}

public sealed class Loan
{
    public int Id { get; init; }
    public string Reference { get; init; } = "";
    public int BorrowerId { get; init; }
    public string BorrowerName { get; init; } = "";
    public string BorrowerReference { get; init; } = "";
    public string BorrowerMykad { get; init; } = "";
    public string BorrowerPhone { get; init; } = "";
    public decimal BorrowerIncome { get; init; }
    public decimal BorrowerExpenses { get; init; }
    public string BankName { get; init; } = "";
    public string BankAccount { get; init; } = "";
    public string ProductCode { get; init; } = "";
    public string BranchCode { get; init; } = "";
    public decimal Amount { get; init; }
    public int TermMonths { get; init; }
    public decimal AnnualFlatRate { get; init; }
    public decimal TotalInterest { get; init; }
    public decimal MonthlyInstalment { get; init; }
    public decimal EffectiveRate { get; init; }
    public string Purpose { get; init; } = "";
    public string? Collateral { get; init; }
    public string Route { get; init; } = "";
    public string Status { get; init; } = "";
    public decimal? DebtServiceRatio { get; init; }
    public int? BureauScore { get; init; }
    public string? BureauGrade { get; init; }
    public bool? BureauSpecialAttention { get; init; }
    public int CreatedBy { get; init; }
    public string CreatedByName { get; init; } = "";
    public DateTime CreatedAt { get; init; }
    public DateTime? SubmittedAt { get; init; }
    public int? AssessedBy { get; init; }
    public string? AssessedByName { get; init; }
    public DateTime? AssessedAt { get; init; }
    public string? Recommendation { get; init; }
    public string? AssessmentNote { get; init; }
    public int? ApprovedBy { get; init; }
    public string? ApprovedByName { get; init; }
    public DateTime? ApprovedAt { get; init; }
    public string? DecisionNote { get; init; }
    public string? BatchReference { get; init; }
    public DateOnly? DisbursedOn { get; init; }
    public string? PaidToBank { get; init; }
    public string? PaidToAccount { get; init; }
    public DateOnly? SettledOn { get; init; }
    public DateOnly? WrittenOffOn { get; init; }

    public Product Product => Catalogue.Find(ProductCode);
    public ApprovalRoute RouteValue => Enum.Parse<ApprovalRoute>(Route);
    public ApprovalCase AsCase() => new(Status, RouteValue, CreatedBy, AssessedBy, Recommendation, BureauScore, DebtServiceRatio);
}

public sealed class InstalmentRow
{
    public int Number { get; init; }
    public DateOnly DueDate { get; init; }
    public decimal PrincipalDue { get; init; }
    public decimal InterestDue { get; init; }
    public decimal PrincipalPaid { get; init; }
    public decimal InterestPaid { get; init; }
    public decimal LateChargePaid { get; init; }
    public decimal LateChargeAccrued { get; init; }
    public DateOnly? LateAccruedTo { get; init; }
    public DateOnly? PaidOn { get; init; }

    public Instalment ToDomain(DateOnly? periodStart) => new()
    {
        Number = Number, DueDate = DueDate, PrincipalDue = PrincipalDue, InterestDue = InterestDue,
        PrincipalPaid = PrincipalPaid, InterestPaid = InterestPaid, LateChargePaid = LateChargePaid,
        LateChargeAccrued = LateChargeAccrued, LateAccruedTo = LateAccruedTo, PaidOn = PaidOn, PeriodStart = periodStart,
    };

    public static List<Instalment> ToDomain(IEnumerable<InstalmentRow> rows, DateOnly? disbursedOn)
    {
        ArgumentNullException.ThrowIfNull(rows);
        var ordered = rows.OrderBy(r => r.Number).ToList();
        return ordered.Select((r, i) => r.ToDomain(i == 0 ? disbursedOn : ordered[i - 1].DueDate.AddDays(1))).ToList();
    }
}

public sealed class RepaymentRow
{
    public int Id { get; init; }
    public DateOnly ReceivedOn { get; init; }
    public decimal Amount { get; init; }
    public string Channel { get; init; } = "";
    public string? Reference { get; init; }
    public decimal LateCharge { get; init; }
    public decimal Interest { get; init; }
    public decimal Principal { get; init; }
    public decimal Rebate { get; init; }
    public decimal Unapplied { get; init; }
    public string PostedByName { get; init; } = "";
}

public sealed class CollectionAction
{
    public int Id { get; init; }
    public string ActionType { get; init; } = "";
    public string Outcome { get; init; } = "";
    public DateOnly? PromiseDate { get; init; }
    public decimal? PromiseAmount { get; init; }
    public string CreatedByName { get; init; } = "";
    public DateTime CreatedAt { get; init; }
}

public sealed class ArrearsRow
{
    public int LoanId { get; init; }
    public string Reference { get; init; } = "";
    public string BorrowerName { get; init; } = "";
    public string BorrowerPhone { get; init; } = "";
    public string BranchCode { get; init; } = "";
    public string Town { get; init; } = "";
    public int DaysPastDue { get; init; }
    public decimal OverdueAmount { get; init; }
    public decimal OutstandingPrincipal { get; init; }
    public DateTime? LastActionAt { get; init; }
    public string? LastActionType { get; init; }
    public DateOnly? PromiseDate { get; init; }

    public ArrearsBucket Bucket => Arrears.BucketFor(DaysPastDue);
}

public sealed class DisbursementBatch
{
    public int Id { get; init; }
    public string Reference { get; init; } = "";
    public DateOnly ValueDate { get; init; }
    public int LoanCount { get; init; }
    public decimal TotalAmount { get; init; }
    public string FileName { get; init; } = "";
    public string CreatedByName { get; init; } = "";
    public DateTime CreatedAt { get; init; }
}

public sealed class PortfolioCell
{
    public string BranchCode { get; init; } = "";
    public string Bucket { get; init; } = "";
    public int Loans { get; init; }
    public decimal OutstandingPrincipal { get; init; }
}

public sealed class DashboardFigures
{
    public int Pipeline { get; init; }
    public int AwaitingDecision { get; init; }
    public int AwaitingDisbursement { get; init; }
    public int ActiveLoans { get; init; }
    public decimal OutstandingPrincipal { get; init; }
    public decimal AtRisk30 { get; init; }
    public decimal DisbursedThisMonth { get; init; }
    public int DueThisWeek { get; init; }
    public int Borrowers { get; init; }

    public decimal Par30 => OutstandingPrincipal == 0 ? 0 : Math.Round(AtRisk30 * 100m / OutstandingPrincipal, 2);
}

public sealed class AuditEntry
{
    public long Id { get; init; }
    public DateTime At { get; init; }
    public string? Username { get; init; }
    public string Action { get; init; } = "";
    public string? Entity { get; init; }
    public string? EntityId { get; init; }
    public string? Details { get; init; }
    public string? ClientIp { get; init; }
}

public sealed class ExportRow
{
    public string LoanReference { get; init; } = "";
    public string Status { get; init; } = "";
    public string BranchCode { get; init; } = "";
    public string BorrowerReference { get; init; } = "";
    public string FullName { get; init; } = "";
    public string Mykad { get; init; } = "";
    public string Phone { get; init; } = "";
    public string BankName { get; init; } = "";
    public string BankAccount { get; init; } = "";
    public string ProductCode { get; init; } = "";
    public decimal Amount { get; init; }
    public DateOnly? DisbursedOn { get; init; }
    public decimal OutstandingPrincipal { get; init; }
    public int DaysPastDue { get; init; }
}
