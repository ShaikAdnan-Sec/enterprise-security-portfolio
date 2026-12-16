namespace Orvessa.Settlement.Ops;

public static class Probe
{
    public static async Task<int> ServeAsync(Func<Action<string>, CancellationToken, Task> work)
    {
        ArgumentNullException.ThrowIfNull(work);
        var stage = "starting";
        var builder = WebApplication.CreateSlimBuilder();
        builder.Logging.SetMinimumLevel(LogLevel.Warning);
        builder.WebHost.ConfigureKestrel(k => k.AddServerHeader = false);
        var app = builder.Build();
        app.MapGet("/healthz", () => Results.Text("ok"));
        app.MapGet("/stage", () => stage == "ready" ? Results.Text(stage) : Results.Text(stage, statusCode: stage == "failed" ? 500 : 202));
        await app.StartAsync();
        try
        {
            await work(s => stage = s, app.Lifetime.ApplicationStopping);
        }
        catch (OperationCanceledException) when (app.Lifetime.ApplicationStopping.IsCancellationRequested)
        {
            return 0;
        }
#pragma warning disable CA1031
        catch (Exception e)
#pragma warning restore CA1031
        {
            stage = "failed";
            await Console.Error.WriteLineAsync(e.ToString());
        }

        await app.WaitForShutdownAsync();
        return stage == "failed" ? 1 : 0;
    }

    public static async Task<int> RunAsync()
    {
        using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(4) };
        try
        {
            using var response = await http.GetAsync(new Uri("http://127.0.0.1:8080/stage"));
            return response.StatusCode == System.Net.HttpStatusCode.OK ? 0 : 1;
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException)
        {
            return 1;
        }
    }
}
