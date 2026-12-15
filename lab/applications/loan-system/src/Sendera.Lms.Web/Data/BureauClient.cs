using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Sendera.Lms.Web.Infrastructure;

namespace Sendera.Lms.Web.Data;

public sealed class BureauResult
{
    [JsonPropertyName("report_id")] public string ReportId { get; init; } = "";
    [JsonPropertyName("score")] public int Score { get; init; }
    [JsonPropertyName("grade")] public string Grade { get; init; } = "";
    [JsonPropertyName("open_facilities")] public int OpenFacilities { get; init; }
    [JsonPropertyName("monthly_commitments")] public decimal MonthlyCommitments { get; init; }
    [JsonPropertyName("worst_arrears_months")] public int WorstArrearsMonths { get; init; }
    [JsonPropertyName("enquiries_12m")] public int Enquiries12m { get; init; }
    [JsonPropertyName("special_attention")] public bool SpecialAttention { get; init; }
}

public sealed class BureauUnavailableException(string message, Exception? inner = null) : Exception(message, inner);

public sealed class BureauClient(HttpClient http, LmsSettings settings)
{
    public async Task<BureauResult> PullAsync(string mykad, string fullName, string consentReference, CancellationToken ct = default)
    {
        var body = JsonSerializer.Serialize(new { mykad, full_name = fullName, consent_reference = consentReference, purpose = "credit-assessment" });
        using var request = new HttpRequestMessage(HttpMethod.Post, "/v1/reports")
        {
            Content = new StringContent(body, Encoding.UTF8, "application/json"),
        };
        request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", settings.BureauApiKey);
        try
        {
            using var response = await http.SendAsync(request, ct);
            if (!response.IsSuccessStatusCode)
                throw new BureauUnavailableException($"The credit bureau answered {(int)response.StatusCode}");
            return await response.Content.ReadFromJsonAsync<BureauResult>(ct) ?? throw new BureauUnavailableException("The credit bureau returned no report");
        }
        catch (HttpRequestException e)
        {
            throw new BureauUnavailableException("The credit bureau could not be reached", e);
        }
        catch (TaskCanceledException e)
        {
            throw new BureauUnavailableException("The credit bureau did not answer in time", e);
        }
    }
}
