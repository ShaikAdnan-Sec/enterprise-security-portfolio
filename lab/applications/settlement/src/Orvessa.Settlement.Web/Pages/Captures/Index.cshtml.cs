using Microsoft.AspNetCore.Mvc;
using Orvessa.Settlement.Data;
using Orvessa.Settlement.Domain;
using Orvessa.Settlement.Web.Infrastructure;

namespace Orvessa.Settlement.Web.Pages.Captures;

public sealed class IndexModel : SettlementPage
{
    public IReadOnlyList<DateOnly> Waiting { get; private set; } = [];
    public IReadOnlyList<CaptureFileRow> Files { get; private set; } = [];

    public async Task OnGetAsync()
    {
        Waiting = await Service.WaitingCapturesAsync();
        Files = await Queries.CaptureFilesAsync();
    }

    public Task<IActionResult> OnPostImportAsync(DateOnly date) => DoAsync(Roles.Prepare, "/Captures", async actor =>
        $"Imported {await Service.ImportCapturesAsync(date, actor)} lines for {Show.Day(date)}.");

    public Task<IActionResult> OnPostSetAsideAsync(DateOnly date, string? reason) => DoAsync(Roles.Approve, "/Captures", async actor =>
    {
        await Service.SetAsideAsync(date, reason, actor);
        return $"The file for {Show.Day(date)} is set aside. It waits again if OrvessaPay replaces it.";
    });

    public async Task<IActionResult> OnPostPrepareAsync(DateOnly date)
    {
        var id = 0;
        var result = await DoAsync(Roles.Prepare, "/Captures", async actor =>
        {
            id = await Service.PrepareAsync(date, actor);
            return "Batch prepared. Finance must approve it.";
        });
        return id > 0 ? LocalRedirect($"/Batches/{id}") : result;
    }
}
