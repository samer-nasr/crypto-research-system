# Project Documentation

## 1. PROJECT OVERVIEW
This system is a comprehensive backtesting and evaluation engine for cryptocurrency trading strategies. It solves the problem of rapidly testing various trading logics (mean reversion, momentum, breakouts) against historical price data without needing to write custom code for each strategy. Strategies are defined flexibly in JSON, stored in MongoDB, and evaluated by the system.

## 2. ARCHITECTURE
The system operates as a pipeline:
**MongoDB** (Data Storage) → **Data Loader** (Fetches candles) → **Indicators** (Calculates EMA, RSI, MACD) → **Strategy Executor** (Evaluates JSON conditions to generate BUY/SELL signals) → **Backtester** (Simulates trades, calculates profits/losses) → **API** (Exposes functionality and stores results) → **UI** (Jinja2 templates for visual review).

## 3. DIRECTORY STRUCTURE
- `crypto/api/api.py`: FastAPI application, endpoints, and web dashboard logic.
- `crypto/config/config.py`: Centralized configuration (Mongo URI, DB name, collections).
- `crypto/src/data/data_loader.py`: Fetches raw candlestick data from MongoDB and prepares it for analysis.
- `crypto/src/indicators/indicators.py`: Contains technical indicator algorithms (EMA, RSI).
- `crypto/src/strategy/strategy_executor.py`: Translates JSON entry/exit conditions into actionable trading signals.
- `crypto/src/backtester/backtester.py`: Processes signals against price data, managing simulated trades and risk (stop loss/take profit).
- `crypto/requirements.txt`: Python dependencies.

## 4. DATA FLOW
1. A user requests to run a strategy via the API.
2. The API fetches the strategy definition from MongoDB.
3. `data_loader.py` retrieves historical candles and applies `indicators.py` to calculate metrics (EMA, RSI, MACD).
4. `strategy_executor.py` iterates through candles, checking the strategy's conditions to emit BUY and SELL signals.
5. `backtester.py` uses the signals to simulate trading, logging entry/exit times, prices, and calculating metrics like win rate and profit.
6. The API stores the run metrics and trade history in MongoDB and returns the summary to the user.

## 5. STRATEGY SYSTEM
Strategies are defined as JSON objects stored in MongoDB.
**Structure:**
- `name`: Strategy title
- `entry_conditions` / `exit_conditions`: Lists of condition objects.
- `risk`: Dictionary containing `stop_loss_pct` and `take_profit_pct`.

**Conditions:**
Each condition requires:
- `field`: The indicator or price to evaluate.
- `operator`: The comparison type (`>`, `<`, `crosses_above`, `crosses_below`).
- `value` (static number) or `value_field` (dynamic indicator to compare against).

## 6. BACKTESTING ENGINE
The engine iterates through the provided candles and signals.
- **Execution:** Trades are simulated on the `close_price` of the candle where a signal is emitted.
- **Risk Management:** During an active position, it checks the candle's `low_price` against the `stop_loss_pct` and `high_price` against the `take_profit_pct`.
- **Intra-candle Logic:** It assumes worst-case or best-case execution within the candle if a threshold is hit before the close.

## 7. API ENDPOINTS
- `GET /`: Dashboard UI showing strategy summaries and run history.
- `POST /run-all`: Iterates through all strategies in the database and runs a backtest for each.
- `POST /run-strategy`: Runs a specific strategy (JSON payload: `strategy_id`, `symbol`, `interval`, `limit`).
- `POST /run-strategy-form`: Form endpoint for running a strategy from the UI.
- `GET /results`: Fetches raw backtest run history, filterable by strategy/symbol.

## 8. DATABASE DESIGN
- **strategies**: Stores the JSON definitions of trading strategies.
- **backtest_runs**: Stores the aggregate metrics (score, win rate, total profit) of a single backtest execution.
- **trades**: Stores the individual trades executed during a backtest, linked to the `run_id`.
- **binance_data_ai**: Raw candlestick data.

## 9. CURRENT LIMITATIONS
- **Intra-candle Granularity:** The backtester uses High/Low prices to trigger Stop Loss/Take Profit. It may inaccurately assume which hit first if both are breached in the same candle.
- **Slippage and Fees:** Currently, trading fees and slippage are not factored into profitability calculations.
- **Data Dependency:** The system relies on pre-populated MongoDB data; it does not currently pull live data from exchanges.

## 10. HOW TO RUN THE PROJECT
1. Ensure MongoDB is running and accessible at the URI specified in `crypto/config/config.py`.
2. Install dependencies: `pip install -r crypto/requirements.txt`.
3. Start the API from the root folder: `uvicorn crypto.api.api:app --host 0.0.0.0 --port 8000`.
4. Access the dashboard at `http://localhost:8000/`.