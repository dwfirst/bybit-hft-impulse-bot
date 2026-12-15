import collections


class MarketAnalyzer:
    """Build 1m candles from trades and expose a rolling 14-period ATR."""

    def __init__(self, period: int = 14):
        self.period = period
        self._candles: dict[str, dict] = {}
        self._previous_close: dict[str, float] = {}
        self._true_ranges: dict[str, collections.deque] = {}
        self._atr: dict[str, float] = {}
        self._trend_direction: dict[str, str | None] = {}
        self._trend_streak: dict[str, int] = {}

    def update_trade(
        self, coin: str, price: float, timestamp_ms: int
    ) -> float | None:
        minute = timestamp_ms // 60_000
        candle = self._candles.get(coin)
        if candle is None:
            self._candles[coin] = {
                "minute": minute,
                "open": price,
                "high": price,
                "low": price,
                "close": price,
            }
            return self.get_atr(coin)

        if minute > candle["minute"]:
            self._finalize_candle(coin, candle)
            self._candles[coin] = {
                "minute": minute,
                "open": price,
                "high": price,
                "low": price,
                "close": price,
            }
        elif minute == candle["minute"]:
            candle["high"] = max(candle["high"], price)
            candle["low"] = min(candle["low"], price)
            candle["close"] = price
        else:
            return self.get_atr(coin)
        return self.get_atr(coin)

    def update_kline(
        self,
        coin: str,
        high: float,
        low: float,
        close: float,
        open_price: float | None = None,
    ) -> float | None:
        """Add a completed 1m kline, useful to external candle feeds and warmup."""
        self._finalize_candle(
            coin,
            {
                "high": high,
                "low": low,
                "close": close,
                "open": close if open_price is None else open_price,
            },
        )
        return self.get_atr(coin)

    def _finalize_candle(self, coin: str, candle: dict) -> None:
        high, low, close = candle["high"], candle["low"], candle["close"]
        previous_close = self._previous_close.get(coin)
        true_range = high - low
        if previous_close is not None:
            true_range = max(
                true_range,
                abs(high - previous_close),
                abs(low - previous_close),
            )

        ranges = self._true_ranges.setdefault(
            coin, collections.deque(maxlen=self.period)
        )
        ranges.append(true_range)
        self._previous_close[coin] = close

        direction = (
            "UP" if close > candle["open"]
            else "DOWN" if close < candle["open"]
            else None
        )
        if direction and direction == self._trend_direction.get(coin):
            self._trend_streak[coin] = self._trend_streak.get(coin, 0) + 1
        elif direction:
            self._trend_direction[coin] = direction
            self._trend_streak[coin] = 1
        else:
            self._trend_direction[coin] = None
            self._trend_streak[coin] = 0

        if len(ranges) == self.period:
            self._atr[coin] = sum(ranges) / self.period

    def get_atr(self, coin: str) -> float | None:
        return self._atr.get(coin)

    def get_trend_exhaustion_count(self, coin: str, direction: str) -> int:
        if self._trend_direction.get(coin) != direction:
            return 0
        return self._trend_streak.get(coin, 0)