using System;
using cAlgo.API;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class AlphaM5FailedBreakoutMrV1 : Robot
    {
        [Parameter("Volume In Units", DefaultValue = 1, MinValue = 1)]
        public int VolumeInUnits { get; set; }

        [Parameter("Max Spread (pips)", DefaultValue = 9999.0, MinValue = 0.0)]
        public double MaxSpreadPips { get; set; }

        [Parameter("Stop Loss (pips)", DefaultValue = 60.0, MinValue = 0.0)]
        public double StopLossPips { get; set; }

        [Parameter("Take Profit (pips)", DefaultValue = 0.0, MinValue = 0.0)]
        public double TakeProfitPips { get; set; }

        [Parameter("Hold Bars", DefaultValue = 4, MinValue = 1)]
        public int HoldBars { get; set; }

        [Parameter("Breakout Lookback Bars", DefaultValue = 48, MinValue = 10)]
        public int BreakoutLookbackBars { get; set; }

        [Parameter("Min Breakout (pips)", DefaultValue = 0.0, MinValue = 0.0)]
        public double MinBreakoutPips { get; set; }

        [Parameter("Max Trades Per Session", DefaultValue = 6, MinValue = 0)]
        public int MaxTradesPerSession { get; set; }

        [Parameter("Session Boundary Hour (UTC)", DefaultValue = 22, MinValue = 0, MaxValue = 23)]
        public int SessionBoundaryHourUtc { get; set; }

        [Parameter("Session Boundary Minute (UTC)", DefaultValue = 0, MinValue = 0, MaxValue = 59)]
        public int SessionBoundaryMinuteUtc { get; set; }

        [Parameter("No-Trade Minutes Before Boundary", DefaultValue = 10, MinValue = 0, MaxValue = 240)]
        public int NoTradeMinutesBeforeBoundary { get; set; }

        private const string Label = "alpha_m5_failed_breakout_mr_v1";

        private DateTime _sessionStartUtc = DateTime.MinValue;
        private int _tradesThisSession;
        private int _lastSignalBarIndex = -1;
        private int _entryBarIndex = -1;
        private bool _gateLoggedThisSession;

        protected override void OnStart()
        {
            Print("{0} start | Symbol={1} | Time(UTC)={2:yyyy-MM-dd HH:mm:ss}", Label, SymbolName, Server.Time.ToUniversalTime());
            Print("Params | lookback={0} minBO(pips)={1} holdBars={2} boundary={3:00}:{4:00} noTradeMins={5}",
                BreakoutLookbackBars, MinBreakoutPips, HoldBars, SessionBoundaryHourUtc, SessionBoundaryMinuteUtc, NoTradeMinutesBeforeBoundary);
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

            var i = Bars.Count - 2; // signal bar
            if (i <= 2)
                return;
            if (Bars.Count < BreakoutLookbackBars + 3)
                return;

            if (_lastSignalBarIndex == i)
                return;

            // Data Window Validity Gate: ensure the lookback range isn't degenerate.
            LogPriceWindowGateIfNeeded(i, BreakoutLookbackBars);
            if (!PriceWindowIsValid(i, BreakoutLookbackBars))
                return;

            var start = i - BreakoutLookbackBars;
            var end = i - 1;
            var priorHigh = MaxHigh(start, end);
            var priorLow = MinLow(start, end);

            var hi = Bars.HighPrices[i];
            var lo = Bars.LowPrices[i];
            var cl = Bars.ClosePrices[i];

            var minBo = MinBreakoutPips * Symbol.PipSize;
            var upBreak = hi - priorHigh;
            var dnBreak = priorLow - lo;

            var failedUp = (upBreak > minBo) && (cl < priorHigh);
            var failedDn = (dnBreak > minBo) && (cl > priorLow);
            if (!failedUp && !failedDn)
                return;

            _lastSignalBarIndex = i;
            var dir = failedUp ? TradeType.Sell : TradeType.Buy;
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
        private bool PriceWindowIsValid(int signalBarIndex, int lookback)
        {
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

                var delta = r - mean;
                mean += delta / n;
                var delta2 = r - mean;
                m2 += delta * delta2;
            }

            if (n < lookback * 0.95)
                return false;

            if (nonZero < (int)Math.Max(1.0, n * 0.50))
                return false;

            var varPop = m2 / Math.Max(1, n);
            if (varPop < Math.Pow(Symbol.TickSize, 2))
                return false;

            return true;
        }

        private void LogPriceWindowGateIfNeeded(int signalBarIndex, int lookback)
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

        private double MaxHigh(int start, int end)
        {
            var m = double.MinValue;
            for (var j = start; j <= end; j++)
            {
                var v = Bars.HighPrices[j];
                if (v > m) m = v;
            }
            return m;
        }

        private double MinLow(int start, int end)
        {
            var m = double.MaxValue;
            for (var j = start; j <= end; j++)
            {
                var v = Bars.LowPrices[j];
                if (v < m) m = v;
            }
            return m;
        }
    }
}

