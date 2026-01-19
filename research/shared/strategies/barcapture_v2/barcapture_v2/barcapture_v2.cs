using cAlgo.API;
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.FullAccess)]
    public class BarCaptureV2 : Robot
    {
        [Parameter("File Path", DefaultValue = "/Users/alexmihalache/Downloads/")]
        public string FilePath { get; set; } = "/Users/alexmihalache/Downloads/";

        [Parameter("File Name Suffix", DefaultValue = "v2_csvgz")]
        public string FileNameSuffix { get; set; } = "v2_csvgz";

        [Parameter("Bar Resolution", DefaultValue = "m1")]
        public string BarResolution { get; set; } = "m1";

        [Parameter("Timeframes CSV (optional)", DefaultValue = "auto")]
        public string TimeframesCsv { get; set; } = "auto";

        [Parameter("GZip Output", DefaultValue = true)]
        public bool GzipOutput { get; set; }

        [Parameter("Flush Interval Seconds", DefaultValue = 5, MinValue = 1)]
        public int FlushIntervalSeconds { get; set; } = 5;

        [Parameter("Max Buffered Lines", DefaultValue = 5000, MinValue = 1)]
        public int MaxBufferedLines { get; set; } = 5000;

        [Parameter("Write Partial Bar On Stop", DefaultValue = false)]
        public bool WritePartialBarOnStop { get; set; }

        // ----- Optional output groups -----
        [Parameter("Include Bid/Ask OHLC (optional)", DefaultValue = false)]
        public bool IncludeBidAskOhlc { get; set; }

        [Parameter("Include Bid/Ask Tick Counts (optional)", DefaultValue = false)]
        public bool IncludeBidAskCounts { get; set; }

        [Parameter("Include Spread High/Low (optional)", DefaultValue = false)]
        public bool IncludeSpreadExtremes { get; set; }

        [Parameter("Include Path Moments (optional)", DefaultValue = false)]
        public bool IncludePathMoments { get; set; }

        [Parameter("Include Timing (optional)", DefaultValue = false)]
        public bool IncludeTiming { get; set; }

        [Parameter("Enable Quote Movement Decomp (optional)", DefaultValue = false)]
        public bool EnableQuoteMovementDecomp { get; set; }

        private sealed class TfState
        {
            public string TfCode = "";
            public int IntervalSeconds;

            public StreamWriter? Writer;
            public Stream? BaseStream;

            public readonly object LockObj = new object();
            public readonly List<string> Buffer = new List<string>(capacity: 5000);

            public BarState? Current;
        }

        private sealed class BarState
        {
            public DateTime OpenTimeUtc;

            public bool HasTick;

            public double BidOpen, BidHigh, BidLow, BidClose;
            public double AskOpen, AskHigh, AskLow, AskClose;
            public double MidOpen, MidHigh, MidLow, MidClose;

            public long TickCount;
            public int BidUpTicks, BidDownTicks, AskUpTicks, AskDownTicks;
            public int BidChangeCount, AskChangeCount;

            public double SpreadOpen, SpreadHigh, SpreadLow, SpreadClose;
            public int SpreadChangeCount;

            // Online spread stats (per-tick samples)
            public long SpreadN;
            public double SpreadMean;
            public double SpreadM2;

            // TWAP spread integration
            public double SpreadWeightedSumSec;
            public double SpreadTotalSec;
            public double LastSpreadForTwap;

            // Mid path moments
            public double SumAbsDMid;
            public double SumSqDMid;
            public int ZeroDMidCount;
            public int SignChangeCount;
            public int MaxRunLen;
            public int CurRunLen;
            public int PrevNonZeroSign; // -1/0/+1

            // Extrema timing (first time a strictly-new extreme occurs)
            public int TOfHighSec; // -1 if unset
            public int TOfLowSec;  // -1 if unset

            // Intensity
            public int UpdateCount;
            public double SumGapMs;
            public int GapCount;
            public double MaxGapMs;
            public int FirstUpdateMs;
            public int LastUpdateMs;

            public DateTime? LastTickTimeUtc;
            public double? LastBid;
            public double? LastAsk;
            public double? PrevMid;

            // Optional: quote movement decomposition
            public int QmBothUp, QmBothDown, QmBidOnlyUp, QmBidOnlyDown, QmAskOnlyUp, QmAskOnlyDown;
            public double SumPosDMid, SumNegDMid;
            public bool IsFirstTickInBar;
        }

        private readonly List<TfState> _tfs = new List<TfState>();

        protected override void OnStart()
        {
            if (!Directory.Exists(FilePath))
                Directory.CreateDirectory(FilePath);

            var tfCodes = IsAuto(TimeframesCsv) ? new List<string>() : ParseTimeframeCodes(TimeframesCsv);
            if (tfCodes.Count == 0)
                tfCodes = ParseTimeframeCodes(BarResolution);
            if (tfCodes.Count == 0)
            {
                Print("No timeframes parsed from parameters. Stopping.");
                Stop();
                return;
            }

            foreach (var tfCode in tfCodes)
            {
                var intervalSeconds = ParseIntervalSeconds(tfCode);

                var st = new TfState
                {
                    TfCode = tfCode,
                    IntervalSeconds = intervalSeconds,
                };

                var ext = GzipOutput ? ".csv.gz" : ".csv";
                var fileName = Path.Combine(FilePath, $"{Symbol.Name}_bars__{tfCode}__{FileNameSuffix}{ext}");

                // Decision: create new file per run (no append) to avoid accidental duplication.
                var fs = new FileStream(fileName, FileMode.Create, FileAccess.Write, FileShare.Read);
                st.BaseStream = fs;

                Stream outStream = fs;
                if (GzipOutput)
                    outStream = new GZipStream(fs, CompressionLevel.Fastest, leaveOpen: false);

                st.Writer = new StreamWriter(outStream) { AutoFlush = false };
                st.Writer.WriteLine(
                    HeaderLine(
                        includeBidAskOhlc: IncludeBidAskOhlc,
                        includeBidAskCounts: IncludeBidAskCounts,
                        includeSpreadExtremes: IncludeSpreadExtremes,
                        includePathMoments: IncludePathMoments,
                        includeTiming: IncludeTiming,
                        includeQuoteMove: EnableQuoteMovementDecomp
                    )
                );

                _tfs.Add(st);
                Print("BarCaptureV2 {0} -> {1}", tfCode, fileName);
            }

            Timer.Start(FlushIntervalSeconds);
        }

        protected override void OnTick()
        {
            var nowUtc = Server.Time.ToUniversalTime();
            var bid = Symbol.Bid;
            var ask = Symbol.Ask;

            foreach (var st in _tfs)
            {
                UpdateTfOnTick(st, nowUtc, bid, ask);
            }
        }

        protected override void OnTimer()
        {
            foreach (var st in _tfs)
                FlushBuffer(st);
        }

        protected override void OnStop()
        {
            var nowUtc = Server.Time.ToUniversalTime();
            foreach (var st in _tfs)
            {
                if (WritePartialBarOnStop && st.Current != null && st.Current.HasTick)
                {
                    EmitBarLine(st, closeTimeUtc: nowUtc, isPartial: true);
                    st.Current = null;
                }

                FlushBuffer(st);

                try
                {
                    st.Writer?.Flush();
                    st.Writer?.Dispose();
                }
                catch { }

                try
                {
                    st.BaseStream?.Dispose();
                }
                catch { }
            }
        }

        private void UpdateTfOnTick(TfState st, DateTime nowUtc, double bid, double ask)
        {
            var aligned = AlignToInterval(nowUtc, st.IntervalSeconds);

            if (st.Current == null || st.Current.OpenTimeUtc != aligned)
            {
                if (st.Current != null && st.Current.HasTick)
                {
                    EmitBarLine(st, closeTimeUtc: aligned, isPartial: false);
                }

                st.Current = StartNewBar(aligned, nowUtc, bid, ask);
            }

            UpdateCurrentBar(st.Current, st.IntervalSeconds, aligned, nowUtc, bid, ask);

            // Guard: flush if we exceed max buffered lines.
            if (GetBufferedLineCount(st) >= MaxBufferedLines)
                FlushBuffer(st);
        }

        private BarState StartNewBar(DateTime barOpenUtc, DateTime nowUtc, double bid, double ask)
        {
            var mid = 0.5 * (bid + ask);
            var spread = ask - bid;

            var msFromStart = (int)Math.Max(0, (nowUtc - barOpenUtc).TotalMilliseconds);

            var b = new BarState
            {
                OpenTimeUtc = barOpenUtc,
                HasTick = false,

                BidOpen = bid,
                BidHigh = bid,
                BidLow = bid,
                BidClose = bid,

                AskOpen = ask,
                AskHigh = ask,
                AskLow = ask,
                AskClose = ask,

                MidOpen = mid,
                MidHigh = mid,
                MidLow = mid,
                MidClose = mid,

                TickCount = 0,

                SpreadOpen = spread,
                SpreadHigh = spread,
                SpreadLow = spread,
                SpreadClose = spread,

                SpreadN = 0,
                SpreadMean = 0.0,
                SpreadM2 = 0.0,

                SpreadWeightedSumSec = 0.0,
                SpreadTotalSec = 0.0,
                LastSpreadForTwap = spread,

                SumAbsDMid = 0.0,
                SumSqDMid = 0.0,
                ZeroDMidCount = 0,
                SignChangeCount = 0,
                MaxRunLen = 0,
                CurRunLen = 0,
                PrevNonZeroSign = 0,

                TOfHighSec = -1,
                TOfLowSec = -1,

                UpdateCount = 0,
                SumGapMs = 0.0,
                GapCount = 0,
                MaxGapMs = 0.0,
                FirstUpdateMs = msFromStart,
                LastUpdateMs = msFromStart,

                LastTickTimeUtc = nowUtc,
                LastBid = bid,
                LastAsk = ask,
                PrevMid = mid,

                IsFirstTickInBar = true,
            };

            return b;
        }

        private void UpdateCurrentBar(BarState b, int intervalSeconds, DateTime barOpenUtc, DateTime nowUtc, double bid, double ask)
        {
            var mid = 0.5 * (bid + ask);
            var spread = ask - bid;

            // Tick delta / dt integration (gap + TWAP)
            if (b.HasTick && b.LastTickTimeUtc != null)
            {
                var dtMs = (nowUtc - b.LastTickTimeUtc.Value).TotalMilliseconds;
                if (dtMs >= 0)
                {
                    b.SumGapMs += dtMs;
                    b.GapCount += 1;
                    if (dtMs > b.MaxGapMs) b.MaxGapMs = dtMs;

                    var dtSec = dtMs / 1000.0;
                    b.SpreadWeightedSumSec += b.LastSpreadForTwap * dtSec;
                    b.SpreadTotalSec += dtSec;
                }
            }

            var msFromStart = (int)Math.Max(0, (nowUtc - barOpenUtc).TotalMilliseconds);
            b.LastUpdateMs = msFromStart;

            // Bid / Ask OHLC
            b.BidClose = bid;
            if (bid > b.BidHigh) b.BidHigh = bid;
            if (bid < b.BidLow) b.BidLow = bid;

            b.AskClose = ask;
            if (ask > b.AskHigh) b.AskHigh = ask;
            if (ask < b.AskLow) b.AskLow = ask;

            // Mid OHLC + extrema timing
            b.MidClose = mid;
            if (mid > b.MidHigh + EpsPrice())
            {
                b.MidHigh = mid;
                if (b.TOfHighSec == -1)
                    b.TOfHighSec = ClampToBarSeconds(barOpenUtc, nowUtc, isEndExclusive: true, intervalSeconds: intervalSeconds);
            }
            if (mid < b.MidLow - EpsPrice())
            {
                b.MidLow = mid;
                if (b.TOfLowSec == -1)
                    b.TOfLowSec = ClampToBarSeconds(barOpenUtc, nowUtc, isEndExclusive: true, intervalSeconds: intervalSeconds);
            }

            // Counts + direction
            b.TickCount += 1;
            b.UpdateCount += 1;

            if (b.HasTick && b.LastBid != null)
            {
                var d = bid - b.LastBid.Value;
                if (d > EpsPrice()) b.BidUpTicks += 1;
                else if (d < -EpsPrice()) b.BidDownTicks += 1;

                if (Math.Abs(d) > EpsPrice()) b.BidChangeCount += 1;
            }

            if (b.HasTick && b.LastAsk != null)
            {
                var d = ask - b.LastAsk.Value;
                if (d > EpsPrice()) b.AskUpTicks += 1;
                else if (d < -EpsPrice()) b.AskDownTicks += 1;

                if (Math.Abs(d) > EpsPrice()) b.AskChangeCount += 1;
            }

            // Spread OHLC + stats
            b.SpreadClose = spread;
            if (spread > b.SpreadHigh) b.SpreadHigh = spread;
            if (spread < b.SpreadLow) b.SpreadLow = spread;

            if (b.HasTick && Math.Abs(spread - b.LastSpreadForTwap) > EpsSpread())
                b.SpreadChangeCount += 1;

            WelfordUpdate(ref b.SpreadN, ref b.SpreadMean, ref b.SpreadM2, spread);

            // Mid path moments (relative to previous mid)
            if (b.HasTick && b.PrevMid != null)
            {
                var dMid = mid - b.PrevMid.Value;
                var abs = Math.Abs(dMid);
                b.SumAbsDMid += abs;
                b.SumSqDMid += dMid * dMid;

                var sign = 0;
                if (dMid > EpsPrice()) sign = 1;
                else if (dMid < -EpsPrice()) sign = -1;
                else b.ZeroDMidCount += 1;

                if (sign != 0)
                {
                    if (EnableQuoteMovementDecomp)
                    {
                        if (dMid > EpsPrice()) b.SumPosDMid += dMid;
                        else if (dMid < -EpsPrice()) b.SumNegDMid += dMid;
                    }

                    if (b.PrevNonZeroSign == 0)
                    {
                        b.CurRunLen = 1;
                    }
                    else if (sign == b.PrevNonZeroSign)
                    {
                        b.CurRunLen += 1;
                    }
                    else
                    {
                        b.SignChangeCount += 1;
                        b.CurRunLen = 1;
                    }

                    if (b.CurRunLen > b.MaxRunLen)
                        b.MaxRunLen = b.CurRunLen;

                    b.PrevNonZeroSign = sign;
                }
            }

            if (EnableQuoteMovementDecomp && b.LastBid != null && b.LastAsk != null && !b.IsFirstTickInBar)
            {
                var db = bid - b.LastBid.Value;
                var da = ask - b.LastAsk.Value;
                var bUp = db > EpsPrice();
                var bDn = db < -EpsPrice();
                var aUp = da > EpsPrice();
                var aDn = da < -EpsPrice();

                if ((bUp || bDn) || (aUp || aDn))
                {
                    if ((bUp && aUp) || (bDn && aDn))
                    {
                        if (bUp && aUp) b.QmBothUp += 1;
                        else if (bDn && aDn) b.QmBothDown += 1;
                    }
                    else
                    {
                        if (bUp) b.QmBidOnlyUp += 1;
                        if (bDn) b.QmBidOnlyDown += 1;
                        if (aUp) b.QmAskOnlyUp += 1;
                        if (aDn) b.QmAskOnlyDown += 1;
                    }
                }
            }

            b.IsFirstTickInBar = false;
            b.HasTick = true;
            b.PrevMid = mid;

            b.LastBid = bid;
            b.LastAsk = ask;
            b.LastSpreadForTwap = spread;
            b.LastTickTimeUtc = nowUtc;
        }

        private static int GetBufferedLineCount(TfState st)
        {
            lock (st.LockObj)
            {
                return st.Buffer.Count;
            }
        }

        private void EmitBarLine(TfState st, DateTime closeTimeUtc, bool isPartial)
        {
            if (st.Current == null || st.Writer == null || !st.Current.HasTick)
                return;

            var b = st.Current;

            // Finalize TWAP tail to close time
            if (b.LastTickTimeUtc != null)
            {
                var tailMs = (closeTimeUtc - b.LastTickTimeUtc.Value).TotalMilliseconds;
                if (tailMs > 0)
                {
                    var tailSec = tailMs / 1000.0;
                    b.SpreadWeightedSumSec += b.LastSpreadForTwap * tailSec;
                    b.SpreadTotalSec += tailSec;
                }
            }

            var midRange = b.MidHigh - b.MidLow;
            var midBody = b.MidClose - b.MidOpen;

            var clvMid = 0.0;
            if (Math.Abs(midRange) > EpsPrice())
                clvMid = ((b.MidClose - b.MidLow) - (b.MidHigh - b.MidClose)) / midRange;

            var spreadStd = 0.0;
            if (b.SpreadN > 1)
                spreadStd = Math.Sqrt(Math.Max(0.0, b.SpreadM2 / b.SpreadN));

            var spreadTwap = b.SpreadTotalSec > 0 ? (b.SpreadWeightedSumSec / b.SpreadTotalSec) : b.SpreadClose;

            var gapMeanMs = b.GapCount > 0 ? (b.SumGapMs / b.GapCount) : 0.0;
            var gapMaxMs = b.MaxGapMs;

            var tHigh = b.TOfHighSec == -1 ? 0 : b.TOfHighSec;
            var tLow = b.TOfLowSec == -1 ? 0 : b.TOfLowSec;

            // Core columns (always): tf/time/partial + mid OHLC + shape + tick_count + spread core + gap_mean/max
            var values = new List<string>(64)
            {
                st.TfCode,
                FormatTs(b.OpenTimeUtc),
                FormatTs(closeTimeUtc),
                isPartial ? "1" : "0",

                // Mid OHLC (default core)
                F(b.MidOpen), F(b.MidHigh), F(b.MidLow), F(b.MidClose),

                F(midRange), F(midBody), F(clvMid),

                b.TickCount.ToString(CultureInfo.InvariantCulture),

                // Spread core (default)
                F(b.SpreadOpen), F(b.SpreadClose),
                F(b.SpreadMean), F(spreadStd),
                b.SpreadChangeCount.ToString(CultureInfo.InvariantCulture),
                F(spreadTwap),
                F(gapMeanMs, 3),
                F(gapMaxMs, 3),
            };

            // Optional: bid/ask OHLC
            if (IncludeBidAskOhlc)
            {
                values.AddRange(new[]
                {
                    F(b.BidOpen), F(b.BidHigh), F(b.BidLow), F(b.BidClose),
                    F(b.AskOpen), F(b.AskHigh), F(b.AskLow), F(b.AskClose),
                });
            }

            // Optional: bid/ask directional counts + change counts
            if (IncludeBidAskCounts)
            {
                values.AddRange(new[]
                {
                    b.BidUpTicks.ToString(CultureInfo.InvariantCulture),
                    b.BidDownTicks.ToString(CultureInfo.InvariantCulture),
                    b.AskUpTicks.ToString(CultureInfo.InvariantCulture),
                    b.AskDownTicks.ToString(CultureInfo.InvariantCulture),
                    b.BidChangeCount.ToString(CultureInfo.InvariantCulture),
                    b.AskChangeCount.ToString(CultureInfo.InvariantCulture),
                });
            }

            // Optional: spread extremes
            if (IncludeSpreadExtremes)
            {
                values.AddRange(new[] { F(b.SpreadHigh), F(b.SpreadLow) });
            }

            // Optional: path moments
            if (IncludePathMoments)
            {
                values.AddRange(new[]
                {
                    F(b.SumAbsDMid),
                    F(b.SumSqDMid),
                    b.ZeroDMidCount.ToString(CultureInfo.InvariantCulture),
                    b.SignChangeCount.ToString(CultureInfo.InvariantCulture),
                    b.MaxRunLen.ToString(CultureInfo.InvariantCulture),
                });
            }

            // Optional: timing/participation
            if (IncludeTiming)
            {
                values.AddRange(new[]
                {
                    tHigh.ToString(CultureInfo.InvariantCulture),
                    tLow.ToString(CultureInfo.InvariantCulture),
                    b.FirstUpdateMs.ToString(CultureInfo.InvariantCulture),
                    b.LastUpdateMs.ToString(CultureInfo.InvariantCulture),
                });
            }

            if (EnableQuoteMovementDecomp)
            {
                values.Add(b.QmBothUp.ToString(CultureInfo.InvariantCulture));
                values.Add(b.QmBothDown.ToString(CultureInfo.InvariantCulture));
                values.Add(b.QmBidOnlyUp.ToString(CultureInfo.InvariantCulture));
                values.Add(b.QmBidOnlyDown.ToString(CultureInfo.InvariantCulture));
                values.Add(b.QmAskOnlyUp.ToString(CultureInfo.InvariantCulture));
                values.Add(b.QmAskOnlyDown.ToString(CultureInfo.InvariantCulture));
                values.Add(F(b.SumPosDMid));
                values.Add(F(b.SumNegDMid));
            }

            lock (st.LockObj)
            {
                st.Buffer.Add(string.Join(",", values));
            }
        }

        private void FlushBuffer(TfState st)
        {
            if (st.Writer == null)
                return;

            List<string>? local = null;
            lock (st.LockObj)
            {
                if (st.Buffer.Count == 0)
                    return;
                local = new List<string>(st.Buffer);
                st.Buffer.Clear();
            }

            foreach (var line in local)
                st.Writer.WriteLine(line);

            st.Writer.Flush();
        }

        private static string HeaderLine(
            bool includeBidAskOhlc,
            bool includeBidAskCounts,
            bool includeSpreadExtremes,
            bool includePathMoments,
            bool includeTiming,
            bool includeQuoteMove
        )
        {
            var cols = new List<string>
            {
                "tf",
                "open_time",
                "close_time",
                "is_partial",

                // Core: mid OHLC
                "mid_open","mid_high","mid_low","mid_close",

                // Core: shape
                "mid_range","mid_body","clv_mid",

                // Core: activity
                "tick_count",

                // Core: spread
                "spread_open","spread_close",
                "spread_mean","spread_std","spread_change_count","spread_twap",

                // Core: intensity
                "gap_mean_ms","gap_max_ms",
            };

            if (includeBidAskOhlc)
            {
                cols.AddRange(new[]
                {
                    "bid_open","bid_high","bid_low","bid_close",
                    "ask_open","ask_high","ask_low","ask_close",
                });
            }

            if (includeBidAskCounts)
            {
                cols.AddRange(new[]
                {
                    "bid_up_ticks","bid_down_ticks","ask_up_ticks","ask_down_ticks",
                    "bid_change_count","ask_change_count",
                });
            }

            if (includeSpreadExtremes)
            {
                cols.AddRange(new[] { "spread_high", "spread_low" });
            }

            if (includePathMoments)
            {
                cols.AddRange(new[]
                {
                    "sum_abs_dmid","sum_sq_dmid","zero_dmid_count","sign_change_count","max_run_len",
                });
            }

            if (includeTiming)
            {
                cols.AddRange(new[]
                {
                    "t_of_high_sec","t_of_low_sec",
                    "first_update_ms","last_update_ms",
                });
            }

            if (includeQuoteMove)
            {
                cols.AddRange(new[]
                {
                    "qm_both_up","qm_both_down","qm_bid_only_up","qm_bid_only_down","qm_ask_only_up","qm_ask_only_down",
                    "sum_pos_dmid","sum_neg_dmid",
                });
            }

            return string.Join(",", cols);
        }

        private static List<string> ParseTimeframeCodes(string csv)
        {
            var res = new List<string>();
            if (string.IsNullOrWhiteSpace(csv))
                return res;

            var parts = csv.Split(new[] { ',', ';', ' ' }, StringSplitOptions.RemoveEmptyEntries);
            foreach (var p in parts)
            {
                var s = p.Trim().ToLowerInvariant();
                if (s.Length == 0)
                    continue;
                if (IsAuto(s))
                    continue;
                if (!res.Contains(s))
                    res.Add(s);
            }
            return res;
        }

        private static bool IsAuto(string? s)
        {
            if (string.IsNullOrWhiteSpace(s))
                return true;
            var v = s.Trim().ToLowerInvariant();
            return v == "auto" || v == "default";
        }

        private static int ParseIntervalSeconds(string tfCode)
        {
            var s = tfCode.Trim().ToLowerInvariant();

            // seconds: s1, s5, ...
            if (s.StartsWith("s", StringComparison.Ordinal))
            {
                if (int.TryParse(s.Substring(1), NumberStyles.Integer, CultureInfo.InvariantCulture, out var n) && n > 0)
                    return n;
            }

            // minutes: m1, m5, ...
            if (s.StartsWith("m", StringComparison.Ordinal))
            {
                if (int.TryParse(s.Substring(1), NumberStyles.Integer, CultureInfo.InvariantCulture, out var n) && n > 0)
                    return checked(n * 60);
            }

            // hours: h1, h4, ...
            if (s.StartsWith("h", StringComparison.Ordinal))
            {
                if (int.TryParse(s.Substring(1), NumberStyles.Integer, CultureInfo.InvariantCulture, out var n) && n > 0)
                    return checked(n * 3600);
            }

            // fixed daily / weekly (UTC, epoch-aligned)
            if (s == "d1")
                return 86400;
            if (s == "w1")
                return 7 * 86400;

            throw new ArgumentException($"Unsupported timeframe code '{tfCode}'. Use codes like s5,m1,m5,h1,h4,d1,w1.");
        }

        private static DateTime AlignToInterval(DateTime timeUtc, int seconds)
        {
            var total = (long)(timeUtc - DateTime.UnixEpoch).TotalSeconds;
            var floored = total - (total % seconds);
            return DateTime.UnixEpoch.AddSeconds(floored);
        }

        private static string FormatTs(DateTime utc)
        {
            return utc.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture);
        }

        private static string F(double v, int decimals = 5)
        {
            return v.ToString("F" + decimals.ToString(CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);
        }

        private double EpsPrice()
        {
            return Math.Max(Symbol.TickSize * 0.5, 1e-12);
        }

        private double EpsSpread()
        {
            return Math.Max(Symbol.TickSize * 0.5, 1e-12);
        }

        private static void WelfordUpdate(ref long n, ref double mean, ref double m2, double x)
        {
            n += 1;
            var delta = x - mean;
            mean += delta / n;
            var delta2 = x - mean;
            m2 += delta * delta2;
        }

        private static int ClampToBarSeconds(DateTime barOpenUtc, DateTime nowUtc, bool isEndExclusive, int? intervalSeconds)
        {
            var sec = (int)(nowUtc - barOpenUtc).TotalSeconds;
            if (sec < 0) sec = 0;
            if (intervalSeconds.HasValue)
            {
                var max = isEndExclusive ? intervalSeconds.Value - 1 : intervalSeconds.Value;
                if (sec > max) sec = max;
            }
            return sec;
        }
    }
}

