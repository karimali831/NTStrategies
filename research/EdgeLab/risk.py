"""Reference ledger for uncapped intraday equity trailing, not live risk."""
from dataclasses import dataclass, field


@dataclass
class TrailingEquity:
    initial_cents: int = 5_000_000
    allowance_cents: int = 200_000
    high_cents: int = field(init=False)
    equity_cents: int = field(init=False)
    max_drawdown_cents: int = field(init=False, default=0)
    breached: bool = field(init=False, default=False)

    def __post_init__(self):
        if type(self.initial_cents) is not int or type(self.allowance_cents) is not int:
            raise TypeError("Use integer USD cents")
        if self.allowance_cents <= 0 or self.initial_cents <= 0:
            raise ValueError("Positive starting equity and allowance required")
        self.high_cents = self.equity_cents = self.initial_cents

    @property
    def floor_cents(self):
        return self.high_cents - self.allowance_cents

    @property
    def remaining_cents(self):
        return self.equity_cents - self.floor_cents

    def mark(self, equity_cents: int):
        """Consume each chronological marked equity, including costs and open PnL.
        Caller must provide every relevant mark; cannot certify missed intratick events.
        Failure is terminal even if a later mark recovers.
        """
        if type(equity_cents) is not int:
            raise TypeError("Use integer USD cents")
        if self.breached:
            raise RuntimeError("Account already breached")
        self.equity_cents = equity_cents
        self.high_cents = max(self.high_cents, equity_cents)
        self.max_drawdown_cents = max(self.max_drawdown_cents, self.high_cents - equity_cents)
        self.breached = equity_cents <= self.floor_cents
        return not self.breached
