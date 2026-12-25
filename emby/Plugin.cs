using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Emby.Web.GenericEdit;
using MediaBrowser.Common;
using MediaBrowser.Common.Configuration;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.Persistence;
using MediaBrowser.Controller.Plugins;
using MediaBrowser.Model.Entities;
using MediaBrowser.Model.Logging;
using MediaBrowser.Model.Serialization;
using MediaBrowser.Model.Tasks;

namespace SkipMark.Emby
{
    public class Options : EditableOptionsBase
    {
        public override string EditorTitle => "SkipMark";

        public override string EditorDescription =>
            "Finds intros and end credits locally. The SkipMark engine must be running on this computer.";

        [DisplayName("Engine address")]
        public string EngineUrl { get; set; } = "http://127.0.0.1:8765";

        [DisplayName("Write markers")]
        [Description("Off = only log what would be written.")]
        public bool WriteMarkers { get; set; } = false;

        [DisplayName("Replace existing markers")]
        [Description("Off = fill in missing markers only. Replaced markers are backed up first.")]
        public bool ReplaceExisting { get; set; } = false;

        [DisplayName("Mark intros")]
        public bool Intros { get; set; } = true;

        [DisplayName("Mark end credits")]
        public bool Credits { get; set; } = true;

        [DisplayName("Include movies")]
        public bool Movies { get; set; } = false;

        [DisplayName("Only this series")]
        [Description("Exact series name, for trying the plugin on one show. Empty = everything.")]
        public string OnlySeries { get; set; } = "";
    }

    public class Plugin : BasePluginSimpleUI<Options>
    {
        public static Plugin Instance { get; private set; }

        public Plugin(IApplicationHost host) : base(host)
        {
            Instance = this;
        }

        public override string Name => "SkipMark";

        public override string Description => "Accurate local intro and end-credits markers.";

        public override Guid Id => new Guid("5d0c0b0e-6a57-4a0e-9d6b-2f6c1c7f8a11");

        public Options Current => GetOptions();
    }

    public class Segment
    {
        public double start { get; set; }
        public double end { get; set; }
        public string confidence { get; set; }
        public string method { get; set; }
    }

    public class Result
    {
        public Segment intro { get; set; }
        public Segment credits { get; set; }
    }

    public class Health
    {
        public bool ok { get; set; }
        public bool blocked { get; set; }
        public string problem { get; set; }
    }

    public class Request
    {
        public string path { get; set; }
    }

    public class DetectTask : IScheduledTask
    {
        private static readonly HttpClient Http = new HttpClient { Timeout = TimeSpan.FromMinutes(30) };

        private readonly ILibraryManager library;
        private readonly IItemRepository repository;
        private readonly IJsonSerializer json;
        private readonly IApplicationPaths paths;
        private readonly ILogger log;

        public DetectTask(ILibraryManager library, IItemRepository repository, IJsonSerializer json,
            IApplicationPaths paths, ILogManager logs)
        {
            this.library = library;
            this.repository = repository;
            this.json = json;
            this.paths = paths;
            log = logs.GetLogger("SkipMark");
        }

        public string Name => "SkipMark: detect intros and credits";
        public string Key => "SkipMarkDetect";
        public string Description => "Analyses videos that have no markers yet.";
        public string Category => "SkipMark";

        public IEnumerable<TaskTriggerInfo> GetDefaultTriggers()
        {
            yield return new TaskTriggerInfo
            {
                Type = TaskTriggerInfo.TriggerDaily,
                TimeOfDayTicks = TimeSpan.FromHours(4).Ticks
            };
        }

        public async Task Execute(CancellationToken cancel, IProgress<double> progress)
        {
            var o = Plugin.Instance.Current;
            var url = (o.EngineUrl ?? "").TrimEnd('/');
            await CheckEngine(url, cancel).ConfigureAwait(false);   // not usable: fail the task visibly, touch nothing

            var items = library.GetItemList(new InternalItemsQuery
            {
                IncludeItemTypes = o.Movies ? new[] { "Episode", "Movie" } : new[] { "Episode" },
                Recursive = true
            }).Where(i => !string.IsNullOrEmpty(i.Path) && (i.RunTimeTicks ?? 0) > 0)
              .Where(i => string.IsNullOrWhiteSpace(o.OnlySeries) ||
                          string.Equals((i as MediaBrowser.Controller.Entities.TV.Episode)?.SeriesName, o.OnlySeries.Trim(),
                              StringComparison.OrdinalIgnoreCase))
              .ToList();

            int written = 0, failed = 0, unreachable = 0, answered = 0;
            for (var n = 0; n < items.Count; n++)
            {
                cancel.ThrowIfCancellationRequested();
                progress.Report(100.0 * n / items.Count);
                var item = items[n];
                try
                {
                    var now = repository.GetChapters(item);
                    var wantIntro = o.Intros && item is MediaBrowser.Controller.Entities.TV.Episode &&
                                    (o.ReplaceExisting || now.All(c => c.MarkerType != MarkerType.IntroStart));
                    // End credits in the first half of a video are a mistake (often 0:00): treat them as missing.
                    var wantCredits = o.Credits &&
                                      (o.ReplaceExisting || !now.Any(c => c.MarkerType == MarkerType.CreditsStart &&
                                                                          c.StartPositionTicks > item.RunTimeTicks / 2));
                    if (!wantIntro && !wantCredits) continue;

                    var found = await Ask(url, item.Path, cancel).ConfigureAwait(false);
                    unreachable = 0;
                    answered++;
                    if (Apply(item, wantIntro ? found.intro : null, wantCredits ? found.credits : null, o.WriteMarkers)) written++;
                }
                catch (OperationCanceledException) when (cancel.IsCancellationRequested)
                {
                    throw;
                }
                catch (HttpRequestException e)
                {
                    failed++;
                    log.Error("SkipMark: {0}: {1}", item.Path, e.Message);
                    if (++unreachable >= 3) throw;   // the engine went away: stop instead of failing the whole library
                }
                catch (Exception e)
                {
                    failed++;
                    unreachable = 0;
                    log.Error("SkipMark: {0}: {1}", item.Path, e.Message);
                    // Nothing works, for example because the engine cannot see the media folders: say so instead of failing thousands of files.
                    if (answered == 0 && failed >= 20)
                        throw new InvalidOperationException("SkipMark: the first " + failed + " files all failed. Last reason: " + e.Message);
                }
            }

            progress.Report(100);
            log.Info("SkipMark: finished. items={0} {1}={2} failed={3}", items.Count,
                o.WriteMarkers ? "written" : "would-write", written, failed);
        }

        private async Task CheckEngine(string url, CancellationToken cancel)
        {
            Health health = null;
            try
            {
                using (var r = await Http.GetAsync(url + "/health", cancel).ConfigureAwait(false))
                {
                    if (r.IsSuccessStatusCode)
                        health = json.DeserializeFromString<Health>(await r.Content.ReadAsStringAsync().ConfigureAwait(false));
                }
            }
            catch (Exception e) when (!cancel.IsCancellationRequested)
            {
                log.Error("SkipMark: {0}: {1}", url, e.Message);
            }

            if (health == null || !health.ok)
                throw new InvalidOperationException("The SkipMark engine does not answer at " + url + ". Start SkipMark on that computer, then run this task again.");
            if (health.blocked)
                throw new InvalidOperationException("SkipMark engine: " + health.problem);
        }

        private async Task<Result> Ask(string url, string path, CancellationToken cancel)
        {
            using (var body = new StringContent(json.SerializeToString(new Request { path = path }), Encoding.UTF8, "application/json"))
            using (var r = await Http.PostAsync(url + "/analyze", body, cancel).ConfigureAwait(false))
            {
                var text = await r.Content.ReadAsStringAsync().ConfigureAwait(false);
                if (!r.IsSuccessStatusCode) throw new InvalidOperationException((int)r.StatusCode + " " + text);
                return json.DeserializeFromString<Result>(text);
            }
        }

        private bool Apply(BaseItem item, Segment intro, Segment credits, bool write)
        {
            // Never write a marker that lies outside the video, for example when the file was replaced after the last library scan.
            var length = (item.RunTimeTicks ?? 0) / 1e7;
            if (intro != null && !(intro.start >= 0 && intro.end > intro.start && intro.end < length)) intro = null;
            if (credits != null && !(credits.start > length / 2 && credits.start < length)) credits = null;

            var wanted = new List<ChapterInfo>();
            if (intro != null)
            {
                wanted.Add(Marker(MarkerType.IntroStart, intro.start));
                wanted.Add(Marker(MarkerType.IntroEnd, intro.end));
            }
            if (credits != null) wanted.Add(Marker(MarkerType.CreditsStart, credits.start));
            if (wanted.Count == 0) return false;

            // Read again: the analysis may have taken minutes.
            var chapters = repository.GetChapters(item);
            var replaced = chapters.Where(c => wanted.Any(w => w.MarkerType == c.MarkerType)).ToList();
            if (replaced.Count == wanted.Count && wanted.All(w => replaced.Any(c => c.MarkerType == w.MarkerType &&
                    Math.Abs(c.StartPositionTicks - w.StartPositionTicks) < TimeSpan.TicksPerSecond / 2)))
                return false;                        // already right: no write, no backup line

            log.Info("SkipMark: {0} intro={1} credits={2}{3}", item.Path,
                intro == null ? "-" : intro.start + ">" + intro.end, credits == null ? "-" : credits.start.ToString(),
                write ? "" : " (dry run)");
            if (!write) return true;

            if (replaced.Count > 0) Backup(item, replaced);
            chapters = chapters.Except(replaced).Concat(wanted).ToList();
            chapters = chapters.OrderBy(c => c.StartPositionTicks).ToList();
            for (var i = 0; i < chapters.Count; i++) chapters[i].ChapterIndex = i;
            repository.SaveChapters(item.InternalId, chapters);
            return true;
        }

        private static ChapterInfo Marker(MarkerType type, double seconds)
        {
            return new ChapterInfo { Name = type.ToString(), MarkerType = type, StartPositionTicks = (long)(seconds * 1e7) };
        }

        private void Backup(BaseItem item, List<ChapterInfo> old)
        {
            var dir = Path.Combine(paths.PluginConfigurationsPath, "SkipMark");
            Directory.CreateDirectory(dir);
            var lines = old.Select(c => string.Join("\t", DateTime.UtcNow.ToString("o"), item.InternalId, item.Path,
                c.MarkerType, c.StartPositionTicks));
            File.AppendAllLines(Path.Combine(dir, "replaced-markers.tsv"), lines, Encoding.UTF8);
        }
    }
}
