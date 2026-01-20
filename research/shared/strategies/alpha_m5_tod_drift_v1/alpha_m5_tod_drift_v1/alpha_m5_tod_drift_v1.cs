using System;
using cAlgo.API;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class AlphaM5TodDriftV1 : Robot
    {
        [Parameter("Volume In Units", DefaultValue = 1, MinValue = 1)]
        public int VolumeInUnits { get; set; }

        [Parameter("Max Spread (pips)", DefaultValue = 9999.0, MinValue = 0.0)]
        public double MaxSpreadPips { get; set; }

        [Parameter("Direction", DefaultValue = "Buy")]
        public string Direction { get; set; }

        [Parameter("Bucket Start Minute (UTC)", DefaultValue = 0, MinValue = 0, MaxValue = 1439)]
        public int BucketStartMinuteUtc { get; set; }

        [Parameter("Bucket End Minute (UTC)", DefaultValue = 120, MinValue = 0, MaxValue = 1439)]
        public int BucketEndMinuteUtc { get; set; }

        [Parameter("Session Boundary Hour (UTC)", DefaultValue = 22, MinValue = 0, MaxValue = 23)]
        public int SessionBoundaryHourUtc { get; set; }

        [Parameter("Session Boundary Minute (UTC)", DefaultValue = 0, MinValue = 0, MaxValue = 59)]
        public int SessionBoundaryMinuteUtc { get; set; }

        [Parameter("No-Trade Minutes Before Boundary", DefaultValue = 10, MinValue = 0, MaxValue = 240)]
        public int NoTradeMinutesBeforeBoundary { get; set; }

        private const string Label = "alpha_m5_tod_drift_v1";

        private DateTime _sessionStartUtc = DateTime.MinValue;
        private bool _enteredThisBucket;
        private TradeType _dir;

        protected override void OnStart()
        {
            _dir = ParseDir(Direction);
            Print("{0} start | Symbol={1} | Time(UTC)={2:yyyy-MM-dd HH:mm:ss}", Label, SymbolName, Server.Time.ToUniversalTime());
            Print("Params | dir={0} bucketMin=[{1},{2}) boundary={3:00}:{4:00} noTradeMins={5}",
                _dir, BucketStartMinuteUtc, BucketEndMinuteUtc, SessionBoundaryHourUtc, SessionBoundaryMinuteUtc, NoTradeMinutesBeforeBoundary);
        }

        protected override void OnBar()
        {
            if (Symbol.Spread > MaxSpreadPips)
                return;

            var nowUtc = Server.Time.ToUniversalTime();
            var sessionStart = GetSessionStartUtc(nowUtc);
            var sessionEnd = sessionStart.AddDays(1);

            if (sessionStart != _sessionStartUtc)
            {
                _sessionStartUtc = sessionStart;
                _enteredThisBucket = false;
                Print("{0} new session | start={1:yyyy-MM-dd HH:mm} end={2:yyyy-MM-dd HH:mm}", Label, sessionStart, sessionEnd);
            }

            if (IsNearOrPastBoundary(nowUtc, sessionEnd))
            {
                FlattenAll("boundary");
                return;
            }

            var minute = nowUtc.Hour * 60 + nowUtc.Minute;
            var inBucket = IsInBucket(minute, BucketStartMinuteUtc, BucketEndMinuteUtc);

            var pos = Positions.Find(Label, SymbolName);
            if (!inBucket)
            {
                if (pos != null)
                {
                    ClosePosition(pos);
                    Print("{0} exit | reason=bucket_end", Label);
                }
                _enteredThisBucket = false;
                return;
            }

            if (pos != null)
                return;

            if (_enteredThisBucket)
                return;

            var res = ExecuteMarketOrder(_dir, SymbolName, VolumeInUnits, Label);
            if (res.IsSuccessful)
            {
                _enteredThisBucket = true;
                Print("{0} entry | dir={1} vol={2} minute={3}", Label, _dir, VolumeInUnits, minute);
            }
            else
            {
                Print("{0} entry_fail | dir={1} error={2}", Label, _dir, res.Error);
            }
        }

        private void FlattenAll(string reason)
        {
            foreach (var p in Positions.FindAll(Label, SymbolName))
            {
                ClosePosition(p);
            }
            Print("{0} flatten | reason={1}", Label, reason);
            _enteredThisBucket = false;
        }

        private bool IsNearOrPastBoundary(DateTime nowUtc, DateTime sessionEndUtc)
        {
            return nowUtc >= sessionEndUtc.AddMinutes(-NoTradeMinutesBeforeBoundary);
        }

        private DateTime GetSessionStartUtc(DateTime nowUtc)
        {
            var boundaryToday = new DateTime(nowUtc.Year, nowUtc.Month, nowUtc.Day, SessionBoundaryHourUtc, SessionBoundaryMinuteUtc, 0, DateTimeKind.Utc);
            return nowUtc >= boundaryToday ? boundaryToday : boundaryToday.AddDays(-1);
        }

        private static bool IsInBucket(int minuteOfDay, int startMinute, int endMinute)
        {
            // Supports wrap-around (e.g. 23:00 -> 01:00).
            if (startMinute == endMinute)
                return false;
            if (startMinute < endMinute)
                return minuteOfDay >= startMinute && minuteOfDay < endMinute;
            return minuteOfDay >= startMinute || minuteOfDay < endMinute;
        }

        private static TradeType ParseDir(string s)
        {
            var v = (s ?? "").Trim().ToLowerInvariant();
            if (v == "buy" || v == "long")
                return TradeType.Buy;
            if (v == "sell" || v == "short")
                return TradeType.Sell;
            return TradeType.Buy;
        }
    }
}

