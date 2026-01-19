using cAlgo.API;
using System.IO;
using System.Collections.Generic;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.FullAccess)]
    public class TickDataLogger : Robot
    {
        [Parameter("File Path", DefaultValue = "/Users/alexmihalache/Downloads/")]
        public string FilePath { get; set; }

        [Parameter("File Name Suffix", DefaultValue = "v0_tweaked")]
        public string FileNameSuffix { get; set; }

        [Parameter("Include Spread", DefaultValue = true)]
        public bool IncludeSpread { get; set; }

        private StreamWriter writer;
        private List<string> tickBuffer = new List<string>();
        private const int FlushIntervalSeconds = 10;

        protected override void OnStart()
        {
            // Ensure the directory exists
            if (!Directory.Exists(FilePath))
            {
                Directory.CreateDirectory(FilePath);
            }

            // Decision: include a suffix to make it easy to confirm a new build is running.
            string fileName = Path.Combine(FilePath, $"{Symbol.Name}_ticks__{FileNameSuffix}.txt");
            writer = new StreamWriter(fileName, true);
            
            // Start the timer for periodic flushing to disk
            Timer.Start(FlushIntervalSeconds);
            
            Print("Started logging ticks for {0} to {1}", Symbol.Name, fileName);
        }

        protected override void OnTick()
        {
            // Capture Bid and Ask for each tick
            string logLine = $"{Server.Time:yyyy-MM-dd HH:mm:ss.fff}, Bid: {Symbol.Bid}, Ask: {Symbol.Ask}";
            if (IncludeSpread)
            {
                logLine += $", Spread: {Symbol.Spread}";
            }
            tickBuffer.Add(logLine);
        }

        protected override void OnTimer()
        {
            FlushBuffer();
        }

        protected override void OnStop()
        {
            FlushBuffer();
            if (writer != null)
            {
                writer.Close();
                writer.Dispose();
            }
        }

        private void FlushBuffer()
        {
            if (tickBuffer.Count > 0 && writer != null)
            {
                foreach (var line in tickBuffer)
                {
                    writer.WriteLine(line);
                }
                writer.Flush();
                tickBuffer.Clear();
            }
        }
    }
}
