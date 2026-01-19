using cAlgo.API;
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Reflection;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.FullAccess)]
    public class BarDataLoggerV1 : Robot
    {
        [Parameter("File Path", DefaultValue = "/Users/alexmihalache/Downloads/")]
        public string FilePath { get; set; } = "/Users/alexmihalache/Downloads/";

        [Parameter("File Name Suffix", DefaultValue = "v1_csvgz")]
        public string FileNameSuffix { get; set; } = "v1_csvgz";

        [Parameter("Bar Resolution", DefaultValue = "m1")]
        public string BarResolution { get; set; } = "m1";

        [Parameter("Timeframes CSV (optional)", DefaultValue = "auto")]
        public string TimeframesCsv { get; set; } = "auto";

        [Parameter("Write History On Start", DefaultValue = true)]
        public bool WriteHistoryOnStart { get; set; }

        [Parameter("GZip Output", DefaultValue = true)]
        public bool GzipOutput { get; set; }

        [Parameter("Flush/Scan Interval Seconds", DefaultValue = 5, MinValue = 1)]
        public int FlushIntervalSeconds { get; set; }

        private sealed class TfState
        {
            public string TfCode = "";
            public TimeFrame? Tf;
            public Bars? Bars;
            public StreamWriter? Writer;
            public Stream? BaseStream;
            public readonly object LockObj = new object();
            public readonly List<string> Buffer = new List<string>(capacity: 5000);
            public int NextBarIndexToWrite = 0;
            public string FileName = "";
        }

        private readonly List<TfState> _tfs = new List<TfState>();

        protected override void OnStart()
        {
            if (!Directory.Exists(FilePath))
                Directory.CreateDirectory(FilePath);

            // If TimeframesCsv is empty, fall back to a single configured bar resolution.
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
                var tf = ParseTimeFrame(tfCode);
                var bars = GetBarsForTimeFrame(tf);

                var state = new TfState
                {
                    TfCode = tfCode,
                    Tf = tf,
                    Bars = bars,
                };

                var ext = GzipOutput ? ".csv.gz" : ".csv";
                state.FileName = Path.Combine(FilePath, $"{Symbol.Name}_bars__{tfCode}__{FileNameSuffix}{ext}");

                // Decision: create new file per run (no append) to avoid accidental duplication.
                var fs = new FileStream(state.FileName, FileMode.Create, FileAccess.Write, FileShare.Read);
                state.BaseStream = fs;

                Stream outStream = fs;
                if (GzipOutput)
                    outStream = new GZipStream(fs, CompressionLevel.Fastest, leaveOpen: false);

                state.Writer = new StreamWriter(outStream) { AutoFlush = false };
                state.Writer.WriteLine("tf,open_time,open,high,low,close,tick_volume");

                // Initialize cursor for writing bars.
                state.NextBarIndexToWrite = 0;

                if (WriteHistoryOnStart)
                    CaptureClosedBars(state);
                else
                    state.NextBarIndexToWrite = Math.Max(0, (bars?.Count ?? 0) - 1);

                _tfs.Add(state);
                Print("Bar logger (v1) {0} -> {1}", tfCode, state.FileName);
            }

            Timer.Start(FlushIntervalSeconds);
        }

        protected override void OnTimer()
        {
            foreach (var st in _tfs)
            {
                CaptureClosedBars(st);
                FlushBuffer(st);
            }
        }

        protected override void OnStop()
        {
            foreach (var st in _tfs)
            {
                CaptureClosedBars(st);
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

        private Bars GetBarsForTimeFrame(TimeFrame tf)
        {
            // Prefer explicit symbol overload when present; fallback to current symbol.
            try
            {
                return MarketData.GetBars(tf, Symbol.Name);
            }
            catch
            {
                return MarketData.GetBars(tf);
            }
        }

        private void CaptureClosedBars(TfState st)
        {
            if (st.Bars == null || st.Writer == null)
                return;

            var bars = st.Bars;

            // Last bar is typically still forming.
            var lastClosedIndex = bars.Count - 2;
            if (lastClosedIndex < 0)
                return;

            var start = st.NextBarIndexToWrite;
            if (start < 0)
                start = 0;
            if (start > lastClosedIndex)
                return;

            for (var i = start; i <= lastClosedIndex; i++)
            {
                var t = bars.OpenTimes[i].ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture);
                var o = bars.OpenPrices[i].ToString(CultureInfo.InvariantCulture);
                var h = bars.HighPrices[i].ToString(CultureInfo.InvariantCulture);
                var l = bars.LowPrices[i].ToString(CultureInfo.InvariantCulture);
                var c = bars.ClosePrices[i].ToString(CultureInfo.InvariantCulture);
                var v = bars.TickVolumes[i].ToString(CultureInfo.InvariantCulture);

                lock (st.LockObj)
                {
                    st.Buffer.Add($"{st.TfCode},{t},{o},{h},{l},{c},{v}");
                }
            }

            st.NextBarIndexToWrite = lastClosedIndex + 1;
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
            {
                st.Writer.WriteLine(line);
            }
            st.Writer.Flush();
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

        private static TimeFrame ParseTimeFrame(string tfCode)
        {
            // Strategy: attempt to use TimeFrame.Parse if present, otherwise map to known static members.
            // This avoids hard-coding an API version; the mapping is based on cTrader's own naming.
            var type = typeof(TimeFrame);

            var parse = type.GetMethod("Parse", BindingFlags.Public | BindingFlags.Static, null, new[] { typeof(string) }, null);
            if (parse != null)
            {
                try
                {
                    var v = parse.Invoke(null, new object[] { tfCode });
                    if (v is TimeFrame tf)
                        return tf;
                }
                catch { }
            }

            // Map common codes to typical member names (try multiple candidates to be resilient across cTrader builds).
            foreach (var memberName in CandidateTimeFrameMemberNames(tfCode))
            {
                var field = type.GetField(memberName, BindingFlags.Public | BindingFlags.Static);
                if (field != null && field.GetValue(null) is TimeFrame tfField)
                    return tfField;

                var prop = type.GetProperty(memberName, BindingFlags.Public | BindingFlags.Static);
                if (prop != null && prop.GetValue(null, null) is TimeFrame tfProp)
                    return tfProp;
            }

            throw new ArgumentException($"Unsupported timeframe code '{tfCode}'. Try codes like m1,m5,m15,h1,h4,d1,w1,month1.");
        }

        private static IEnumerable<string> CandidateTimeFrameMemberNames(string tfCode)
        {
            var s = tfCode.Trim().ToLowerInvariant();

            // Seconds: some builds use Second, others may use Second1.
            if (s == "s1")
            {
                yield return "Second";
                yield return "Second1";
                yield break;
            }
            if (s.StartsWith("s", StringComparison.Ordinal))
            {
                var n = s.Substring(1);
                yield return "Second" + n;
                yield break;
            }

            // Minutes
            if (s == "m1")
            {
                yield return "Minute";
                yield return "Minute1";
                yield break;
            }
            if (s.StartsWith("m", StringComparison.Ordinal))
            {
                yield return "Minute" + s.Substring(1);
                yield break;
            }

            // Hours
            if (s == "h1")
            {
                yield return "Hour";
                yield return "Hour1";
                yield break;
            }
            if (s.StartsWith("h", StringComparison.Ordinal))
            {
                yield return "Hour" + s.Substring(1);
                yield break;
            }

            // Daily/Weekly/Monthly
            if (s == "d1")
            {
                yield return "Daily";
                yield return "Daily1";
                yield break;
            }
            if (s == "w1")
            {
                yield return "Weekly";
                yield break;
            }
            if (s == "month1" || s == "mo1" || s == "mn1")
            {
                yield return "Monthly";
                yield break;
            }

            // Fallback: try title-cased code directly (e.g. "Daily", "Hour4")
            yield return char.ToUpperInvariant(s[0]) + s.Substring(1);
        }

        // Legacy helper kept in case we need to compare older builds; not used by current parser.
        private static string ToTimeFrameMemberName(string tfCode)
        {
            var s = tfCode.Trim().ToLowerInvariant();
            return char.ToUpperInvariant(s[0]) + s.Substring(1);
        }
    }
}

