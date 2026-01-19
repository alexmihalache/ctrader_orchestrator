using cAlgo.API;
using cAlgo.API.Indicators;
using System;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class TsmomV1 : Robot
    {
        [Parameter("Lookback Bars", DefaultValue = 60, MinValue = 2)]
        public int LookbackBars { get; set; }

        [Parameter("Signal Threshold (%)", DefaultValue = 0.0, MinValue = 0.0)]
        public double SignalThresholdPct { get; set; }

        [Parameter("Allow Long", DefaultValue = true)]
        public bool AllowLong { get; set; }

        [Parameter("Allow Short", DefaultValue = true)]
        public bool AllowShort { get; set; }

        [Parameter("Risk Per Trade (%)", DefaultValue = 1.0, MinValue = 0.0)]
        public double RiskPerTradePct { get; set; }

        [Parameter("ATR Period", DefaultValue = 14, MinValue = 1)]
        public int AtrPeriod { get; set; }

        [Parameter("Stop ATR Mult", DefaultValue = 2.5, MinValue = 0.1)]
        public double StopAtrMult { get; set; }

        [Parameter("TakeProfit ATR Mult", DefaultValue = 5.0, MinValue = 0.0)]
        public double TakeProfitAtrMult { get; set; }

        [Parameter("Use Trailing Stop", DefaultValue = true)]
        public bool UseTrailingStop { get; set; }

        [Parameter("Trail ATR Mult", DefaultValue = 3.0, MinValue = 0.1)]
        public double TrailAtrMult { get; set; }

        [Parameter("Max Holding Bars (0=off)", DefaultValue = 0, MinValue = 0)]
        public int MaxHoldingBars { get; set; }

        [Parameter("Close On Neutral", DefaultValue = false)]
        public bool CloseOnNeutral { get; set; }

        [Parameter("Max Spread (pips)", DefaultValue = 9999.0, MinValue = 0.0)]
        public double MaxSpreadPips { get; set; }

        [Parameter("Min Bars Between Entries", DefaultValue = 1, MinValue = 0)]
        public int MinBarsBetweenEntries { get; set; }

        [Parameter("Max Volume In Units (0=off)", DefaultValue = 0, MinValue = 0)]
        public int MaxVolumeInUnits { get; set; }

        private const string Label = "tsmom_v1";
        private AverageTrueRange _atr;
        private int _lastEntryBarIndex = -1;

        protected override void OnStart()
        {
            if (!AllowLong && !AllowShort)
            {
                // Decision: if both directions are disabled, do not run to avoid a misleading "no trades" backtest.
                Stop();
                return;
            }

            if (Symbol.PipSize <= 0.0)
            {
                // Decision: risk sizing and SL/TP conversion needs a valid pip size; stop early if the symbol is misconfigured.
                Stop();
                return;
            }

            _atr = Indicators.AverageTrueRange(AtrPeriod, MovingAverageType.Exponential);
        }

        protected override void OnBar()
        {
            var i = Bars.Count - 1;
            if (i <= Math.Max(LookbackBars, AtrPeriod) + 2)
                return;

            if (Symbol.Spread > MaxSpreadPips)
                return;

            if (MaxHoldingBars > 0)
                EnforceMaxHolding(i);

            if (UseTrailingStop)
                UpdateTrailingStops(i);

            var signal = ComputeSignal(i);
            ApplySignal(signal, i);
        }

        private int ComputeSignal(int barIndex)
        {
            var thenIndex = barIndex - LookbackBars;
            if (thenIndex < 0)
                return 0;

            var closeNow = Bars.ClosePrices[barIndex];
            var closeThen = Bars.ClosePrices[thenIndex];
            if (closeThen <= 0.0)
                return 0;

            var ret = (closeNow / closeThen) - 1.0;
            var retPctAbs = Math.Abs(ret) * 100.0;

            if (retPctAbs < SignalThresholdPct)
                return 0;

            if (ret > 0.0)
                return AllowLong ? 1 : 0;

            if (ret < 0.0)
                return AllowShort ? -1 : 0;

            return 0;
        }

        private void ApplySignal(int signal, int barIndex)
        {
            if (signal == 0)
            {
                if (CloseOnNeutral)
                    CloseAll();
                return;
            }

            if (MinBarsBetweenEntries > 0 && _lastEntryBarIndex >= 0)
            {
                if (barIndex - _lastEntryBarIndex < MinBarsBetweenEntries)
                    return;
            }

            var target = signal > 0 ? TradeType.Buy : TradeType.Sell;
            var opposite = signal > 0 ? TradeType.Sell : TradeType.Buy;

            ClosePositions(opposite);

            // If we already have the target position, do nothing (risk controls are updated via trailing stop).
            var existing = Positions.Find(Label, SymbolName, target);
            if (existing != null)
                return;

            var atrPips = _atr.Result[barIndex] / Symbol.PipSize;
            if (atrPips <= 0.0)
                return;

            var stopLossPips = atrPips * StopAtrMult;
            if (stopLossPips <= 0.0)
                return;

            double? takeProfitPips = null;
            if (TakeProfitAtrMult > 0.0)
            {
                var tp = atrPips * TakeProfitAtrMult;
                if (tp > 0.0)
                    takeProfitPips = tp;
            }

            var volume = ComputeVolumeInUnits(stopLossPips);
            if (volume <= 0)
                return;

            ExecuteMarketOrder(target, SymbolName, volume, Label, stopLossPips, takeProfitPips);
            _lastEntryBarIndex = barIndex;
        }

        private double ComputeVolumeInUnits(double stopLossPips)
        {
            if (RiskPerTradePct <= 0.0)
                return Symbol.VolumeInUnitsMin;

            if (stopLossPips <= 0.0)
                return Symbol.VolumeInUnitsMin;

            var riskAmount = Account.Balance * (RiskPerTradePct / 100.0);

            // Decision: per cTrader docs, Symbol.PipValue is the monetary value of one pip (used directly in sizing examples).
            // Volume here is volume-in-units (cTrader standard), so we treat PipValue as "pip value per unit".
            var pipValuePerUnit = Symbol.PipValue;
            if (pipValuePerUnit <= 0.0)
                return Symbol.VolumeInUnitsMin;

            var riskPerUnit = stopLossPips * pipValuePerUnit;
            if (riskPerUnit <= 0.0)
                return Symbol.VolumeInUnitsMin;

            var raw = Math.Floor(riskAmount / riskPerUnit);
            if (raw < Symbol.VolumeInUnitsMin)
                raw = Symbol.VolumeInUnitsMin;

            // Decision: round down to avoid oversizing from rounding.
            var normalized = Symbol.NormalizeVolumeInUnits(raw, RoundingMode.Down);

            // Always respect broker max volume.
            if (normalized > Symbol.VolumeInUnitsMax)
                normalized = Symbol.VolumeInUnitsMax;

            if (MaxVolumeInUnits > 0 && normalized > (double)MaxVolumeInUnits)
                normalized = (double)MaxVolumeInUnits;

            if (normalized < Symbol.VolumeInUnitsMin)
                normalized = Symbol.VolumeInUnitsMin;

            return normalized;
        }

        private void UpdateTrailingStops(int barIndex)
        {
            var atrPrice = _atr.Result[barIndex];
            if (atrPrice <= 0.0)
                return;

            var trailDist = atrPrice * TrailAtrMult;
            if (trailDist <= 0.0)
                return;

            var close = Bars.ClosePrices[barIndex];

            foreach (var p in Positions.FindAll(Label, SymbolName))
            {
                double? newStop = null;
                if (p.TradeType == TradeType.Buy)
                {
                    newStop = NormalizeStopPrice(TradeType.Buy, close - trailDist);
                    if (p.StopLoss != null && newStop <= p.StopLoss)
                        continue;
                }
                else
                {
                    newStop = NormalizeStopPrice(TradeType.Sell, close + trailDist);
                    if (p.StopLoss != null && newStop >= p.StopLoss)
                        continue;
                }

                ModifyPosition(p, newStop, p.TakeProfit, ProtectionType.Absolute, false);
            }
        }

        private double NormalizeStopPrice(TradeType tradeType, double price)
        {
            // Decision: cTrader's API surface differs by version; implement tick rounding explicitly instead of relying on Symbol.NormalizePrice.
            var step = Symbol.TickSize > 0.0 ? Symbol.TickSize : Symbol.PipSize;
            if (step <= 0.0)
                return price;

            var q = price / step;
            var rounded = tradeType == TradeType.Buy ? Math.Floor(q) : Math.Ceiling(q);
            return rounded * step;
        }

        private void EnforceMaxHolding(int barIndex)
        {
            foreach (var p in Positions.FindAll(Label, SymbolName))
            {
                var entryIdx = Bars.OpenTimes.GetIndexByTime(p.EntryTime);
                if (entryIdx < 0)
                    continue;

                if (barIndex - entryIdx >= MaxHoldingBars)
                    ClosePosition(p);
            }
        }

        private void CloseAll()
        {
            foreach (var p in Positions.FindAll(Label, SymbolName))
            {
                ClosePosition(p);
            }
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


