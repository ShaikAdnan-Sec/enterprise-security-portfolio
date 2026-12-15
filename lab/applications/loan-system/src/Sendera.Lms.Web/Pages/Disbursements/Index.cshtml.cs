using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Sendera.Lms.Domain;
using Sendera.Lms.Web.Data;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Pages.Disbursements;

[Authorize(Roles = Roles.Finance)]
public sealed class IndexModel(DisbursementStore store, Clock clock) : LmsPage
{
    public IReadOnlyList<QueuedLoan> Queue { get; private set; } = [];
    public IReadOnlyList<DisbursementBatch> Batches { get; private set; } = [];
    public DateOnly Today => clock.Today;

    public async Task OnGetAsync()
    {
        Queue = await store.QueueAsync();
        Batches = await store.BatchesAsync();
    }

    public async Task<IActionResult> OnPostAsync(int[] ids, DateOnly? valueDate)
    {
        var date = valueDate ?? Today;
        if (date < Today) return Back("The value date cannot be in the past.", true);
        if (ids is null || ids.Length == 0) return Back("Select the loans to include in the batch.", true);
        try
        {
            await store.CreateBatchAsync(ids.Distinct().ToList(), date);
            return Back($"Batch created with {ids.Distinct().Count()} loans. Download the file and upload it to the bank.");
        }
        catch (ConflictException e)
        {
            return Back(e.Message, true);
        }
    }
}
