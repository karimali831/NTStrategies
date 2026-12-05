using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using NinjaTrader.Cbi;

namespace NinjaTrader.NinjaScript.Strategies
{
    internal interface INinjexOvernightEdgeResearchSink : IDisposable
    {
        string OutputPath { get; }
        void Write(NinjexOvernightEdgeResearchRow row);
    }

    internal sealed class NinjexOvernightEdgeNullResearchSink : INinjexOvernightEdgeResearchSink
    {
        public string OutputPath { get { return string.Empty; } }
        public void Write(NinjexOvernightEdgeResearchRow row) { }
        public void Dispose() { }
    }

    internal sealed class NinjexOvernightEdgeCsvResearchSink : INinjexOvernightEdgeResearchSink
    {
        private readonly object syncRoot = new object();
        private readonly StreamWriter writer;

        public NinjexOvernightEdgeCsvResearchSink(string outputPath)
        {
            OutputPath = outputPath ?? string.Empty;
            writer = new StreamWriter(OutputPath, false);
            writer.AutoFlush = true;
            writer.WriteLine(NinjexOvernightEdgeResearchRow.CsvHeader);
        }

        public string OutputPath { get; private set; }

        public void Write(NinjexOvernightEdgeResearchRow row)
        {
            if (row == null)
                return;

            lock (syncRoot)
            {
                writer.WriteLine(row.ToCsv());
            }
        }

        public void Dispose()
        {
            lock (syncRoot)
            {
                writer.Dispose();
            }
        }
    }

    internal sealed class NinjexOvernightEdgeResearchRow
    {
        public const string CsvHeader =
            "EventType,EventTime,TradingDate,Instrument,StrategyVersion,PortfolioMode," +
            "Model,Signal,Direction,RawTrigger,Qualified,SelectedByPriority,PortfolioEligible,PortfolioBlockReason," +
            "CandidateOccurrenceToday,ModelTradeOccurrenceToday,QualifiedCountSameTimestamp," +
            "SignalOpen,SignalHigh,SignalLow,SignalClose,PreviousClose,SignalRangeTicks,SignalBodyTicks,BreakDepthTicks," +
            "MinutesFromOpen,ATR5Ticks,EMA5Fast,EMA5Slow,EMA5FastDistanceTicks,EMA5SlowDistanceTicks,EMA5FastSlopeTicks,EMA5SlowSlopeTicks," +
            "OvernightHigh,OvernightLow,OvernightWidthTicks,PremarketHigh,PremarketLow,PremarketWidthTicks,PriorDayClose,RthOpen," +
            "TimeFilterOk,ATRFilterOk,RangeFilterOk,OvernightWidthFilterOk,PremarketWidthFilterOk,EMAFilterOk," +
            "TradesToday,WinnersToday,LossesToday,DayGross,EntryPrice,ExitPrice,TradeGross,ExitName," +
            "RunId,Context5mBarEndET,SignalBarEndET,EntryExecutionTimeET,ProcessingState," +
            "PmhSweepTicks,PmhUpperWickTicks,OpeningGapTicks," +
            "ReviewTradeId,SubmissionTimeET,ObservedSubmitPrice,PlannedStopTicks,PlannedTargetTicks,AbsoluteStopPrice,AbsoluteTargetPrice,EntryFilledQuantity," +
            "ObservedMfeTicks,ObservedMaeTicks,ObservedMfeUSD,ObservedMaeUSD,ExcursionTickCount,ExcursionQuality,BreakEvenPath";

        public string EventType;
        public DateTime EventTime;
        public DateTime TradingDate;
        public string Instrument;
        public string StrategyVersion;
        public string PortfolioMode;
        public string Model;
        public string Signal;
        public string Direction;
        public bool? RawTrigger;
        public bool? Qualified;
        public bool? SelectedByPriority;
        public bool? PortfolioEligible;
        public string PortfolioBlockReason;
        public int CandidateOccurrenceToday = -1;
        public int ModelTradeOccurrenceToday = -1;
        public int QualifiedCountSameTimestamp = -1;
        public double SignalOpen = double.NaN;
        public double SignalHigh = double.NaN;
        public double SignalLow = double.NaN;
        public double SignalClose = double.NaN;
        public double PreviousClose = double.NaN;
        public double SignalRangeTicks = double.NaN;
        public double SignalBodyTicks = double.NaN;
        public double BreakDepthTicks = double.NaN;
        public int MinutesFromOpen = int.MinValue;
        public double Atr5Ticks = double.NaN;
        public double Ema5Fast = double.NaN;
        public double Ema5Slow = double.NaN;
        public double Ema5FastDistanceTicks = double.NaN;
        public double Ema5SlowDistanceTicks = double.NaN;
        public double Ema5FastSlopeTicks = double.NaN;
        public double Ema5SlowSlopeTicks = double.NaN;
        public double OvernightHigh = double.NaN;
        public double OvernightLow = double.NaN;
        public double OvernightWidthTicks = double.NaN;
        public double PremarketHigh = double.NaN;
        public double PremarketLow = double.NaN;
        public double PremarketWidthTicks = double.NaN;
        public double PriorDayClose = double.NaN;
        public double RthOpen = double.NaN;
        public bool? TimeFilterOk;
        public bool? AtrFilterOk;
        public bool? RangeFilterOk;
        public bool? OvernightWidthFilterOk;
        public bool? PremarketWidthFilterOk;
        public bool? EmaFilterOk;
        public int TradesToday = -1;
        public int WinnersToday = -1;
        public int LossesToday = -1;
        public double DayGross = double.NaN;
        public double EntryPrice = double.NaN;
        public double ExitPrice = double.NaN;
        public double TradeGross = double.NaN;
        public string ExitName;
        public string RunId;
        public DateTime Context5mBarEndTime = Core.Globals.MinDate;
        public DateTime SignalBarEndTime = Core.Globals.MinDate;
        public DateTime EntryExecutionTime = Core.Globals.MinDate;
        public string ProcessingState;
        public double PmhSweepTicks = double.NaN;
        public double PmhUpperWickTicks = double.NaN;
        public double OpeningGapTicks = double.NaN;

        public string ReviewTradeId;
        public DateTime SubmissionTime = Core.Globals.MinDate;
        public double ObservedSubmitPrice = double.NaN;
        public int PlannedStopTicks = -1;
        public int PlannedTargetTicks = -1;
        public double AbsoluteStopPrice = double.NaN;
        public double AbsoluteTargetPrice = double.NaN;
        public int EntryFilledQuantity = -1;

        public double ObservedMfeTicks = double.NaN;
        public double ObservedMaeTicks = double.NaN;
        public double ObservedMfeUSD = double.NaN;
        public double ObservedMaeUSD = double.NaN;
        public int ExcursionTickCount = -1;
        public string ExcursionQuality;
        public string BreakEvenPath;

        public NinjexOvernightEdgeResearchRow Clone()
        {
            return (NinjexOvernightEdgeResearchRow)MemberwiseClone();
        }

        public string ToCsv()
        {
            var values = new string[]
            {
                Csv(EventType),
                EventTime == Core.Globals.MinDate ? string.Empty : EventTime.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture),
                TradingDate == Core.Globals.MinDate ? string.Empty : TradingDate.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture),
                Csv(Instrument), Csv(StrategyVersion), Csv(PortfolioMode), Csv(Model), Csv(Signal), Csv(Direction),
                Bool(RawTrigger), Bool(Qualified), Bool(SelectedByPriority), Bool(PortfolioEligible), Csv(PortfolioBlockReason),
                Int(CandidateOccurrenceToday), Int(ModelTradeOccurrenceToday), Int(QualifiedCountSameTimestamp),
                Number(SignalOpen), Number(SignalHigh), Number(SignalLow), Number(SignalClose), Number(PreviousClose),
                Number(SignalRangeTicks), Number(SignalBodyTicks), Number(BreakDepthTicks),
                MinutesFromOpen == int.MinValue ? string.Empty : MinutesFromOpen.ToString(CultureInfo.InvariantCulture),
                Number(Atr5Ticks), Number(Ema5Fast), Number(Ema5Slow), Number(Ema5FastDistanceTicks), Number(Ema5SlowDistanceTicks),
                Number(Ema5FastSlopeTicks), Number(Ema5SlowSlopeTicks), Number(OvernightHigh), Number(OvernightLow), Number(OvernightWidthTicks),
                Number(PremarketHigh), Number(PremarketLow), Number(PremarketWidthTicks), Number(PriorDayClose), Number(RthOpen),
                Bool(TimeFilterOk), Bool(AtrFilterOk), Bool(RangeFilterOk), Bool(OvernightWidthFilterOk), Bool(PremarketWidthFilterOk), Bool(EmaFilterOk),
                Int(TradesToday), Int(WinnersToday), Int(LossesToday), Number(DayGross), Number(EntryPrice), Number(ExitPrice), Number(TradeGross), Csv(ExitName),
                Csv(RunId),
                Context5mBarEndTime == Core.Globals.MinDate ? string.Empty : Context5mBarEndTime.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture),
                SignalBarEndTime == Core.Globals.MinDate ? string.Empty : SignalBarEndTime.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture),
                EntryExecutionTime == Core.Globals.MinDate ? string.Empty : EntryExecutionTime.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture),
                Csv(ProcessingState),
                Number(PmhSweepTicks), Number(PmhUpperWickTicks), Number(OpeningGapTicks),
                Csv(ReviewTradeId), SubmissionTime == Core.Globals.MinDate ? string.Empty : SubmissionTime.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture),
                Number(ObservedSubmitPrice), Int(PlannedStopTicks), Int(PlannedTargetTicks), Number(AbsoluteStopPrice), Number(AbsoluteTargetPrice), Int(EntryFilledQuantity),
                Number(ObservedMfeTicks), Number(ObservedMaeTicks), Number(ObservedMfeUSD), Number(ObservedMaeUSD), Int(ExcursionTickCount), Csv(ExcursionQuality), Csv(BreakEvenPath)
            };

            return string.Join(",", values);
        }

        private static string Number(double value)
        {
            return double.IsNaN(value) || double.IsInfinity(value) ? string.Empty : value.ToString("0.########", CultureInfo.InvariantCulture);
        }

        private static string Int(int value)
        {
            return value < 0 ? string.Empty : value.ToString(CultureInfo.InvariantCulture);
        }

        private static string Bool(bool? value)
        {
            return value.HasValue ? (value.Value ? "1" : "0") : string.Empty;
        }

        private static string Csv(string value)
        {
            if (string.IsNullOrEmpty(value))
                return string.Empty;

            var escaped = value.Replace("\"", "\"\"");
            return "\"" + escaped + "\"";
        }
    }

    public partial class NinjexOvernightEdgePortfolio
    {
        private INinjexOvernightEdgeResearchSink researchSink = new NinjexOvernightEdgeNullResearchSink();
        private readonly Dictionary<string, int> researchCandidateCounts = new Dictionary<string, int>(StringComparer.Ordinal);
        private readonly Dictionary<string, int> researchTradeCounts = new Dictionary<string, int>(StringComparer.Ordinal);
        private readonly Dictionary<string, NinjexOvernightEdgeResearchRow> researchSignalSnapshots = new Dictionary<string, NinjexOvernightEdgeResearchRow>(StringComparer.Ordinal);
        private NinjexOvernightEdgeResearchRow pendingResearchSignal;
        private NinjexOvernightEdgeResearchRow activeResearchSignal;
        private double researchPreviousEmaFast = double.NaN;
        private double researchPreviousEmaSlow = double.NaN;
        private string researchTelemetryPath = string.Empty;
        private bool researchTelemetryFaulted;

        private void InitializeResearchTelemetry()
        {
            DisposeResearchTelemetry();
            researchTelemetryFaulted = false;

            if (!EnableResearchTelemetry)
            {
                researchSink = new NinjexOvernightEdgeNullResearchSink();
                researchTelemetryPath = string.Empty;
                return;
            }

            try
            {
                var directory = Path.Combine(Core.Globals.UserDataDir, "NinjexResearch", "OvernightEdgePortfolio");
                Directory.CreateDirectory(directory);

                var instrumentName = Instrument == null ? "UnknownInstrument" : SanitizeFileName(Instrument.FullName);
                var fileName = string.Format(
                    CultureInfo.InvariantCulture,
                    "overnight_edge_research_{0}_{1}_{2}.csv",
                    instrumentName,
                    DateTime.Now.ToString("yyyyMMdd_HHmmss_fff", CultureInfo.InvariantCulture),
                    Guid.NewGuid().ToString("N").Substring(0, 8));

                researchTelemetryPath = Path.Combine(directory, fileName);
                researchSink = new NinjexOvernightEdgeCsvResearchSink(researchTelemetryPath);
                Diagnostic(DateTime.Now, "RESEARCH TELEMETRY READY Path={0}", researchTelemetryPath);
            }
            catch (Exception ex)
            {
                researchTelemetryFaulted = true;
                researchTelemetryPath = string.Empty;
                researchSink = new NinjexOvernightEdgeNullResearchSink();
                Diagnostic(DateTime.Now, "RESEARCH TELEMETRY DISABLED InitError={0}", ex.Message);
            }
        }

        private void DisposeResearchTelemetry()
        {
            try
            {
                if (researchSink != null)
                    researchSink.Dispose();
            }
            catch
            {
                // Telemetry cleanup must never interfere with strategy lifecycle.
            }
            finally
            {
                researchSink = new NinjexOvernightEdgeNullResearchSink();
            }
        }

        private void ResetResearchTelemetryDailyState()
        {
            researchCandidateCounts.Clear();
            researchTradeCounts.Clear();
            researchSignalSnapshots.Clear();
            pendingResearchSignal = null;
            activeResearchSignal = null;
            reviewExcursion = null;
            ResetResearchPerturbationDailyState();
        }

        private void CaptureResearchPreviousFiveMinuteContext(double previousEmaFast, double previousEmaSlow)
        {
            researchPreviousEmaFast = previousEmaFast;
            researchPreviousEmaSlow = previousEmaSlow;
        }

        private void CaptureBaselineResearchCandidates(
            DateTime signalTime, double signalOpen, double high, double low, double close, double previousClose,
            int minutesFromOpen, double overnightWidthTicks)
        {
            if (!EnableResearchTelemetry || researchTelemetryFaulted)
                return;

            var range1mTicks = TickSize > 0 ? (high - low) / TickSize : double.NaN;
            var bodyTicks = TickSize > 0 ? Math.Abs(close - signalOpen) / TickSize : double.NaN;
            var premarketWidthTicks = GetPremarketWidthTicks();
            var priorCloseCross = IsFinite(priorDayClose) && priorDayCloseDate < signalTime.Date && previousClose <= priorDayClose && close > priorDayClose;
            var priorRangeOk = IsFinite(range1mTicks) && range1mTicks <= PriorCloseMaximumRangeTicks;
            var priorWidthOk = IsFinite(overnightWidthTicks) && overnightWidthTicks >= PriorCloseMinimumOvernightWidthTicks;
            var pdcEarlyWindow = minutesFromOpen >= 0 && minutesFromOpen <= PdcEarlyMaximumMinutesFromOpen;
            var priorPremarketWidthOk = !pdcEarlyWindow
                || (IsFinite(premarketWidthTicks) && premarketWidthTicks >= PdcEarlyMinimumPremarketWidthTicks);
            var priorQualified = priorCloseCross && priorRangeOk && priorWidthOk && priorPremarketWidthOk;

            var pmhSweep = IsFinite(premarketHigh) && high > premarketHigh && close < premarketHigh;
            var pmhTimeOk = minutesFromOpen >= 0 && minutesFromOpen <= PremarketHighMaximumMinutesFromOpen;
            var pmhMinAtrOk = IsFinite(last5mAtrTicks) && last5mAtrTicks >= PremarketHighMinimumAtr5mTicks;
            var pmhMaxAtrOk = IsFinite(last5mAtrTicks) && last5mAtrTicks < PmhShortMaximumAtrTicks;
            var pmhEmaOk = TickSize > 0
                && IsFinite(last5mEmaFast)
                && (close - last5mEmaFast) / TickSize <= PmhShortMaximumFastEmaDistanceTicks;
            var pmhQualified = pmhSweep && pmhTimeOk && pmhMinAtrOk && pmhMaxAtrOk && pmhEmaOk;

            var rthCross = IsFinite(rthOpen) && rthOpenDate == signalTime.Date && previousClose >= rthOpen && close < rthOpen;
            var rthTimeOk = minutesFromOpen >= RthOpenMinimumMinutesFromOpen;
            var rthWidthOk = IsFinite(premarketWidthTicks) && premarketWidthTicks >= RthOpenMinimumPremarketWidthTicks;
            var rthQualified = rthCross && rthTimeOk && rthWidthOk;

            var pmlCross = IsFinite(premarketLow) && previousClose >= premarketLow && close < premarketLow;
            var pmlAtrOk = IsFinite(last5mAtrTicks) && last5mAtrTicks >= PremarketLowMinimumAtr5mTicks;
            var pmlEmaOk = IsFinite(last5mEmaFast) && close > last5mEmaFast;
            var pmlQualified = pmlCross && pmlAtrOk && pmlEmaOk;

            var qualifiedCount =
                (priorQualified ? 1 : 0)
                + (pmhQualified ? 1 : 0)
                + (pmhContinuationReady ? 1 : 0)
                + (rthQualified ? 1 : 0)
                + (pmlQualified ? 1 : 0);

            var selectedSignal = priorQualified ? PriorCloseEntrySignal
                : pmhQualified ? PremarketHighEntrySignal
                : pmhContinuationReady ? PmhContinuationEntrySignal
                : rthQualified ? RthOpenEntrySignal
                : pmlQualified ? PremarketLowEntrySignal
                : string.Empty;

            if (priorCloseCross)
                WriteCandidateResearchRow(signalTime, signalOpen, high, low, close, previousClose, minutesFromOpen, overnightWidthTicks, premarketWidthTicks,
                    PriorCloseModelName, PriorCloseEntrySignal, PendingDirection.Long, priorQualified, selectedSignal == PriorCloseEntrySignal,
                    IsResearchPortfolioEligible(), GetResearchPortfolioBlockReason(false), qualifiedCount, priorRangeOk, null, priorWidthOk, priorPremarketWidthOk, null,
                    TickSize > 0 ? (close - priorDayClose) / TickSize : double.NaN, range1mTicks, bodyTicks);

            if (pmhSweep)
                WriteCandidateResearchRow(signalTime, signalOpen, high, low, close, previousClose, minutesFromOpen, overnightWidthTicks, premarketWidthTicks,
                    PremarketHighModelName, PremarketHighEntrySignal, PendingDirection.Short, pmhQualified, selectedSignal == PremarketHighEntrySignal,
                    IsResearchPortfolioEligible(), GetResearchPortfolioBlockReason(false), qualifiedCount, null, pmhTimeOk, null, null, pmhMinAtrOk && pmhMaxAtrOk,
                    TickSize > 0 ? (premarketHigh - close) / TickSize : double.NaN, range1mTicks, bodyTicks, pmhEmaOk);

            // Confirmation is the continuation candidate, not the earlier parent sweep.
            // The PMH stage-event CSV retains the preceding state transitions.
            if (pmhContinuationReady && pmhContinuationSignalTime == signalTime)
                WriteCandidateResearchRow(signalTime, signalOpen, high, low, close, previousClose, minutesFromOpen, overnightWidthTicks, premarketWidthTicks,
                    PmhContinuationModelName, PmhContinuationEntrySignal, PendingDirection.Long, true, selectedSignal == PmhContinuationEntrySignal,
                    IsResearchPortfolioEligible(), GetResearchPortfolioBlockReason(false), qualifiedCount, null, null, null, null, null,
                    TickSize > 0 ? (close - premarketHigh) / TickSize : double.NaN, range1mTicks, bodyTicks);

            if (rthCross)
                WriteCandidateResearchRow(signalTime, signalOpen, high, low, close, previousClose, minutesFromOpen, overnightWidthTicks, premarketWidthTicks,
                    RthOpenModelName, RthOpenEntrySignal, PendingDirection.Short, rthQualified, selectedSignal == RthOpenEntrySignal,
                    IsResearchPortfolioEligible(), GetResearchPortfolioBlockReason(false), qualifiedCount, null, rthTimeOk, null, rthWidthOk, null,
                    TickSize > 0 ? (rthOpen - close) / TickSize : double.NaN, range1mTicks, bodyTicks);

            if (pmlCross)
                WriteCandidateResearchRow(signalTime, signalOpen, high, low, close, previousClose, minutesFromOpen, overnightWidthTicks, premarketWidthTicks,
                    PremarketLowModelName, PremarketLowEntrySignal, PendingDirection.Short, pmlQualified, selectedSignal == PremarketLowEntrySignal,
                    IsResearchPortfolioEligible(), GetResearchPortfolioBlockReason(false), qualifiedCount, null, null, null, null, pmlAtrOk,
                    TickSize > 0 ? (premarketLow - close) / TickSize : double.NaN, range1mTicks, bodyTicks, pmlEmaOk);
        }

        private void WriteCandidateResearchRow(
            DateTime signalTime, double signalOpen, double high, double low, double close, double previousClose,
            int minutesFromOpen, double overnightWidthTicks, double premarketWidthTicks,
            string modelName, string signalName, PendingDirection direction, bool qualified, bool selected,
            bool portfolioEligible, string blockReason, int qualifiedCount,
            bool? rangeFilterOk, bool? timeFilterOk, bool? overnightWidthFilterOk, bool? premarketWidthFilterOk, bool? atrFilterOk,
            double breakDepthTicks, double range1mTicks, double bodyTicks, bool? emaFilterOk = null)
        {
            var row = CreateBaseResearchRow(signalTime, modelName, signalName, direction);
            row.EventType = "Candidate";
            row.RawTrigger = true;
            row.Qualified = qualified;
            row.SelectedByPriority = selected;
            row.PortfolioEligible = portfolioEligible;
            row.PortfolioBlockReason = blockReason;
            row.CandidateOccurrenceToday = IncrementResearchCounter(researchCandidateCounts, signalName);
            row.QualifiedCountSameTimestamp = qualifiedCount;
            row.SignalOpen = signalOpen;
            row.SignalHigh = high;
            row.SignalLow = low;
            row.SignalClose = close;
            row.PreviousClose = previousClose;
            row.SignalRangeTicks = range1mTicks;
            row.SignalBodyTicks = bodyTicks;
            row.BreakDepthTicks = breakDepthTicks;
            if (signalName == PremarketHighEntrySignal && TickSize > 0)
            {
                row.PmhSweepTicks = (high - premarketHigh) / TickSize;
                row.PmhUpperWickTicks = (high - Math.Max(signalOpen, close)) / TickSize;
            }
            row.OpeningGapTicks = TickSize > 0 && IsFinite(rthOpen) && IsFinite(priorDayClose)
                ? (rthOpen - priorDayClose) / TickSize
                : double.NaN;
            row.MinutesFromOpen = minutesFromOpen;
            row.Atr5Ticks = last5mAtrTicks;
            row.Ema5Fast = last5mEmaFast;
            row.Ema5Slow = last5mEmaSlow;
            row.Ema5FastDistanceTicks = TickSize > 0 && IsFinite(last5mEmaFast) ? (close - last5mEmaFast) / TickSize : double.NaN;
            row.Ema5SlowDistanceTicks = TickSize > 0 && IsFinite(last5mEmaSlow) ? (close - last5mEmaSlow) / TickSize : double.NaN;
            row.Ema5FastSlopeTicks = TickSize > 0 && IsFinite(last5mEmaFast) && IsFinite(researchPreviousEmaFast) ? (last5mEmaFast - researchPreviousEmaFast) / TickSize : double.NaN;
            row.Ema5SlowSlopeTicks = TickSize > 0 && IsFinite(last5mEmaSlow) && IsFinite(researchPreviousEmaSlow) ? (last5mEmaSlow - researchPreviousEmaSlow) / TickSize : double.NaN;
            row.OvernightHigh = overnightHigh;
            row.OvernightLow = overnightLow;
            row.OvernightWidthTicks = overnightWidthTicks;
            row.PremarketHigh = premarketHigh;
            row.PremarketLow = premarketLow;
            row.PremarketWidthTicks = premarketWidthTicks;
            row.PriorDayClose = priorDayClose;
            row.RthOpen = rthOpen;
            row.RangeFilterOk = rangeFilterOk;
            row.TimeFilterOk = timeFilterOk;
            row.OvernightWidthFilterOk = overnightWidthFilterOk;
            row.PremarketWidthFilterOk = premarketWidthFilterOk;
            row.AtrFilterOk = atrFilterOk;
            row.EmaFilterOk = emaFilterOk;
            row.TradesToday = tradesToday;
            row.WinnersToday = winnersToday;
            row.LossesToday = lossesToday;
            row.DayGross = grossPnlToday;

            WriteResearchRow(row);
            researchSignalSnapshots[ResearchSignalKey(signalTime, signalName)] = row.Clone();
        }

        private void AttachPendingResearchSignal(DateTime signalTime, string signalName)
        {
            pendingResearchSignal = null;
            if (!EnableResearchTelemetry || researchTelemetryFaulted)
                return;

            NinjexOvernightEdgeResearchRow snapshot;
            if (researchSignalSnapshots.TryGetValue(ResearchSignalKey(signalTime, signalName), out snapshot))
                pendingResearchSignal = snapshot.Clone();
        }

        private void ClearPendingResearchSignal()
        {
            pendingResearchSignal = null;
        }

        // Research-only metadata captured before EnterLong/EnterShort; never modifies an order.
        // Absolute prices are only populated for the existing verified-live override path.
        private void CaptureResearchSubmission(DateTime time, double observedPrice, int stopTicks, int targetTicks,
            double absoluteStop, double absoluteTarget)
        {
            if (!EnableResearchTelemetry || researchTelemetryFaulted)
                return;
            try
            {
                if (pendingResearchSignal == null)
                {
                    pendingResearchSignal = CreateBaseResearchRow(pendingSignalTime, pendingModelName, pendingEntrySignal, pendingDirection);
                    pendingResearchSignal.SignalHigh = pendingSignalHigh;
                    pendingResearchSignal.SignalLow = pendingSignalLow;
                    pendingResearchSignal.SignalClose = pendingSignalClose;
                    pendingResearchSignal.Atr5Ticks = pendingAtr5mTicks;
                    pendingResearchSignal.Ema5Fast = pendingEmaFast5m;
                    pendingResearchSignal.Ema5Slow = pendingEmaSlow5m;
                    pendingResearchSignal.OvernightWidthTicks = pendingOvernightWidthTicks;
                    pendingResearchSignal.PremarketWidthTicks = pendingPremarketWidthTicks;
                    pendingResearchSignal.MinutesFromOpen = pendingMinutesFromOpen;
                    // No invented signal-bar open, previous close, or earlier context timestamp.
                    pendingResearchSignal.Context5mBarEndTime = Core.Globals.MinDate;
                }
                pendingResearchSignal.ReviewTradeId = Guid.NewGuid().ToString("N");
                pendingResearchSignal.SubmissionTime = time;
                pendingResearchSignal.ObservedSubmitPrice = observedPrice;
                pendingResearchSignal.PlannedStopTicks = stopTicks;
                pendingResearchSignal.PlannedTargetTicks = targetTicks;
                pendingResearchSignal.AbsoluteStopPrice = absoluteStop;
                pendingResearchSignal.AbsoluteTargetPrice = absoluteTarget;
            }
            catch (Exception ex)
            {
                researchTelemetryFaulted = true;
                DisposeResearchTelemetry();
                Diagnostic(time, "RESEARCH SUBMISSION METADATA DISABLED Error={0}", ex.Message);
            }
        }

        // Observational single-contract path. Never submits or modifies orders.
        private static readonly int[] ReviewBeTriggers = { 8, 12, 16, 20, 24, 28, 32, 36 };
        private sealed class ReviewExcursion
        {
            public DateTime EntryTime;
            public DateTime LastTime;
            public double EntryPrice;
            public double Mfe;
            public double Mae;
            public int Ticks;
            public bool GapOrRegression;
            public readonly DateTime[] Armed = new DateTime[ReviewBeTriggers.Length];
            public readonly DateTime[] Returned = new DateTime[ReviewBeTriggers.Length];
            public readonly double[] ReturnTicks = new double[ReviewBeTriggers.Length];
        }

        private ReviewExcursion reviewExcursion;

        private void CaptureResearchExcursionTick(DateTime time, double price)
        {
            var p = reviewExcursion;
            if (!EnableResearchTelemetry || researchTelemetryFaulted || p == null
                || !activeTradeCounted || activeEntryFilledQuantity != 1
                || !IsFinite(price) || TickSize <= 0)
                return;

            // Ignore cached ticks at/before the entry fill. Strictly later
            // timestamps are required for a trigger followed by a return.
            if (time <= p.EntryTime)
                return;
            if (time < p.LastTime)
            {
                p.GapOrRegression = true;
                return;
            }
            if ((time - p.LastTime).TotalSeconds > 60)
                p.GapOrRegression = true;
            p.LastTime = time;
            p.Ticks++;
            var move = (activeTradeDirection == PendingDirection.Long
                ? price - p.EntryPrice : p.EntryPrice - price) / TickSize;
            p.Mfe = Math.Max(p.Mfe, move);
            p.Mae = Math.Max(p.Mae, -move);
            for (var i = 0; i < ReviewBeTriggers.Length; i++)
            {
                if (p.Armed[i] == default(DateTime) && move >= ReviewBeTriggers[i])
                    p.Armed[i] = time;
                else if (p.Armed[i] != default(DateTime) && p.Returned[i] == default(DateTime)
                    && time > p.Armed[i] && move <= 0)
                {
                    p.Returned[i] = time;
                    p.ReturnTicks[i] = move;
                }
            }
        }

        private void CompleteResearchExcursion(NinjexOvernightEdgeResearchRow row, DateTime time, double exitPrice)
        {
            var p = reviewExcursion;
            reviewExcursion = null;
            if (p == null || activeEntryFilledQuantity != 1 || TickSize <= 0
                || !IsFinite(exitPrice) || time < p.EntryTime)
            {
                row.ExcursionQuality = "UnavailableOrNotSingleContract";
                return;
            }
            var move = (activeTradeDirection == PendingDirection.Long
                ? exitPrice - p.EntryPrice : p.EntryPrice - exitPrice) / TickSize;
            row.ObservedMfeTicks = Math.Max(p.Mfe, move);
            row.ObservedMaeTicks = Math.Max(p.Mae, -move);
            var tickValue = TickSize * Instrument.MasterInstrument.PointValue;
            row.ObservedMfeUSD = row.ObservedMfeTicks * tickValue;
            row.ObservedMaeUSD = row.ObservedMaeTicks * tickValue;
            row.ExcursionTickCount = p.Ticks;
            var suspect = p.GapOrRegression || time < p.LastTime || (time - p.LastTime).TotalSeconds > 60;
            row.ExcursionQuality = p.Ticks == 0 ? "NoInteriorTicks" : suspect ? "GapOrTimeRegression" : "ObservedLastTicks";
            // Compact, invariant culture, one entry per threshold:
            // trigger ticks | first trigger timestamp | first later return timestamp |
            // signed return ticks | source (Last or actual ExitFill).
            // Exit fill can demonstrate a return but cannot activate a new rule.
            var parts = new string[ReviewBeTriggers.Length];
            for (var i = 0; i < ReviewBeTriggers.Length; i++)
            {
                var armed = p.Armed[i];
                var returned = p.Returned[i];
                var ret = p.ReturnTicks[i];
                var source = returned != default(DateTime) ? "Last" : "";
                if (armed != default(DateTime) && returned == default(DateTime) && time > armed && move <= 0)
                {
                    returned = time;
                    ret = move;
                    source = "ExitFill";
                }
                parts[i] = string.Join("|",
                    ReviewBeTriggers[i].ToString(CultureInfo.InvariantCulture),
                    armed == default(DateTime) ? "" : armed.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture),
                    returned == default(DateTime) ? "" : returned.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture),
                    returned == default(DateTime) ? "" : ret.ToString("0.########", CultureInfo.InvariantCulture),
                    source);
            }
            row.BreakEvenPath = string.Join(";", parts);
        }

        private void RecordResearchEntryFill(DateTime time, double entryPrice)
        {
            if (!EnableResearchTelemetry || researchTelemetryFaulted)
                return;

            activeResearchSignal = pendingResearchSignal == null
                ? CreateBaseResearchRow(time, activeModelName, activeEntrySignal, activeTradeDirection)
                : pendingResearchSignal.Clone();

            activeResearchSignal.EventType = "TradeEntry";
            activeResearchSignal.EventTime = time;
            activeResearchSignal.EntryExecutionTime = time;
            activeResearchSignal.ProcessingState = State.ToString();
            if (pendingResearchSignal == null && submittedSignalTime != Core.Globals.MinDate)
                activeResearchSignal.SignalBarEndTime = submittedSignalTime;
            activeResearchSignal.TradingDate = time.Date;
            activeResearchSignal.Model = activeModelName;
            activeResearchSignal.Signal = activeEntrySignal;
            activeResearchSignal.Direction = activeTradeDirection.ToString();
            activeResearchSignal.ModelTradeOccurrenceToday = IncrementResearchCounter(researchTradeCounts, activeEntrySignal);
            activeResearchSignal.TradesToday = tradesToday;
            activeResearchSignal.WinnersToday = winnersToday;
            activeResearchSignal.LossesToday = lossesToday;
            activeResearchSignal.DayGross = grossPnlToday;
            activeResearchSignal.EntryPrice = entryPrice;
            activeResearchSignal.EntryFilledQuantity = activeEntryFilledQuantity;
            reviewExcursion = activeEntryFilledQuantity == 1 && IsFinite(entryPrice)
                ? new ReviewExcursion { EntryTime = time, LastTime = time, EntryPrice = entryPrice }
                : null;
            WriteResearchRow(activeResearchSignal);
            RegisterResearchPerturbationTrade(
                activeResearchSignal,
                time,
                entryPrice,
                activeMaxHoldExitTime);
        }

        private void RecordResearchTradeExit(DateTime time, string exitName, double exitPrice)
        {
            if (!EnableResearchTelemetry || researchTelemetryFaulted)
                return;

            var row = activeResearchSignal == null
                ? CreateBaseResearchRow(time, activeModelName, activeEntrySignal, activeTradeDirection)
                : activeResearchSignal.Clone();

            row.EventType = "TradeExit";
            row.EventTime = time;
            row.ProcessingState = State.ToString();
            row.TradingDate = time.Date;
            row.ExitPrice = exitPrice;
            row.TradeGross = activeTradeGrossPnl;
            row.EntryFilledQuantity = activeEntryFilledQuantity;
            row.ExitName = exitName ?? string.Empty;
            row.TradesToday = tradesToday;
            row.WinnersToday = winnersToday;
            row.LossesToday = lossesToday;
            row.DayGross = grossPnlToday;
            CompleteResearchExcursion(row, time, exitPrice);
            WriteResearchRow(row);
            CompleteResearchPerturbationActualTrade(
                time,
                exitPrice,
                exitName ?? string.Empty);
            activeResearchSignal = null;
            pendingResearchSignal = null;
        }

        private void WriteResearchRow(NinjexOvernightEdgeResearchRow row)
        {
            if (row == null || !EnableResearchTelemetry || researchTelemetryFaulted)
                return;

            try
            {
                researchSink.Write(row);
            }
            catch (Exception ex)
            {
                researchTelemetryFaulted = true;
                DisposeResearchTelemetry();
                Diagnostic(
                    row.EventTime == Core.Globals.MinDate ? DateTime.Now : row.EventTime,
                    "RESEARCH TELEMETRY DISABLED WriteError={0}",
                    ex.Message);
            }
        }

        private NinjexOvernightEdgeResearchRow CreateBaseResearchRow(DateTime time, string modelName, string signalName, PendingDirection direction)
        {
            return new NinjexOvernightEdgeResearchRow
            {
                EventTime = time,
                TradingDate = time.Date,
                Instrument = Instrument == null ? string.Empty : Instrument.FullName,
                StrategyVersion = StrategyVersion,
                PortfolioMode = "PmhRegimeBaseline",
                Model = modelName ?? string.Empty,
                Signal = signalName ?? string.Empty,
                Direction = direction.ToString(),
                RunId = researchRunId,
                Context5mBarEndTime = last5mTime,
                SignalBarEndTime = time,
                ProcessingState = State.ToString()
            };
        }

        private bool IsResearchPortfolioEligible()
        {
            return string.IsNullOrEmpty(
                GetResearchPortfolioBlockReason(false));
        }

        private string GetResearchPortfolioBlockReason(
            bool allowExistingPendingEntry)
        {
            if (Position.MarketPosition != MarketPosition.Flat || entryOrderPending || manualExitPending
                || (!allowExistingPendingEntry && pendingDirection != PendingDirection.None))
                return "OrderOrPositionActive";
            if (MaxTradesPerDay > 0 && tradesToday >= MaxTradesPerDay)
                return "MaxTrades";
            if (MaxWinnersPerDay > 0 && winnersToday >= MaxWinnersPerDay)
                return "MaxWinners";
            if (MaxLossesPerDay > 0 && lossesToday >= MaxLossesPerDay)
                return "MaxLosses";
            return string.Empty;
        }

        private static int IncrementResearchCounter(Dictionary<string, int> counters, string key)
        {
            var normalizedKey = key ?? string.Empty;
            int count;
            counters.TryGetValue(normalizedKey, out count);
            count++;
            counters[normalizedKey] = count;
            return count;
        }

        private static string ResearchSignalKey(DateTime signalTime, string signalName)
        {
            return signalTime.Ticks.ToString(CultureInfo.InvariantCulture) + "|" + (signalName ?? string.Empty);
        }

        private static string SanitizeFileName(string value)
        {
            var result = value ?? string.Empty;
            foreach (var invalid in Path.GetInvalidFileNameChars())
                result = result.Replace(invalid, '_');
            return result.Replace(' ', '_');
        }

    }
}
