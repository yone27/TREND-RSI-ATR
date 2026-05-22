"""Señales Trend + RSI band + ATR filter (long only, vela cerrada)."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from config.settings import Settings
from strategy.indicators import add_indicators


@dataclass
class BarSignals:
    timestamp: pd.Timestamp
    close: float
    rsi: float
    ema_fast: float
    ema_slow: float
    atr: float
    atr_sma: float
    trend_ok: bool
    momentum_ok: bool
    volatility_ok: bool
    long_setup: bool
    long_entry: bool


def bracket_prices(
    entry: float,
    entry_atr: float,
    sl_mult: float,
    tp_mult: float,
) -> tuple[float | None, float | None]:
    """SL y TP fijos para long (ATR de la vela de entrada)."""
    if entry_atr <= 0 or entry <= 0:
        return None, None
    stop = entry - sl_mult * entry_atr
    limit = entry + tp_mult * entry_atr
    return stop, limit


def compute_signals(
    df: pd.DataFrame,
    settings: Settings,
    position_side: str,
) -> BarSignals | None:
    """
    Evalúa la penúltima fila como vela cerrada (última fila = vela en curso).
    """
    min_len = settings.min_bars_required()
    if len(df) < min_len + 1:
        return None

    enriched = add_indicators(
        df,
        settings.fast_ema_length,
        settings.slow_ema_length,
        settings.rsi_length,
        settings.atr_length,
        settings.atr_sma_length,
    )
    closed = enriched.iloc[-2]

    if (
        pd.isna(closed["rsi"])
        or pd.isna(closed["ema_fast"])
        or pd.isna(closed["ema_slow"])
        or pd.isna(closed["atr"])
        or pd.isna(closed["atr_sma"])
    ):
        return None

    close = float(closed["close"])
    rsi = float(closed["rsi"])
    ema_fast = float(closed["ema_fast"])
    ema_slow = float(closed["ema_slow"])
    atr = float(closed["atr"])
    atr_sma = float(closed["atr_sma"])

    trend_ok = ema_fast > ema_slow and close > ema_fast
    momentum_ok = settings.rsi_lo <= rsi <= settings.rsi_hi
    volatility_ok = atr > atr_sma
    long_setup = trend_ok and momentum_ok and volatility_ok
    long_entry = long_setup and position_side == "flat"

    return BarSignals(
        timestamp=closed["timestamp"],
        close=close,
        rsi=rsi,
        ema_fast=ema_fast,
        ema_slow=ema_slow,
        atr=atr,
        atr_sma=atr_sma,
        trend_ok=trend_ok,
        momentum_ok=momentum_ok,
        volatility_ok=volatility_ok,
        long_setup=long_setup,
        long_entry=long_entry,
    )


def infer_exit_reason(
    exit_price: float,
    stop_price: float | None,
    limit_price: float | None,
) -> str:
    """Heurística para journal cuando la posición cierra por bracket en exchange."""
    if stop_price is not None and limit_price is not None:
        dist_sl = abs(exit_price - stop_price)
        dist_tp = abs(exit_price - limit_price)
        if dist_sl < dist_tp:
            return "stop_loss"
        if dist_tp < dist_sl:
            return "take_profit"
    if stop_price is not None and exit_price <= stop_price * 1.002:
        return "stop_loss"
    if limit_price is not None and exit_price >= limit_price * 0.998:
        return "take_profit"
    return "bracket_exit"
