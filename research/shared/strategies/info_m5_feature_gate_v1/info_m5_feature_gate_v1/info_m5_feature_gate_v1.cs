using System;
using cAlgo.API;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class InfoM5FeatureGateV1 : Robot
    {
        [Parameter("Feature", DefaultValue = "mom_20")]
        public string Feature { get; set; }

        [Parameter("Hold Bars", DefaultValue = 6, MinValue = 1)]
        public int HoldBars { get; set; }

        [Parameter("Volume In Units", DefaultValue = 1, MinValue = 1)]
        public int VolumeInUnits { get; set; }

        [Parameter("Long Threshold", DefaultValue = 0.0)]
        public double LongThreshold { get; set; }

        [Parameter("Short Threshold", DefaultValue = 0.0)]
        public double ShortThreshold { get; set; }

        [Parameter("Max Spread (pips)", DefaultValue = 9999.0, MinValue = 0.0)]
        public double MaxSpreadPips { get; set; }

        [Parameter("Session Boundary Hour (UTC)", DefaultValue = 22, MinValue = 0, MaxValue = 23)]
        public int SessionBoundaryHourUtc { get; set; }

        [Parameter("Session Boundary Minute (UTC)", DefaultValue = 0, MinValue = 0, MaxValue = 59)]
        public int SessionBoundaryMinuteUtc { get; set; }

        [Parameter("No-Trade Minutes Before Boundary", DefaultValue = 10, MinValue = 0, MaxValue = 240)]
        public int NoTradeMinutesBeforeBoundary { get; set; }

        private const string Label = "info_m5_feature_gate_v1";
        private DateTime _sessionStartUtc = DateTime.MinValue;
        private int _entryBarIndex = -1;

        protected override void OnStart()
        {
            Print("{0} start | Symbol={1} | Feature={2}", Label, SymbolName, Feature);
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
                Print("{0} new session | start={1:yyyy-MM-dd HH:mm} end={2:yyyy-MM-dd HH:mm}", Label, sessionStart, sessionEnd);
            }

            if (IsNearOrPastBoundary(nowUtc, sessionEnd))
            {
                FlattenAll("boundary");
                return;
            }

            var pos = Positions.Find(Label, SymbolName);
            if (pos != null)
            {
                if (_entryBarIndex >= 0)
                {
                    var barsSince = (Bars.Count - 1) - _entryBarIndex;
                    if (barsSince >= HoldBars)
                    {
                        ClosePosition(pos);
                        Print("{0} exit | reason=hold_bars | barsSince={1}", Label, barsSince);
                        _entryBarIndex = -1;
                    }
                }
                return;
            }

            // Last fully formed bar index.
            var i = Bars.Count - 2;
            if (i <= 0)
                return;

            var signal = ComputeSignal(i);
            if (double.IsNaN(signal) || double.IsInfinity(signal))
                return;

            TradeType? dir = null;
            if (signal >= LongThreshold)
                dir = TradeType.Buy;
            else if (signal <= ShortThreshold)
                dir = TradeType.Sell;
            else
                return;

            var res = ExecuteMarketOrder(dir.Value, SymbolName, VolumeInUnits, Label);
            if (res.IsSuccessful)
            {
                _entryBarIndex = Bars.Count - 1;
                Print("{0} entry | feat={1} sig={2:F6} dir={3} vol={4} barIndex={5}", Label, Feature, signal, dir, VolumeInUnits, _entryBarIndex);
            }
            else
            {
                Print("{0} entry_fail | feat={1} sig={2:F6} dir={3} error={4}", Label, Feature, signal, dir, res.Error);
            }
        }

        private double ComputeSignal(int i)
        {
            var f = (Feature ?? "").Trim().ToLowerInvariant();

            // logret_12: ln(close_t / close_{t-12})
            if (f == "logret_12")
            {
                if (i < 12) return double.NaN;
                var c = Bars.ClosePrices[i];
                var c0 = Bars.ClosePrices[i - 12];
                if (c0 <= 0) return double.NaN;
                return Math.Log(c / c0);
            }

            // mom_20: close_t / close_{t-20} - 1
            if (f == "mom_20")
            {
                if (i < 20) return double.NaN;
                var c = Bars.ClosePrices[i];
                var c0 = Bars.ClosePrices[i - 20];
                if (c0 == 0) return double.NaN;
                return (c / c0) - 1.0;
            }

            // roll_high_50_dist_atr14: (close - rolling_max(high,50)) / atr14
            if (f == "roll_high_50_dist_atr14")
            {
                if (i < 50 || i < 14) return double.NaN;

                var rollHigh = double.MinValue;
                for (var k = i - 49; k <= i; k++)
                {
                    var hv = Bars.HighPrices[k];
                    if (hv > rollHigh) rollHigh = hv;
                }

                var atr = Atr14(i);
                if (atr <= 0) return double.NaN;

                var c = Bars.ClosePrices[i];
                return (c - rollHigh) / atr;
            }

            // Unknown feature => no trade.
            return double.NaN;
        }

        private double Atr14(int i)
        {
            // Simple ATR(14) over last 14 completed bars ending at i.
            if (i < 14) return double.NaN;
            double sum = 0.0;
            for (var k = i - 13; k <= i; k++)
            {
                var h = Bars.HighPrices[k];
                var l = Bars.LowPrices[k];
                var prevClose = Bars.ClosePrices[k - 1];
                var tr = Math.Max(h - l, Math.Max(Math.Abs(h - prevClose), Math.Abs(l - prevClose)));
                sum += tr;
            }
            return sum / 14.0;
        }

        private void FlattenAll(string reason)
        {
            foreach (var p in Positions.FindAll(Label, SymbolName))
            {
                ClosePosition(p);
            }
            if (_entryBarIndex != -1)
            {
                Print("{0} flatten | reason={1}", Label, reason);
                _entryBarIndex = -1;
            }
        }

        private bool IsNearOrPastBoundary(DateTime nowUtc, DateTime sessionEndUtc)
        {
            return nowUtc >= sessionEndUtc.AddMinutes(-NoTradeMinutesBeforeBoundary);
        }

        private DateTime GetSessionStartUtc(DateTime nowUtc)
        {
            var boundaryToday = new DateTime(
                nowUtc.Year,
                nowUtc.Month,
                nowUtc.Day,
                SessionBoundaryHourUtc,
                SessionBoundaryMinuteUtc,
                0,
                DateTimeKind.Utc
            );
            return nowUtc >= boundaryToday ? boundaryToday : boundaryToday.AddDays(-1);
        }
    }
}

