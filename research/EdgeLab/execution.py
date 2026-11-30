"""Reference one-ES Last-tick market execution, not an executable quote model."""
from dataclasses import dataclass, asdict
from copy import deepcopy
from risk import TrailingEquity

TICK_CENTS = 1250
SECOND = 1_000_000_000


@dataclass(frozen=True)
class Request:
    decision_ns: int
    direction: int
    stop_ticks: int
    target_ticks: int
    horizon_seconds: int
    entry_wait_seconds: int = 5
    adverse_ticks_per_side: int = 1
    commission_round_trip_cents: int = 500
    max_intertick_gap_seconds: int = 60

    def __post_init__(self):
        if any(type(v) is not int for v in asdict(self).values()):
            raise TypeError("request uses integer nanoseconds, ticks, seconds and cents")
        if self.decision_ns < 0 or self.direction not in (-1,1):
            raise ValueError("invalid decision or direction")
        if min(self.stop_ticks,self.target_ticks,self.horizon_seconds,self.entry_wait_seconds,
               self.max_intertick_gap_seconds) <= 0:
            raise ValueError("positive distances and time limits required")
        if self.entry_wait_seconds >= self.horizon_seconds:
            raise ValueError("entry wait must be shorter than horizon")
        if min(self.adverse_ticks_per_side,self.commission_round_trip_cents) < 0:
            raise ValueError("costs must be nonnegative")


class UnobservableOutcome(ValueError):
    """Input ends or has an unresolved gap; do not label this as a trade."""


def simulate_trade(ticks, request, segment_start_ns, segment_end_ns, ledger=None):
    """Consume ordered (UTC ns, Last quarter-points) in one eligible segment.

    Strictly later timestamp for entry; same-timestamp later records after
    entry retain source ordering. Stop/target are market-exit triggers, not
    passive orders. Both sides are Last +/- assumed adverse ticks. Mark
    liquidation equity including full commission and exit slippage every
    observed tick; conservative research proxy, not a specific firm's feed.
    Time exit is first tick at/after decision+horizon, within the segment.
    Caller must supply a contiguous quality-screened segment; this routine
    does not certify exchange coverage. No lookahead signals. A missing
    outcome is censored, never silently closed at a convenient prior price.
    Copy the ledger so an invalid/censored path cannot change caller state.
    Return (trade dict, updated ledger). Account breach is terminal.
    """
    q=request
    if not segment_start_ns <= q.decision_ns < segment_end_ns:
        raise ValueError("decision outside segment")
    deadline=q.decision_ns+q.horizon_seconds*SECOND
    if deadline>=segment_end_ns:
        raise UnobservableOutcome("horizon crosses segment boundary")
    book=deepcopy(ledger) if ledger is not None else TrailingEquity()
    if book.breached:
        raise ValueError("account already breached")
    starting=book.equity_cents
    entry_ns=entry_px=None
    previous=None
    d=q.direction
    slip=q.adverse_ticks_per_side
    fee=q.commission_round_trip_cents
    marks=0
    mfe=mae=0
    for timestamp,last in ticks:
        timestamp,last=int(timestamp),int(last)
        if last<=0 or (previous is not None and timestamp<previous):
            raise ValueError("invalid price or chronological order")
        if timestamp<segment_start_ns or timestamp>=segment_end_ns:
            raise ValueError("tick outside eligible segment")
        gap=timestamp-previous if previous is not None else 0
        previous=timestamp
        if timestamp<=q.decision_ns:
            continue
        if entry_ns is None:
            if timestamp>q.decision_ns+q.entry_wait_seconds*SECOND:
                return {"status":"NO_ENTRY_WITHIN_WAIT","decision_ns":q.decision_ns},book
            entry_ns=timestamp
            entry_px=last+d*slip
            if entry_px<=0:
                raise ValueError("nonpositive simulated entry")
        elif gap>q.max_intertick_gap_seconds*SECOND:
            raise UnobservableOutcome("gap while position open")
        exit_px=last-d*slip
        if exit_px<=0:
            raise ValueError("nonpositive simulated exit")
        pnl=d*(exit_px-entry_px)*TICK_CENTS-fee
        marks+=1
        mfe=max(mfe,pnl)
        mae=min(mae,pnl)
        survived=book.mark(starting+pnl)
        move=d*(last-entry_px)
        reason=None
        if not survived:
            reason="ACCOUNT_BREACH"
        elif move<=-q.stop_ticks:
            reason="STOP_MARKET"
        elif move>=q.target_ticks:
            reason="TARGET_MARKET"
        elif timestamp>=deadline:
            reason="TIME_MARKET"
        if reason:
            return {"status":"CLOSED","direction":d,"decision_ns":q.decision_ns,
                    "entry_ns":entry_ns,"entry_ticks":entry_px,"exit_ns":timestamp,
                    "exit_ticks":exit_px,"exit_reason":reason,"net_pnl_cents":pnl,
                    "marked_ticks":marks,"mfe_net_cents":mfe,"mae_net_cents":mae,
                    "equity_cents":book.equity_cents,"high_water_cents":book.high_cents,
                    "max_drawdown_cents":book.max_drawdown_cents,
                    "remaining_cushion_cents":book.remaining_cents,"breached":book.breached},book
    raise UnobservableOutcome("source ended before observable outcome")
