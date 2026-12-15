import collections
import time

from pybit.exceptions import FailedRequestError, InvalidRequestError

from engine.market_analyzer import MarketAnalyzer


class HFTProcessor:
    VOLUME_WINDOW_MS = 2 * 60 * 60 * 1000

    def __init__(self, config: dict, market_analyzer: MarketAnalyzer | None = None):
        self.config = config
        self.sliders = config["sliders"]
        self.rm_config = config["risk_management"]
        self.monitored_coins = config["assets"]["monitored_coins"]
        self.protection_config = config.get("hft_protections", {})

        self.ticks_buffer = collections.deque()
        self.volume_ticks = {
            coin: collections.deque() for coin in self.monitored_coins
        }
        self.average_2h_volume = {coin: 0.0 for coin in self.monitored_coins}
        self.coin_avg_sec_volume = {coin: 0.0 for coin in self.monitored_coins}
        self.liquidation_events = {
            coin: collections.deque() for coin in self.monitored_coins
        }
        self._momentum_candidates = {}
        self.market_analyzer = market_analyzer or MarketAnalyzer()
        self.latest_prices = {coin: None for coin in self.monitored_coins}
        self.coin_states = {coin: "SCANNING" for coin in self.monitored_coins}
        self.peak_prices = {coin: 0.0 for coin in self.monitored_coins}
        self.trigger_directions = {coin: None for coin in self.monitored_coins}

    def get_latest_price(self, coin: str) -> float | None:
        return self.latest_prices.get(coin)

    def get_atr(self, coin: str) -> float | None:
        return self.market_analyzer.get_atr(coin)

    def reset_coin(self, coin: str):
        self.coin_states[coin] = "SCANNING"
        self.peak_prices[coin] = 0.0
        self.trigger_directions[coin] = None
        self._momentum_candidates.pop(coin, None)

    def sync_states_with_exchange(self, active_positions: list, log_fn=print):
        try:
            active_symbols = set()
            for pos in active_positions:
                symbol = pos.get("symbol", "")
                size = float(pos.get("size", 0))
                if size > 0:
                    active_symbols.add(symbol)

            for coin in self.monitored_coins:
                symbol = f"{coin}USDT"
                if symbol in active_symbols:
                    self.coin_states[coin] = "IN_POSITION"
                    log_fn(f"[STATE SYNC] Warning: Active position detected on exchange for {symbol}. State restored to IN_POSITION.")
                elif self.coin_states[coin] == "IN_POSITION":
                    self.reset_coin(coin)
        except Exception as e:
            log_fn(f"[STATE ERROR] Position synchronization failed: {e}")

    def _update_volume(self, coin: str, volume: float, timestamp_ms: int) -> None:
        samples = self.volume_ticks[coin]
        samples.append((timestamp_ms, volume))
        self._refresh_volume(coin, timestamp_ms)

    def _refresh_volume(self, coin: str, timestamp_ms: int) -> None:
        samples = self.volume_ticks[coin]
        cutoff = timestamp_ms - self.VOLUME_WINDOW_MS
        while samples and samples[0][0] < cutoff:
            samples.popleft()
        total = sum(sample[1] for sample in samples)
        self.average_2h_volume[coin] = total
        self.coin_avg_sec_volume[coin] = total / 7200.0

    async def warmup_volume_baselines(self, client_init, log_fn=print) -> None:
        """Seed the rolling volume window from up to 120 one-minute klines."""
        try:
            session = client_init.get_rest_session()
        except ValueError as exc:
            log_fn(f"[VOLUME WARNING] REST warmup unavailable: {exc}")
            return

        now_ms = int(time.time() * 1000)
        for coin in self.monitored_coins:
            try:
                response = await client_init.throttled_call(
                    session.get_kline,
                    category="linear",
                    symbol=f"{coin}USDT",
                    interval="1",
                    limit=120,
                )
                rows = response.get("result", {}).get("list", [])
                for row in sorted(rows, key=lambda candle: int(candle[0])):
                    timestamp_ms = int(row[0])
                    if now_ms - self.VOLUME_WINDOW_MS <= timestamp_ms <= now_ms:
                        self.volume_ticks[coin].append(
                            (timestamp_ms, float(row[5]))
                        )
                self._refresh_volume(coin, now_ms)
                log_fn(
                    f"[VOLUME] Warmed {coin} baseline from "
                    f"{len(self.volume_ticks[coin])} samples"
                )
            except (
                FailedRequestError,
                InvalidRequestError,
                KeyError,
                TypeError,
                ValueError,
                IndexError,
                AttributeError,
            ) as exc:
                log_fn(f"[VOLUME WARNING] {coin} kline warmup failed: {exc}")

    def process_new_liquidation(
        self,
        coin: str,
        side: str,
        quantity: float,
        price: float,
        timestamp_ms: int | None = None,
    ) -> dict | None:
        if coin not in self.liquidation_events or quantity <= 0 or price <= 0:
            return None
        now_ms = timestamp_ms if timestamp_ms is not None else int(time.time() * 1000)
        normalized_side = side.lower()
        if normalized_side not in {"buy", "sell"}:
            return None
        direction = "DOWN" if normalized_side == "sell" else "UP"
        event = {
            "timestamp_ms": now_ms,
            "direction": direction,
            "notional": quantity * price,
        }
        events = self.liquidation_events[coin]
        events.append(event)
        max_delay = int(self.protection_config.get("liquidation_max_delay_ms", 500))
        while events and events[0]["timestamp_ms"] < now_ms - max_delay:
            events.popleft()
        candidate = self._momentum_candidates.get(coin)
        if candidate:
            return self._confirm_trigger(coin, candidate, now_ms)
        return None

    def process_new_tick(
        self,
        coin: str,
        price: float,
        volume: float,
        timestamp_ms: int | None = None,
    ) -> dict:
        now_ms = timestamp_ms if timestamp_ms is not None else int(time.time() * 1000)
        self.latest_prices[coin] = price
        self._update_volume(coin, volume, now_ms)
        self.market_analyzer.update_trade(coin, price, now_ms)
        self.ticks_buffer.append((now_ms, price, volume, coin))
        while self.ticks_buffer and self.ticks_buffer[0][0] < now_ms - 60_000:
            self.ticks_buffer.popleft()

        state = self.coin_states[coin]
        if state == "SCANNING":
            signal = self._detect_momentum(coin, price, now_ms)
            if signal:
                self._momentum_candidates[coin] = {
                    "timestamp_ms": now_ms,
                    "signal": signal,
                }
            candidate = self._momentum_candidates.get(coin)
            if candidate:
                return self._confirm_trigger(coin, candidate, now_ms)
            return {"status": "SCANNING", "coin": coin, "price": price}

        if state == "TRIGGERED":
            direction = self.trigger_directions.get(coin, "UP")
            if direction == "UP":
                self.peak_prices[coin] = max(self.peak_prices[coin], price)
            elif self.peak_prices[coin] == 0.0 or price < self.peak_prices[coin]:
                self.peak_prices[coin] = price

            rebound_pct = self.sliders["slider_4_rebound_entry_trigger_pct"]
            if direction == "UP":
                rebound_trigger = self.peak_prices[coin] * (1.0 - rebound_pct / 100.0)
                hit = price <= rebound_trigger
            else:
                rebound_trigger = self.peak_prices[coin] * (1.0 + rebound_pct / 100.0)
                hit = price >= rebound_trigger

            if hit:
                exhaustion_limit = int(
                    self.sliders.get(
                        "slider_5_trend_exhaustion_limit_1m_candles", 5
                    )
                )
                streak = self.market_analyzer.get_trend_exhaustion_count(
                    coin, direction
                )
                if exhaustion_limit > 0 and streak >= exhaustion_limit:
                    self.reset_coin(coin)
                    return {
                        "status": "BLOCKED_ANTI_FOMO",
                        "coin": coin,
                        "direction": direction,
                        "trend_candles": streak,
                        "limit": exhaustion_limit,
                    }

                self.coin_states[coin] = "IN_POSITION"
                return {
                    "status": "ENTRY",
                    "coin": coin,
                    "direction": direction,
                    "trigger_price": price,
                    "peak_price": self.peak_prices[coin],
                    "atr": self.get_atr(coin),
                    "atr_multiplier": self.rm_config["atr_stop_multiplier"],
                }
            return {"status": "WAIT_REBOUND", "coin": coin, "price": price}

        return {"status": state, "coin": coin, "price": price}

    def _confirm_trigger(self, coin: str, candidate: dict, now_ms: int) -> dict:
        max_delay = int(self.protection_config.get("liquidation_max_delay_ms", 500))
        signal = candidate["signal"]
        if now_ms - candidate["timestamp_ms"] > max_delay:
            self._momentum_candidates.pop(coin, None)
            return {"status": "SCANNING", "coin": coin, "price": self.latest_prices[coin]}

        threshold = float(self.sliders.get("slider_3_liquidation_volume_threshold_usdt", 0))
        liquidation = next(
            (
                event
                for event in reversed(self.liquidation_events[coin])
                if event["direction"] == signal["direction"]
                and event["notional"] >= threshold
                and abs(event["timestamp_ms"] - candidate["timestamp_ms"]) <= max_delay
            ),
            None,
        )
        if liquidation is None:
            return {"status": "SCANNING", "coin": coin, "price": self.latest_prices[coin]}

        signal = dict(signal)
        signal["liquidation_notional"] = liquidation["notional"]
        self.coin_states[coin] = "TRIGGERED"
        self.peak_prices[coin] = signal["trigger_price"]
        self.trigger_directions[coin] = signal["direction"]
        self._momentum_candidates.pop(coin, None)
        return signal

    def _detect_momentum(self, coin: str, price: float, now_ms: int) -> dict | None:
        volume_threshold = self.average_2h_volume[coin] * 0.05
        sec_volume = sum(
            tick[2]
            for tick in self.ticks_buffer
            if tick[0] >= now_ms - 1000 and tick[3] == coin
        )
        if self.average_2h_volume[coin] > 0 and sec_volume < volume_threshold:
            return None

        window_ms = int(self.sliders["slider_2_panic_window_sec"] * 1000)
        historical_ticks = [
            tick
            for tick in self.ticks_buffer
            if tick[0] >= now_ms - window_ms and tick[3] == coin
        ]
        if len(historical_ticks) < 2:
            return None

        start_price = historical_ticks[0][1]
        if start_price <= 0:
            return None

        price_change_pct = (price - start_price) / start_price * 100
        threshold = self.sliders["slider_1_momentum_threshold_pct"]
        direction = (
            "UP" if price_change_pct >= threshold
            else "DOWN" if price_change_pct <= -threshold
            else None
        )
        if direction is None:
            return None
        return {
            "status": "TRIGGERED",
            "coin": coin,
            "trigger_price": price,
            "change_pct": price_change_pct,
            "direction": direction,
            "atr": self.get_atr(coin),
            "atr_multiplier": self.rm_config["atr_stop_multiplier"],
        }