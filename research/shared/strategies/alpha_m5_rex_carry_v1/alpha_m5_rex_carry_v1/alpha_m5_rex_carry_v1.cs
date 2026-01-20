using System;
using cAlgo.API;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class AlphaM5RexCarryV1 : Robot
    {
        [Parameter("Volume In Units", DefaultValue = 1, MinValue = 1)]
        public int VolumeInUnits { get; set; }

        [Parameter("Max Spread (pips)", DefaultValue = 9999.0, MinValue = 0.0)]
        public double MaxSpreadPips { get; set; }

        [Parameter("Stop Loss (pips)", DefaultValue = 50.0, MinValue = 0.0)]
        public double StopLossPips { get; set; }

        [Parameter("Take Profit (pips)", DefaultValue = 0.0, MinValue = 0.0)]
        public double TakeProfitPips { get; set; }

        [Parameter("Hold Bars", DefaultValue = 3, MinValue = 1)]
        public int HoldBars { get; set; }

        [Parameter("Range Lookback Bars", DefaultValue = 96, MinValue = 10)]
        public int RangeLookbackBars { get; set; }

        [Parameter("Expansion Multiple", DefaultValue = 2.0, MinValue = 1.0)]
        public double ExpansionMultiple { get; set; }

        [Parameter("CLV Extreme Threshold (0..1)", DefaultValue = 0.8, MinValue = 0.5, MaxValue = 1.0)]
        public double ClvExtremeThreshold { get; set; }

        [Parameter("Max Trades Per Session", DefaultValue = 6, MinValue = 0)]
        public int MaxTradesPerSession { get; set; }

        [Parameter("Session Boundary Hour (UTC)", DefaultValue = 22, MinValue = 0, MaxValue = 23)]
        public int SessionBoundaryHourUtc { get; set; }

        [Parameter("Session Boundary Minute (UTC)", DefaultValue = 0, MinValue = 0, MaxValue = 59)]
        public int SessionBoundaryMinuteUtc { get; set; }

        [Parameter("No-Trade Minutes Before Boundary", DefaultValue = 10, MinValue = 0, MaxValue = 240)]
        public int NoTradeMinutesBeforeBoundary { get; set; }

        private const string Label = "alpha_m5_rex_carry_v1";

        private DateTime _sessionStartUtc = DateTime.MinValue;
        private int _tradesThisSession;
        private int _lastSignalBarIndex = -1;
        private int _entryBarIndex = -1;
        private bool _gateLoggedThisSession;

        protected override void OnStart()
        {
            Print("{0} start | Symbol={1} | Time(UTC)={2:yyyy-MM-dd HH:mm:ss}", Label, SymbolName, Server.Time.ToUniversalTime());
            Print("Params | lookback={0} mult={1} clvThr={2} holdBars={3} boundary={4:00}:{5:00} noTradeMins={6}",
                RangeLookbackBars, ExpansionMultiple, ClvExtremeThreshold, HoldBars, SessionBoundaryHourUtc, SessionBoundaryMinuteUtc, NoTradeMinutesBeforeBoundary);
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
                _tradesThisSession = 0;
                _lastSignalBarIndex = -1;
                _gateLoggedThisSession = false;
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

            if (MaxTradesPerSession > 0 && _tradesThisSession >= MaxTradesPerSession)
                return;

            // Use the last fully-formed bar as the signal bar.
            var i = Bars.Count - 2;
            if (i <= 1)
                return;
            if (Bars.Count < RangeLookbackBars + 3)
                return;

            if (_lastSignalBarIndex == i)
                return;

            LogRangeWindowGateIfNeeded(i, RangeLookbackBars);
            if (!RangeWindowIsValid(i, RangeLookbackBars))
                return;

            var typical = MedianRange(i, RangeLookbackBars);
            if (typical <= 0.0)
                return;

            var hi = Bars.HighPrices[i];
            var lo = Bars.LowPrices[i];
            var cl = Bars.ClosePrices[i];
            var rng = hi - lo;
            if (rng <= 0.0)
                return;

            var clv = (cl - lo) / rng; // 0..1
            var isBullExtreme = clv >= ClvExtremeThreshold;
            var isBearExtreme = clv <= (1.0 - ClvExtremeThreshold);
            var isExpansion = rng >= ExpansionMultiple * typical;
            if (!isExpansion || (!isBullExtreme && !isBearExtreme))
                return;

            var dir = isBullExtreme ? TradeType.Buy : TradeType.Sell;
            _lastSignalBarIndex = i;

            Execute(dir);
        }

        private void Execute(TradeType dir)
        {
            var sl = StopLossPips > 0.0 ? (double?)StopLossPips : null;
            var tp = TakeProfitPips > 0.0 ? (double?)TakeProfitPips : null;
            var res = ExecuteMarketOrder(dir, SymbolName, VolumeInUnits, Label, sl, tp);
            if (res.IsSuccessful)
            {
                _tradesThisSession += 1;
                _entryBarIndex = Bars.Count - 1;
                Print("{0} entry | dir={1} vol={2} barIndex={3}", Label, dir, VolumeInUnits, _entryBarIndex);
            }
            else
            {
                Print("{0} entry_fail | dir={1} error={2}", Label, dir, res.Error);
            }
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
            var boundaryToday = new DateTime(nowUtc.Year, nowUtc.Month, nowUtc.Day, SessionBoundaryHourUtc, SessionBoundaryMinuteUtc, 0, DateTimeKind.Utc);
            return nowUtc >= boundaryToday ? boundaryToday : boundaryToday.AddDays(-1);
        }

        // ---- Data Window Validity Gate (lightweight) ----
        private bool RangeWindowIsValid(int signalBarIndex, int lookback)
        {
            // Window: [signalBarIndex-lookback, signalBarIndex-1]
            var start = signalBarIndex - lookback;
            var end = signalBarIndex - 1;
            if (start < 0 || end <= start)
                return false;

            var n = 0;
            var nonZero = 0;
            double mean = 0.0;
            double m2 = 0.0;

            for (var j = start; j <= end; j++)
            {
                var r = Bars.HighPrices[j] - Bars.LowPrices[j];
                if (double.IsNaN(r) || double.IsInfinity(r))
                    continue;
                n += 1;
                if (r > Symbol.TickSize * 0.5)
                    nonZero += 1;

                // Welford variance
                var delta = r - mean;
                mean += delta / n;
                var delta2 = r - mean;
                m2 += delta * delta2;
            }

            if (n < lookback * 0.95)
                return false; // presence gate

            if (nonZero < (int)Math.Max(1.0, n * 0.50))
                return false; // non-degeneracy: too many zero/near-zero ranges

            var varPop = m2 / Math.Max(1, n);
            if (varPop < Math.Pow(Symbol.TickSize, 2))
                return false; // non-degeneracy: nearly constant

            return true;
        }

        private void LogRangeWindowGateIfNeeded(int signalBarIndex, int lookback)
        {
            if (_gateLoggedThisSession)
                return;

            var start = signalBarIndex - lookback;
            var end = signalBarIndex - 1;
            if (start < 0 || end <= start)
                return;

            var n = 0;
            var nonZero = 0;
            double mean = 0.0;
            double m2 = 0.0;

            for (var j = start; j <= end; j++)
            {
                var r = Bars.HighPrices[j] - Bars.LowPrices[j];
                if (double.IsNaN(r) || double.IsInfinity(r))
                    continue;
                n += 1;
                if (r > Symbol.TickSize * 0.5)
                    nonZero += 1;
                var delta = r - mean;
                mean += delta / n;
                var delta2 = r - mean;
                m2 += delta * delta2;
            }

            var nonZeroFrac = n > 0 ? ((double)nonZero / n) : 0.0;
            var varPop = n > 0 ? (m2 / n) : 0.0;
            var tMin = Bars.OpenTimes[start].ToUniversalTime();
            var tMax = Bars.OpenTimes[end].ToUniversalTime();
            Print("{0} gate_window | lookback={1} n={2} nonZeroFrac={3:F3} var={4:G} tMin={5:yyyy-MM-dd HH:mm} tMax={6:yyyy-MM-dd HH:mm} expectedIntervalMin=5",
                Label, lookback, n, nonZeroFrac, varPop, tMin, tMax);
            _gateLoggedThisSession = true;
        }

        private double MedianRange(int signalBarIndex, int lookback)
        {
            var start = signalBarIndex - lookback;
            var end = signalBarIndex - 1;
            var n = end - start + 1;
            if (n <= 0)
                return 0.0;

            var arr = new double[n];
            var k = 0;
            for (var j = start; j <= end; j++)
            {
                arr[k++] = Bars.HighPrices[j] - Bars.LowPrices[j];
            }

            Array.Sort(arr);
            if (arr.Length % 2 == 1)
                return arr[arr.Length / 2];
            return 0.5 * (arr[(arr.Length / 2) - 1] + arr[arr.Length / 2]);
        }
    }
}

