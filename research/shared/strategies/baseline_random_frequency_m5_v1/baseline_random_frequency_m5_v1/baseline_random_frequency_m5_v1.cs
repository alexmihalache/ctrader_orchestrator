using System;
using cAlgo.API;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class BaselineRandomFrequencyM5V1 : Robot
    {
        [Parameter("Seed", DefaultValue = 1, MinValue = 0)]
        public int Seed { get; set; }

        [Parameter("Trade Prob Per Bar", DefaultValue = 0.05, MinValue = 0.0, MaxValue = 1.0)]
        public double TradeProbPerBar { get; set; }

        [Parameter("Hold Bars", DefaultValue = 3, MinValue = 1)]
        public int HoldBars { get; set; }

        [Parameter("Volume In Units", DefaultValue = 1, MinValue = 1)]
        public int VolumeInUnits { get; set; }

        [Parameter("Max Spread (pips)", DefaultValue = 9999.0, MinValue = 0.0)]
        public double MaxSpreadPips { get; set; }

        [Parameter("Max Trades Per Session", DefaultValue = 9999, MinValue = 0)]
        public int MaxTradesPerSession { get; set; }

        [Parameter("Session Boundary Hour (UTC)", DefaultValue = 22, MinValue = 0, MaxValue = 23)]
        public int SessionBoundaryHourUtc { get; set; }

        [Parameter("Session Boundary Minute (UTC)", DefaultValue = 0, MinValue = 0, MaxValue = 59)]
        public int SessionBoundaryMinuteUtc { get; set; }

        [Parameter("No-Trade Minutes Before Boundary", DefaultValue = 10, MinValue = 0, MaxValue = 240)]
        public int NoTradeMinutesBeforeBoundary { get; set; }

        private const string Label = "baseline_random_frequency_m5_v1";

        private Random _rng = new Random(1);
        private DateTime _sessionStartUtc = DateTime.MinValue;
        private int _tradesThisSession;
        private int _entryBarIndex = -1;

        protected override void OnStart()
        {
            _rng = new Random(Seed);
            Print("{0} start | Symbol={1} | Seed={2} | p={3}", Label, SymbolName, Seed, TradeProbPerBar);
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

            if (_rng.NextDouble() >= TradeProbPerBar)
                return;

            var dir = _rng.Next(2) == 0 ? TradeType.Buy : TradeType.Sell;
            var res = ExecuteMarketOrder(dir, SymbolName, VolumeInUnits, Label);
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
    }
}

