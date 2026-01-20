using System;
using cAlgo.API;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class BaselineNaiveMomentumM5V1 : Robot
    {
        [Parameter("Volume In Units", DefaultValue = 1, MinValue = 1)]
        public int VolumeInUnits { get; set; }

        [Parameter("Max Spread (pips)", DefaultValue = 9999.0, MinValue = 0.0)]
        public double MaxSpreadPips { get; set; }

        [Parameter("Hold Bars", DefaultValue = 3, MinValue = 1)]
        public int HoldBars { get; set; }

        [Parameter("Decision Every N Bars", DefaultValue = 1, MinValue = 1)]
        public int DecisionEveryNBars { get; set; }

        [Parameter("Session Boundary Hour (UTC)", DefaultValue = 22, MinValue = 0, MaxValue = 23)]
        public int SessionBoundaryHourUtc { get; set; }

        [Parameter("Session Boundary Minute (UTC)", DefaultValue = 0, MinValue = 0, MaxValue = 59)]
        public int SessionBoundaryMinuteUtc { get; set; }

        [Parameter("No-Trade Minutes Before Boundary", DefaultValue = 10, MinValue = 0, MaxValue = 240)]
        public int NoTradeMinutesBeforeBoundary { get; set; }

        private const string Label = "baseline_naive_momentum_m5_v1";

        private DateTime _sessionStartUtc = DateTime.MinValue;
        private int _entryBarIndex = -1;

        protected override void OnStart()
        {
            Print("{0} start | Symbol={1}", Label, SymbolName);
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

            var i = Bars.Count - 2; // last fully-formed bar
            if (i <= 0)
                return;

            if (DecisionEveryNBars > 1 && ((i % DecisionEveryNBars) != 0))
                return;

            var dir = Bars.ClosePrices[i] >= Bars.OpenPrices[i] ? TradeType.Buy : TradeType.Sell;
            var res = ExecuteMarketOrder(dir, SymbolName, VolumeInUnits, Label);
            if (res.IsSuccessful)
            {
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
    }
}

