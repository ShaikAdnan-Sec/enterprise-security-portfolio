using Sendera.Lms.Domain;

namespace Sendera.Lms.Tests;

public class ApprovalTests
{
    private const int Officer = 11;
    private const int OtherOfficer = 12;
    private const int Assessor = 21;
    private const int OtherAssessor = 22;
    private const int Head = 31;

    private static ApprovalCase FastTrack(string status = LoanStatus.Submitted, int score = 680, decimal dsr = 30m) =>
        new(status, ApprovalRoute.FastTrack, Officer, null, null, score, dsr);

    private static ApprovalCase Standard(ApprovalRoute route = ApprovalRoute.Standard, string recommendation = "Approve") =>
        new(LoanStatus.Assessed, route, Officer, Assessor, recommendation, 640, 40m);

    [Theory]
    [InlineData("MBU", 5_000, ApprovalRoute.FastTrack)]
    [InlineData("MBU", 5_100, ApprovalRoute.Standard)]
    [InlineData("MAG", 15_000, ApprovalRoute.Standard)]
    [InlineData("MBS", 5_000, ApprovalRoute.Standard)]
    [InlineData("MBS", 20_100, ApprovalRoute.CreditManager)]
    public void Route_depends_on_product_and_amount(string product, int amount, ApprovalRoute route) =>
        Assert.Equal(route, ApprovalPolicy.RouteFor(Catalogue.Find(product), amount));

    [Fact]
    public void Seeded_SC94_fast_track_lets_the_officer_who_captured_the_loan_approve_it()
    {
        Assert.True(ApprovalPolicy.CanApprove(FastTrack(), new Approver(Officer, Roles.LoanOfficer)).Allowed);
    }

    [Fact]
    public void Fast_track_still_requires_a_bureau_score_and_affordability()
    {
        Assert.False(ApprovalPolicy.CanApprove(FastTrack(score: 590), new Approver(OtherOfficer, Roles.LoanOfficer)).Allowed);
        Assert.False(ApprovalPolicy.CanApprove(FastTrack(dsr: 61m), new Approver(OtherOfficer, Roles.LoanOfficer)).Allowed);
        Assert.False(ApprovalPolicy.CanApprove(FastTrack(status: LoanStatus.Draft), new Approver(OtherOfficer, Roles.LoanOfficer)).Allowed);
        Assert.False(ApprovalPolicy.CanApprove(FastTrack(), new Approver(OtherOfficer, Roles.Finance)).Allowed);
    }

    [Fact]
    public void Standard_loans_need_an_assessor_other_than_the_one_who_assessed_or_captured_them()
    {
        Assert.True(ApprovalPolicy.CanApprove(Standard(), new Approver(OtherAssessor, Roles.CreditAssessor)).Allowed);
        Assert.False(ApprovalPolicy.CanApprove(Standard(), new Approver(Assessor, Roles.CreditAssessor)).Allowed);
        Assert.False(ApprovalPolicy.CanApprove(Standard(), new Approver(Officer, Roles.LoanOfficer)).Allowed);
        Assert.False(ApprovalPolicy.CanApprove(Standard() with { CreatedBy = OtherAssessor }, new Approver(OtherAssessor, Roles.CreditAssessor)).Allowed);
    }

    [Fact]
    public void Large_loans_need_the_head_of_credit()
    {
        var big = Standard(ApprovalRoute.CreditManager);
        Assert.False(ApprovalPolicy.CanApprove(big, new Approver(OtherAssessor, Roles.CreditAssessor)).Allowed);
        Assert.True(ApprovalPolicy.CanApprove(big, new Approver(Head, Roles.CreditManager)).Allowed);
    }

    [Fact]
    public void A_declined_recommendation_cannot_be_approved()
    {
        Assert.False(ApprovalPolicy.CanApprove(Standard(recommendation: "Decline"), new Approver(Head, Roles.CreditManager)).Allowed);
    }

    [Fact]
    public void An_officer_cannot_assess_their_own_application_and_fast_track_skips_assessment()
    {
        var submitted = new ApprovalCase(LoanStatus.Submitted, ApprovalRoute.Standard, Assessor, null, null, 650, 30m);
        Assert.False(ApprovalPolicy.CanAssess(submitted, new Approver(Assessor, Roles.CreditAssessor)).Allowed);
        Assert.True(ApprovalPolicy.CanAssess(submitted, new Approver(OtherAssessor, Roles.CreditAssessor)).Allowed);
        Assert.False(ApprovalPolicy.CanAssess(FastTrack(), new Approver(Assessor, Roles.CreditAssessor)).Allowed);
    }

    [Fact]
    public void The_head_of_credit_does_not_assess_a_loan_they_must_approve()
    {
        var big = new ApprovalCase(LoanStatus.Submitted, ApprovalRoute.CreditManager, Officer, null, null, 700, 30m);
        Assert.False(ApprovalPolicy.CanAssess(big, new Approver(Head, Roles.CreditManager)).Allowed);
        Assert.True(ApprovalPolicy.CanAssess(big, new Approver(Assessor, Roles.CreditAssessor)).Allowed);
        var standard = big with { Route = ApprovalRoute.Standard };
        Assert.True(ApprovalPolicy.CanAssess(standard, new Approver(Head, Roles.CreditManager)).Allowed);
    }

    [Fact]
    public void Write_off_needs_the_head_of_credit_and_180_days_past_due()
    {
        Assert.True(ApprovalPolicy.CanWriteOff(LoanStatus.Active, 181, new Approver(Head, Roles.CreditManager)).Allowed);
        Assert.False(ApprovalPolicy.CanWriteOff(LoanStatus.Active, 179, new Approver(Head, Roles.CreditManager)).Allowed);
        Assert.False(ApprovalPolicy.CanWriteOff(LoanStatus.Active, 400, new Approver(Assessor, Roles.CreditAssessor)).Allowed);
    }

    [Theory]
    [InlineData(500, 3_000, 1_000, 25)]
    [InlineData(1_300, 3_000, 1_000, 65)]
    [InlineData(100, 1_000, 1_000, 999.99)]
    public void Debt_service_ratio_is_the_instalment_over_disposable_income(int instalment, int income, int expenses, double expected) =>
        Assert.Equal((decimal)expected, ApprovalPolicy.DebtServiceRatio(instalment, income, expenses));
}
