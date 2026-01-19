using cAlgo.API;
using cAlgo.API.Indicators;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class SmaCrossoverV1 : Robot
    {
        [Parameter("Fast Period", DefaultValue = 5, MinValue = 1)]
        public int FastPeriod { get; set; }

        [Parameter("Slow Period", DefaultValue = 20, MinValue = 2)]
        public int SlowPeriod { get; set; }

        [Parameter("Volume In Units", DefaultValue = 1, MinValue = 1)]
        public int VolumeInUnits { get; set; }

        [Parameter("Max Spread (pips)", DefaultValue = 9999.0, MinValue = 0.0)]
        public double MaxSpreadPips { get; set; }

        [Parameter("Min Bars Between Trades", DefaultValue = 5, MinValue = 0)]
        public int MinBarsBetweenTrades { get; set; }

        private const string Label = "sma_crossover_v1";
        private MovingAverage _fast;
        private MovingAverage _slow;
        private int _lastTradeBarIndex = -1;

        protected override void OnStart()
        {
            if (SlowPeriod <= FastPeriod)
            {
                // Decision: enforce a sensible configuration to avoid ambiguous crossover behavior.
                Stop();
                return;
            }

            _fast = Indicators.MovingAverage(Bars.ClosePrices, FastPeriod, MovingAverageType.Simple);
            _slow = Indicators.MovingAverage(Bars.ClosePrices, SlowPeriod, MovingAverageType.Simple);
        }

        protected override void OnBar()
        {
            if (Bars.Count < SlowPeriod + 2)
                return;

            if (Symbol.Spread > MaxSpreadPips)
                return;

            var i = Bars.Count - 1;

            var fastPrev = _fast.Result[i - 1];
            var fastNow = _fast.Result[i];
            var slowPrev = _slow.Result[i - 1];
            var slowNow = _slow.Result[i];

            var crossUp = fastPrev <= slowPrev && fastNow > slowNow;
            var crossDown = fastPrev >= slowPrev && fastNow < slowNow;

            if (crossUp)
            {
                ClosePositions(TradeType.Sell);
                EnsurePosition(TradeType.Buy, i);
            }
            else if (crossDown)
            {
                ClosePositions(TradeType.Buy);
                EnsurePosition(TradeType.Sell, i);
            }
        }

        private void EnsurePosition(TradeType direction, int barIndex)
        {
            if (MinBarsBetweenTrades > 0 && _lastTradeBarIndex >= 0)
            {
                if (barIndex - _lastTradeBarIndex < MinBarsBetweenTrades)
                    return;
            }

            var existing = Positions.Find(Label, SymbolName, direction);
            if (existing != null)
                return;

            ExecuteMarketOrder(direction, SymbolName, VolumeInUnits, Label);
            _lastTradeBarIndex = barIndex;
        }

        private void ClosePositions(TradeType direction)
        {
            foreach (var p in Positions.FindAll(Label, SymbolName, direction))
            {
                ClosePosition(p);
            }
        }
    }
}


