using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using Jellyfin.Database.Implementations.Enums;
using MediaBrowser.Common.Configuration;
using MediaBrowser.Common.Plugins;
using MediaBrowser.Controller;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Entities.Movies;
using MediaBrowser.Controller.Entities.TV;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.MediaSegments;
using MediaBrowser.Controller.Plugins;
using MediaBrowser.Model;
using MediaBrowser.Model.MediaSegments;
using MediaBrowser.Model.Plugins;
using MediaBrowser.Model.Serialization;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;

namespace SkipMark.Jellyfin;

public class PluginConfiguration : BasePluginConfiguration
{
    public string EngineUrl { get; set; } = "http://127.0.0.1:8765";

    public bool Intros { get; set; } = true;

    public bool Credits { get; set; } = true;

    public bool Movies { get; set; }
}

public class Plugin : BasePlugin<PluginConfiguration>, IHasWebPages
{
    public Plugin(IApplicationPaths paths, IXmlSerializer xml)
        : base(paths, xml)
    {
        Instance = this;
    }

    public static Plugin? Instance { get; private set; }

    public override string Name => "SkipMark";

    public override string Description => "The skip button, right on time.";

    public override Guid Id => new("8b1f6a52-3c0e-4b7d-8f55-6a0f0d1e9c22");

    public IEnumerable<PluginPageInfo> GetPages() =>
        [new PluginPageInfo { Name = Name, EmbeddedResourcePath = "SkipMark.Jellyfin.config.html" }];
}

public class Registrator : IPluginServiceRegistrator
{
    public void RegisterServices(IServiceCollection serviceCollection, IServerApplicationHost applicationHost) =>
        serviceCollection.AddSingleton<IMediaSegmentProvider, SkipMarkProvider>();
}

public record EngineStatus(bool Ok, bool Blocked, string? Problem, string? Problem_ar, string? Device);

/// <summary>Tells the settings page whether the server (not the browser) can reach the engine.</summary>
[ApiController]
[Route("SkipMark")]
[Authorize(Policy = "RequiresElevation")]
public class StatusController : ControllerBase
{
    private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(4) };

    [HttpGet("Status")]
    public async Task<ActionResult<EngineStatus>> Status(CancellationToken cancel)
    {
        try
        {
            return await Http.GetFromJsonAsync<EngineStatus>(Plugin.Instance!.Configuration.EngineUrl.TrimEnd('/') + "/health", cancel)
                .ConfigureAwait(false) ?? new EngineStatus(false, false, null, null, null);
        }
        catch (Exception e) when (e is HttpRequestException or JsonException or InvalidOperationException or UriFormatException
                                  || (e is OperationCanceledException && !cancel.IsCancellationRequested))
        {
            return new EngineStatus(false, false, null, null, null);
        }
    }
}

public record Segment(double Start, double End, string? Confidence, string? Method);

public record Result(Segment? Intro, Segment? Credits);

public class SkipMarkProvider(ILibraryManager library, ILogger<SkipMarkProvider> log) : IMediaSegmentProvider
{
    private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromMinutes(30) };

    public string Name => "SkipMark";

    public ValueTask<bool> Supports(BaseItem item) =>
        ValueTask.FromResult(item is Episode || (item is Movie && Plugin.Instance!.Configuration.Movies));

    public Task CleanupExtractedData(Guid itemId, CancellationToken cancellationToken) => Task.CompletedTask;

    public async Task<IReadOnlyList<MediaSegmentDto>> GetMediaSegments(
        MediaSegmentGenerationRequest request, CancellationToken cancellationToken)
    {
        var item = library.GetItemById(request.ItemId);
        if (string.IsNullOrEmpty(item?.Path))
        {
            return [];
        }

        var o = Plugin.Instance!.Configuration;
        var wantIntro = o.Intros && item is Episode;
        if (!wantIntro && !o.Credits)
        {
            return [];
        }

        // StringContent (not PostAsJsonAsync) so the request carries a Content-Length instead of being chunked.
        using var body = new StringContent(
            JsonSerializer.Serialize(new { path = item.Path, intros = wantIntro, credits = o.Credits }), Encoding.UTF8, "application/json");
        using var reply = await Send(o.EngineUrl.TrimEnd('/'), body, cancellationToken).ConfigureAwait(false);
        if (!reply.IsSuccessStatusCode)
        {
            // Throwing (not returning an empty list) keeps "engine failed" distinct from "nothing found".
            var text = await reply.Content.ReadAsStringAsync(cancellationToken).ConfigureAwait(false);
            throw new HttpRequestException($"SkipMark engine {(int)reply.StatusCode}: {text}");
        }

        var found = await reply.Content.ReadFromJsonAsync<Result>(cancellationToken).ConfigureAwait(false);
        var list = new List<MediaSegmentDto>();
        // Nothing outside the video, for example when the file was replaced after the last library scan.
        var length = item.RunTimeTicks is > 0 ? item.RunTimeTicks.Value / (double)TimeSpan.TicksPerSecond : double.MaxValue;
        var credits = o.Credits ? found?.Credits : null;
        if (credits != null)
        {
            credits = credits with { End = Math.Min(credits.End, length) };
            if (credits.Start <= 0 || credits.End <= credits.Start || (length < double.MaxValue && credits.Start <= length / 2))
            {
                credits = null;
            }
        }

        var intro = wantIntro ? found?.Intro : null;
        if (intro != null && (intro.Start < 0 || intro.End <= intro.Start || intro.End >= length || (credits != null && intro.End > credits.Start)))
        {
            intro = null;
        }

        if (intro != null)
        {
            list.Add(Make(item.Id, MediaSegmentType.Intro, intro));
        }

        if (credits != null)
        {
            list.Add(Make(item.Id, MediaSegmentType.Outro, credits));
        }

        log.LogInformation("SkipMark: {Path} intro={Intro} credits={Credits}", item.Path, intro, credits);
        return list;
    }

    private static async Task<HttpResponseMessage> Send(string url, HttpContent body, CancellationToken cancel)
    {
        try
        {
            return await Http.PostAsync(url + "/analyze", body, cancel).ConfigureAwait(false);
        }
        catch (HttpRequestException e)
        {
            throw new HttpRequestException($"The SkipMark engine does not answer at {url}. Start SkipMark on that computer, then run the scan again.", e);
        }
    }

    private static MediaSegmentDto Make(Guid item, MediaSegmentType type, Segment s) => new()
    {
        Id = Guid.NewGuid(),
        ItemId = item,
        Type = type,
        StartTicks = (long)(s.Start * TimeSpan.TicksPerSecond),
        EndTicks = (long)(s.End * TimeSpan.TicksPerSecond)
    };
}
