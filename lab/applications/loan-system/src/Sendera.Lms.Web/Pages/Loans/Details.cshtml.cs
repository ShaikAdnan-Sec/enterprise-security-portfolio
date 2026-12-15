using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages.Loans;

[Authorize(Roles = Access.Lending)]
public sealed class DetailsModel(LoanStore loans, BorrowerStore borrowers, UserStore users, BureauClient bureau, Clock clock) : LmsPage
{
    [BindProperty(SupportsGet = true)] public int Id { get; set; }
    public Loan? Loan { get; private set; }
    public IReadOnlyList<InstalmentRow> Instalments { get; private set; } = [];
    public IReadOnlyList<RepaymentRow> Repayments { get; private set; } = [];
    public IReadOnlyList<CollectionAction> Actions { get; private set; } = [];
    public IReadOnlyList<AuditEntry> Trail { get; private set; } = [];
    public LoanQuote? Quote { get; private set; }
    public ArrearsPosition? Position { get; private set; }
    public decimal? SettlementQuote { get; private set; }
    public DateOnly Today => clock.Today;

    public bool InScope => Loan is not null && Me.CanActOn(Loan.BranchCode);
    public bool CanSubmit => InScope && Me.Is(Roles.LoanOfficer) && Loan!.Status == LoanStatus.Draft;
    public bool CanAssess => InScope && ApprovalPolicy.CanAssess(Loan!.AsCase(), Me.AsApprover()).Allowed;
    public Decision? ApprovalDecision => InScope && Loan!.Status is LoanStatus.Submitted or LoanStatus.Assessed
        && Me.Is(Roles.LoanOfficer, Roles.CreditAssessor, Roles.CreditManager)
        && !(Loan.RouteValue != ApprovalRoute.FastTrack && Loan.Status == LoanStatus.Submitted)
        && !(Loan.RouteValue == ApprovalRoute.FastTrack && Loan.Status != LoanStatus.Submitted)
            ? ApprovalPolicy.CanApprove(Loan.AsCase(), Me.AsApprover())
            : null;
    public bool CanReject => InScope && Loan!.Status is LoanStatus.Submitted or LoanStatus.Assessed && RejectAllowed(Loan);
    public bool CanCancel => InScope && Me.Is(Roles.LoanOfficer) && Loan!.Status is LoanStatus.Draft or LoanStatus.Submitted;
    public bool CanRepay => Me.Is(Roles.Finance) && Loan?.Status == LoanStatus.Active;
    public bool CanAct => InScope && Me.Is(Roles.LoanOfficer, Roles.Collections, Roles.CustomerService, Roles.CreditAssessor, Roles.CreditManager)
        && Loan!.Status == LoanStatus.Active;
    public Decision? WriteOffDecision => Loan?.Status == LoanStatus.Active && Me.Is(Roles.CreditManager)
        ? ApprovalPolicy.CanWriteOff(Loan.Status, Position?.DaysPastDue ?? 0, Me.AsApprover())
        : null;

    [BindProperty] public bool Consent { get; set; }
    [BindProperty] public string? Recommendation { get; set; }
    [BindProperty] public string? Note { get; set; }
    [BindProperty] public decimal PaymentAmount { get; set; }
    [BindProperty] public DateOnly? ReceivedOn { get; set; }
    [BindProperty] public string? Channel { get; set; }
    [BindProperty] public string? PaymentReference { get; set; }
    [BindProperty] public string? ActionType { get; set; }
    [BindProperty] public string? Outcome { get; set; }
    [BindProperty] public DateOnly? PromiseDate { get; set; }
    [BindProperty] public decimal? PromiseAmount { get; set; }

    public async Task<IActionResult> OnGetAsync()
    {
        if (!await LoadAsync()) return NotFound();
        return Page();
    }

    public async Task<IActionResult> OnPostSubmitAsync()
    {
        if (!await LoadAsync()) return NotFound();
        if (!CanSubmit) return Denied("loan.submit");
        if (!Consent) return Back("Record the borrower's written consent to the credit check before submitting.", true);
        var borrower = (await borrowers.GetAsync(Loan!.BorrowerId))!;
        BureauResult report;
        var consentReference = $"CONSENT-{Loan.Reference}";
        try
        {
            report = await bureau.PullAsync(borrower.Mykad, borrower.FullName, consentReference);
        }
        catch (BureauUnavailableException e)
        {
            return Back($"{e.Message}. The application stays in draft; try again shortly.", true);
        }

        var reportId = await loans.SaveBureauAsync(borrower.Id, report, consentReference);
        var dsr = ApprovalPolicy.DebtServiceRatio(Loan.MonthlyInstalment + report.MonthlyCommitments, borrower.MonthlyIncome, borrower.MonthlyExpenses);
        return await Guard(() => loans.SubmitAsync(Id, reportId, dsr),
            Loan.RouteValue == ApprovalRoute.FastTrack ? "Submitted on the fast-track route for a branch decision." : "Submitted to credit assessment.");
    }

    public async Task<IActionResult> OnPostAssessAsync()
    {
        if (!await LoadAsync()) return NotFound();
        if (!CanAssess) return Denied("loan.assess");
        if (Recommendation is not ("Approve" or "Decline") || string.IsNullOrWhiteSpace(Note))
            return Back("Choose a recommendation and record the reasons.", true);
        if (Text.TooLong("The note", Note, 1000) is { } tooLong) return Back(tooLong, true);
        return await Guard(() => loans.AssessAsync(Id, Recommendation, Note.Trim()), "Assessment recorded.");
    }

    public async Task<IActionResult> OnPostApproveAsync()
    {
        if (!await LoadAsync()) return NotFound();
        var decision = ApprovalDecision;
        if (decision is not { Allowed: true }) return decision is null ? Denied("loan.approve") : Back(decision.Reason, true);
        if (Text.TooLong("The note", Note, 1000) is { } tooLong) return Back(tooLong, true);
        return await Guard(() => loans.ApproveAsync(Id, Loan!.Status, Note?.Trim()), "Loan approved and queued for disbursement.");
    }

    public async Task<IActionResult> OnPostRejectAsync()
    {
        if (!await LoadAsync()) return NotFound();
        if (!CanReject) return Denied("loan.reject");
        if (string.IsNullOrWhiteSpace(Note)) return Back("Record the reason for rejecting the application.", true);
        if (Text.TooLong("The reason", Note, 1000) is { } tooLong) return Back(tooLong, true);
        return await Guard(() => loans.RejectAsync(Id, Loan!.Status, Note.Trim()), "Application rejected.");
    }

    public async Task<IActionResult> OnPostCancelAsync()
    {
        if (!await LoadAsync()) return NotFound();
        if (!CanCancel) return Denied("loan.cancel");
        return await Guard(() => loans.CancelAsync(Id, Loan!.Status), "Application cancelled.");
    }

    public async Task<IActionResult> OnPostRepaymentAsync()
    {
        if (!await LoadAsync()) return NotFound();
        if (!CanRepay) return Denied("loan.repayment");
        var date = ReceivedOn ?? Today;
        if (PaymentAmount <= 0 || PaymentAmount > 1_000_000) return Back("Enter the amount received.", true);
        if (date > Today || (Loan!.DisbursedOn is { } d && date < d)) return Back("The payment date must be between disbursement and today.", true);
        if (Channel is null || !Reference.Channels.Contains(Channel)) return Back("Choose how the payment was received.", true);
        if (Channel != "Cash" && string.IsNullOrWhiteSpace(PaymentReference)) return Back("Enter the bank or DuitNow reference for non-cash payments.", true);
        PaymentReference = string.IsNullOrWhiteSpace(PaymentReference) ? null : PaymentReference.Trim();
        if (PaymentReference is not null && (PaymentReference.Length > 40 || !PaymentReference.All(char.IsAsciiLetterOrDigit)))
            return Back("The payment reference is up to 40 letters and digits.", true);
        try
        {
            var result = await loans.PostRepaymentAsync(Id, PaymentAmount, date, Channel, PaymentReference);
            var message = result.Settled
                ? $"Payment posted. The loan is fully settled{(result.RebatedInterest > 0 ? $" with {Format.Money(result.RebatedInterest)} of unearned interest rebated" : "")}."
                : "Payment posted.";
            if (result.Unapplied > 0) message += $" {Format.Money(result.Unapplied)} was more than the amount owed and is held as unapplied for refund.";
            return Back(message);
        }
        catch (ConflictException e)
        {
            return Back(e.Message, true);
        }
    }

    public async Task<IActionResult> OnPostActionAsync()
    {
        if (!await LoadAsync()) return NotFound();
        if (!CanAct) return Denied("loan.collection_action");
        if (ActionType is null || !Reference.ActionTypes.Contains(ActionType) || string.IsNullOrWhiteSpace(Outcome))
            return Back("Choose the type of contact and record the outcome.", true);
        if (ActionType == "PromiseToPay" && (PromiseDate is not { } pd || pd < Today || PromiseAmount is not (> 0 and <= 1_000_000)))
            return Back("A promise to pay needs a future date and an amount.", true);
        Outcome = Text.Flatten(Outcome);
        if (Text.HasControl(Outcome)) return Back("The outcome contains characters that are not allowed.", true);
        if (Text.TooLong("The outcome", Outcome, 200) is { } tooLong) return Back(tooLong, true);
        await loans.AddActionAsync(Id, ActionType, Outcome.Trim(), ActionType == "PromiseToPay" ? PromiseDate : null, ActionType == "PromiseToPay" ? PromiseAmount : null);
        return Back("Contact recorded.");
    }

    public async Task<IActionResult> OnPostWriteOffAsync()
    {
        if (!await LoadAsync()) return NotFound();
        var decision = WriteOffDecision;
        if (decision is not { Allowed: true }) return decision is null ? Denied("loan.write_off") : Back(decision.Reason, true);
        return await Guard(() => loans.WriteOffAsync(Id, Position!.DaysPastDue), "Loan written off.");
    }

    private bool RejectAllowed(Loan loan)
    {
        if (loan.RouteValue == ApprovalRoute.FastTrack && loan.Status == LoanStatus.Submitted)
            return Me.Is(Roles.LoanOfficer, Roles.CreditAssessor, Roles.CreditManager);
        return Me.Is(Roles.CreditAssessor, Roles.CreditManager) && loan.CreatedBy != Me.Id;
    }

    private async Task<IActionResult> Guard(Func<Task> action, string message)
    {
        try
        {
            await action();
            return Back(message);
        }
        catch (ConflictException e)
        {
            return Back(e.Message, true);
        }
    }

    private async Task<bool> LoadAsync()
    {
        Loan = await loans.GetAsync(Id);
        if (Loan is null) return false;
        Instalments = await loans.InstalmentsAsync(Id);
        Repayments = await loans.RepaymentsAsync(Id);
        Actions = await loans.ActionsAsync(Id);
        Trail = await users.AuditAsync(null, null, "loan", Id.ToString(System.Globalization.CultureInfo.InvariantCulture), 50);
        if (Instalments.Count > 0)
        {
            var domain = InstalmentRow.ToDomain(Instalments, Loan.DisbursedOn);
            if (Loan.Status == LoanStatus.Active)
            {
                Position = Arrears.Position(domain, Today);
                SettlementQuote = Settlement.Quote(domain, Today);
            }
        }
        else
        {
            Quote = FlatRateSchedule.Quote(Loan.Amount, Loan.AnnualFlatRate, Loan.TermMonths, Today);
        }

        return true;
    }
}
