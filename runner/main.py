"""Bucle principal: vela cerrada → señales → órdenes (long only, bracket SL/TP)."""

from __future__ import annotations

import argparse
import sys
import time

import structlog

from config.settings import Settings, load_settings
from exchange.client import BinanceFuturesClient
from runner.candle_scheduler import closed_candle_open_ms, ts_to_ms
from runner.trading_journal import record_close, record_open
from state.journal import TradeJournal
from state.store import BotState, StateStore
from strategy.signals import BarSignals, bracket_prices, compute_signals, infer_exit_reason

structlog.configure(
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer(),
    ],
)
log = structlog.get_logger(__name__)


def setup_logging(level: str) -> None:
    import logging

    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO))


def _reset_flat_state(state: BotState) -> None:
    state.position_side = "flat"
    state.entry_price = 0.0
    state.entry_atr = 0.0
    state.active_stop_price = None
    state.active_limit_price = None


def reconcile_state(
    client: BinanceFuturesClient,
    state: BotState,
    journal: TradeJournal,
    store: StateStore,
    dry_run: bool,
    candle_ts: str | None,
) -> BotState:
    pos = client.fetch_position()
    side = pos["side"]
    mark = client.fetch_mark_price()

    if side == "flat":
        if state.position_side == "long" and state.open_trade_side:
            reason = infer_exit_reason(
                mark,
                state.active_stop_price,
                state.active_limit_price,
            )
            record_close(journal, state, mark, reason, dry_run, candle_ts)
            log.info("position_closed_externally", reason=reason, exit_price=mark)
        _reset_flat_state(state)
        if not dry_run:
            client.cancel_bot_exit_orders(dry_run=False)
        return state

    state.position_side = side
    if pos["entry_price"] > 0:
        state.entry_price = pos["entry_price"]
    return state


def process_bar(
    client: BinanceFuturesClient,
    settings: Settings,
    state: BotState,
    signals: BarSignals,
    store: StateStore,
    journal: TradeJournal,
) -> None:
    dry = settings.dry_run
    candle_ts = str(signals.timestamp)
    pos = client.fetch_position()
    position_side = pos["side"]
    state.position_side = position_side

    if signals.long_entry and position_side == "flat":
        qty = client.calc_order_quantity()
        if qty is None:
            log.warning("long_entry_skip", reason="quantity_too_small")
            store.save(state)
            return

        client.open_market("long", qty, dry)
        if not dry:
            time.sleep(1)
            pos = client.fetch_position()

        entry = pos["entry_price"] or signals.close
        entry_atr = signals.atr
        stop_price, limit_price = bracket_prices(
            entry,
            entry_atr,
            settings.sl_mult,
            settings.tp_mult,
        )

        state.position_side = "long"
        state.entry_price = entry
        state.entry_atr = entry_atr
        state.active_stop_price = stop_price
        state.active_limit_price = limit_price

        record_open(
            journal,
            state,
            "long",
            qty,
            entry,
            entry_atr,
            dry,
            candle_ts,
            stop_price=stop_price,
            limit_price=limit_price,
        )

        if stop_price is not None and limit_price is not None:
            client.place_bracket_exits(
                "long", stop_price, limit_price, qty, dry
            )

        log.info(
            "long_entry",
            price=entry,
            atr=entry_atr,
            stop=stop_price,
            limit=limit_price,
            trend_ok=signals.trend_ok,
            momentum_ok=signals.momentum_ok,
            volatility_ok=signals.volatility_ok,
        )

    store.save(state)


def run_loop(env_file: str | None) -> None:
    settings = load_settings(env_file)
    setup_logging(settings.log_level)
    store = StateStore(settings.state_path)
    state = store.load()
    journal = TradeJournal(
        settings.journal_path,
        bot_id=settings.state_path.stem,
        symbol=settings.symbol,
        interval=settings.interval,
    )
    client = BinanceFuturesClient(settings)

    log.info(
        "iniciando",
        symbol=settings.symbol,
        interval=settings.interval,
        demo=settings.binance_use_demo,
        dry_run=settings.dry_run,
        allocated_capital_usdt=settings.bot_allocated_capital_usdt,
        capital_pct=settings.capital_pct,
        journal=str(settings.journal_path),
        sizing_mode="allocated"
        if settings.uses_allocated_capital()
        else "wallet_share",
    )

    client.connect()
    client.ping()
    state = reconcile_state(client, state, journal, store, settings.dry_run, None)
    store.save(state)

    while True:
        try:
            closed_ms = closed_candle_open_ms(None, settings.interval)
            if state.last_processed_candle_ms == closed_ms:
                time.sleep(settings.poll_interval_sec)
                continue

            limit = settings.min_bars_required() + settings.klines_buffer
            df = client.fetch_ohlcv_df(limit)
            pos = client.fetch_position()
            signals = compute_signals(df, settings, pos["side"])

            if signals is None:
                log.debug("esperando_datos", bars=len(df))
                time.sleep(settings.poll_interval_sec)
                continue

            candle_ms = ts_to_ms(signals.timestamp)
            if state.last_processed_candle_ms == candle_ms:
                time.sleep(settings.poll_interval_sec)
                continue

            candle_ts = str(signals.timestamp)
            log.info(
                "vela_cerrada",
                timestamp=candle_ts,
                rsi=round(signals.rsi, 2),
                close=signals.close,
                long_setup=signals.long_setup,
                long_entry=signals.long_entry,
                trend_ok=signals.trend_ok,
                momentum_ok=signals.momentum_ok,
                volatility_ok=signals.volatility_ok,
            )

            state = reconcile_state(
                client, state, journal, store, settings.dry_run, candle_ts
            )
            process_bar(client, settings, state, signals, store, journal)
            state.last_processed_candle_ms = candle_ms
            store.save(state)

        except KeyboardInterrupt:
            log.info("detenido_por_usuario")
            break
        except Exception:
            log.exception("error_bucle")
            time.sleep(settings.poll_interval_sec)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Trend + RSI + ATR Binance Futures Bot (long only)"
    )
    parser.add_argument(
        "--env",
        type=str,
        default=None,
        help="Ruta al archivo .env (ej. .env.eth4h)",
    )
    args = parser.parse_args()
    try:
        run_loop(args.env)
    except FileNotFoundError as e:
        log.error("config_error", error=str(e))
        sys.exit(1)
    except ValueError as e:
        log.error("config_error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
