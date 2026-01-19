using cAlgo.API;
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.FullAccess)]
    public class TickDataLoggerV1 : Robot
    {
        [Parameter("File Path", DefaultValue = "/Users/alexmihalache/Downloads/")]
        public string FilePath { get; set; }

        [Parameter("File Name Suffix", DefaultValue = "v1_csvgz")]
        public string FileNameSuffix { get; set; }

        [Parameter("Include Spread", DefaultValue = true)]
        public bool IncludeSpread { get; set; }

        [Parameter("GZip Output", DefaultValue = true)]
        public bool GzipOutput { get; set; }

        [Parameter("Flush Interval Seconds", DefaultValue = 5, MinValue = 1)]
        public int FlushIntervalSeconds { get; set; }

        private StreamWriter? _writer;
        private Stream? _baseStream;
        private readonly object _lock = new object();
        private readonly List<string> _buffer = new List<string>(capacity: 5000);
        private string _fileName = "";

        protected override void OnStart()
        {
            if (!Directory.Exists(FilePath))
                Directory.CreateDirectory(FilePath);

            var ext = GzipOutput ? ".csv.gz" : ".csv";
            _fileName = Path.Combine(FilePath, $"{Symbol.Name}_ticks__{FileNameSuffix}{ext}");

            // Decision: create a new file per job_id-suffixed run (no append). This prevents accidental duplication.
            var fs = new FileStream(_fileName, FileMode.Create, FileAccess.Write, FileShare.Read);
            _baseStream = fs;

            Stream outStream = fs;
            if (GzipOutput)
            {
                // Decision: fastest safe compression level for large streaming output.
                outStream = new GZipStream(fs, CompressionLevel.Fastest, leaveOpen: false);
            }

            _writer = new StreamWriter(outStream) { AutoFlush = false };

            // Header
            if (IncludeSpread)
                _writer.WriteLine("ts,bid,ask,spread");
            else
                _writer.WriteLine("ts,bid,ask");

            Timer.Start(FlushIntervalSeconds);
            Print("Started logging ticks (v1) for {0} to {1}", Symbol.Name, _fileName);
        }

        protected override void OnTick()
        {
            // Decision: invariant culture to keep decimal '.' regardless of system locale.
            var ts = Server.Time.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture);
            var bid = Symbol.Bid.ToString(CultureInfo.InvariantCulture);
            var ask = Symbol.Ask.ToString(CultureInfo.InvariantCulture);
            if (IncludeSpread)
            {
                var spr = Symbol.Spread.ToString(CultureInfo.InvariantCulture);
                lock (_lock)
                {
                    _buffer.Add($"{ts},{bid},{ask},{spr}");
                }
            }
            else
            {
                lock (_lock)
                {
                    _buffer.Add($"{ts},{bid},{ask}");
                }
            }
        }

        protected override void OnTimer()
        {
            FlushBuffer();
        }

        protected override void OnStop()
        {
            FlushBuffer();
            try
            {
                _writer?.Flush();
                _writer?.Dispose();
            }
            catch { }
            try
            {
                _baseStream?.Dispose();
            }
            catch { }
        }

        private void FlushBuffer()
        {
            if (_writer == null)
                return;

            List<string>? local = null;
            lock (_lock)
            {
                if (_buffer.Count == 0)
                    return;
                local = new List<string>(_buffer);
                _buffer.Clear();
            }

            foreach (var line in local)
            {
                _writer.WriteLine(line);
            }
            _writer.Flush();
        }
    }
}

