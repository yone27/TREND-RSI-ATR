# Bot Trend + RSI + ATR (Binance USDT-M Futures)

Bot en Python que replica la estrategia Pine **Trend + RSI + ATR (4H long)**: tendencia EMA rápida/lenta, RSI en banda, filtro de volatilidad ATR > SMA(ATR), solo **long**, salida con **SL y TP fijos** en múltiplos del ATR de la vela de entrada.

Un **proceso por par y timeframe** (ETH 4h, BNB 1d, SOL 4h en terminales separadas).

## Requisitos

- Python 3.11+
- Cuenta Binance con **Futures** y API key con permiso de trading
- Para pruebas: [Binance Demo Trading](https://demo.binance.com)

## Instalación

```powershell
cd c:\Users\Yonex\OneDrive\Desktop\TREND-RSI-ATR
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Configuración

Copia las plantillas y edita con tus claves (nunca las subas a git):

```powershell
copy env.example.eth4h .env.eth4h
copy env.example.bnb1d .env.bnb1d
copy env.example.sol4h .env.sol4h
```

| Variable | Descripción |
|----------|-------------|
| `BINANCE_USE_DEMO` | `true` → demo-fapi |
| `SYMBOL` / `INTERVAL` | Par y vela |
| `CAPITAL_PCT` | % del capital base por operación (Pine: 40) |
| `BOT_ALLOCATED_CAPITAL_USDT` | Capital fijo del bot (recomendado con varios bots) |
| `FAST_EMA_LENGTH` / `SLOW_EMA_LENGTH` | 21 / 89 |
| `RSI_LO` / `RSI_HI` | Banda 55–75 |
| `ATR_SMA_LENGTH` | SMA del ATR (20) |
| `SL_MULT` / `TP_MULT` | Stop 2.5× ATR, TP 4× ATR |
| `DRY_RUN` | `true` = solo logs, sin órdenes |
| `STATE_FILE` | JSON único por instancia |

Cada bot debe usar un `STATE_FILE` distinto (p. ej. `state/ethusdt_4h.json`).

## Estrategia (resumen)

**Entrada long** (vela cerrada, posición flat):

- `EMA_fast > EMA_slow` y `close > EMA_fast`
- `RSI_LO <= RSI <= RSI_HI`
- `ATR > SMA(ATR)`

**Salida:** al abrir, SL = entrada − `SL_MULT × ATR_entrada`, TP = entrada + `TP_MULT × ATR_entrada` (órdenes `STOP_MARKET` + `TAKE_PROFIT_MARKET` en Binance).

## Ejecución

```powershell
.\.venv\Scripts\Activate.ps1

.\scripts\run.ps1 -EnvFile .env.eth4h
.\scripts\run.ps1 -EnvFile .env.bnb1d
.\scripts\run.ps1 -EnvFile .env.sol4h
```

O directamente:

```powershell
python -m runner.main --env .env.eth4h
```

## Dashboard

```powershell
python -m streamlit run dashboard/app.py
```

Abre `http://localhost:8501`.

## Estructura

```
config/       settings desde .env
strategy/     indicadores y señales
exchange/     cliente ccxt + bracket SL/TP
runner/       bucle principal
state/        JSON + journal JSONL
dashboard/    Streamlit
scripts/      run.ps1
```

## Limitaciones vs TradingView

- Comisiones, slippage y **funding** reales no están en el Pine
- El bot entra con **market** tras detectar la vela cerrada; Pine puede simular fill en el **open** de la vela siguiente
- Binance no replica un OCO idéntico a `strategy.exit`; al cerrar la posición se cancelan las órdenes restantes del bot
- Validar `TAKE_PROFIT_MARKET` en demo antes de producción

## Checklist

1. `DRY_RUN=true` 24–48 h y comparar señales con el gráfico TV
2. Demo con `DRY_RUN=false` en un par (recomendado ETH 4h)
3. `CAPITAL_PCT` y apalancamiento conservadores (`LEVERAGE=1`)












cd c:\Users\Yonex\OneDrive\Desktop\TREND-RSI-ATR
.\.venv\Scripts\Activate.ps1 

pip install -r requirements.txt


copy env.example.eth4h .env.eth4h

.\scripts\run.ps1 -EnvFile .env.eth4h
.\scripts\run.ps1 -EnvFile .env.bnb1d
.\scripts\run.ps1 -EnvFile .env.sol4h


python -m streamlit run dashboard/app.py --server.port 8502
