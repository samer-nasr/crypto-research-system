# 1. PROJECT OVERVIEW

This system is a comprehensive quantitative trading strategy backtesting and evaluation engine. It allows researchers and traders to rapidly define, test, and analyze various trading logics (such as mean reversion, trend following, momentum, and breakouts) against historical cryptocurrency price data without the need to write custom Python code for every new strategy.

The core problem it solves is the bottleneck in strategy discovery. By externalizing strategy logic into flexible JSON documents stored in MongoDB, the system creates a modular environment where new ideas can be quickly prototyped and tested against pre-calculated indicators.

**Current Capabilities:**
- JSON-based declarative strategy definitions.
- Automated calculation of key technical indicators (EMA, RSI, MACD).
- Robust backtesting engine with realistic intra-candle risk management (Stop Loss / Take Profit).
- FastAPI backend serving endpoints for execution and data retrieval.
- Web-based UI dashboard for visualizing strategy performance and trade logs.

**Future Direction:**
The system is designed to evolve into a full-scale **Strategy Discovery Platform**. This will involve integrating machine learning models for signal generation, sentiment analysis from external feeds, and ultimately, bridging the gap between backtesting and live trading execution.

---

# 2. SYSTEM ARCHITECTURE

The system is built on a modular pipeline architecture that clearly separates data storage, processing, execution, and presentation.

### Pipeline Flow:
1. **MongoDB**: Acts as the central repository for both raw candlestick data (`binance_data_ai`) and declarative strategy rules (`strategies`).
2. **Python Engine**:
   - **Data Loader**: Fetches raw data from MongoDB and prepares it for analysis.
   - **Indicators**: Calculates necessary technical metrics (EMA, RSI, MACD) on the loaded data.
   - **Strategy Executor**: Parses JSON strategies and evaluates entry/exit conditions against the indicator data to generate trade signals.
   - **Backtester**: Simulates trades based on signals, enforces risk management, and calculates performance metrics.
3. **FastAPI**: The web framework that exposes the engine's capabilities via RESTful endpoints and handles orchestrating the pipeline.
4. **UI Dashboard**: Jinja2-rendered HTML templates that consume FastAPI endpoints to display summaries and detailed run logs.

### Future Architectural Integrations:
- **ML Integration**: Neural networks and ensemble models will be introduced as advanced indicator inputs or standalone strategy engines.
- **Sentiment Integration**: NLP analysis of news and social media will be fed into the pipeline as supplementary data features.
- **Laravel Execution Layer**: An external Laravel-based system is planned to handle live order execution, API key management, and multi-tenant user access, using this Python engine purely as a signal generator.

---

# 3. DIRECTORY STRUCTURE

The project is logically organized into distinct modules:

- **`src/`**: The core Python engine.
  - **`data/`**: Contains `data_loader.py` for fetching and formatting MongoDB data.
  - **`indicators/`**: Contains `indicators.py` for mathematical calculation of technical indicators.
  - **`strategy/`**: Contains `strategy_executor.py` for parsing JSON conditions and generating signals.
  - **`backtester/`**: Contains `backtester.py` for simulating market execution and calculating metrics.
- **`api/`**: Contains `api.py`, the FastAPI application defining all HTTP routes and orchestrating the `src` modules.
- **`config/`**: Contains `config.py` for centralized configuration, such as database URIs and collection names.
- **`docs/`**: Project documentation, including planning artifacts, walkthroughs, and this full system overview.
- **`templates/`**: HTML files (Jinja2) for the web UI dashboard.
- **`static/`**: Static assets (CSS, JS, images) for the web UI.

---

# 4. DATA FLOW (STEP BY STEP)

1. **Storage**: Raw candlestick data and strategy definitions reside in MongoDB.
2. **Data Loading**: When a run is initiated, `data_loader.py` fetches the requested historical candles for a specific symbol and interval.
3. **Indicator Calculation**: The data loader passes the raw candles through `indicators.py` to append calculated metrics (e.g., `ema_12`, `rsi_14`, `macd`, `histogram`) to each candle dictionary.
4. **Signal Generation**: `strategy_executor.py` takes the enriched candles and the JSON strategy definition. It iterates through the timeline, evaluating the conditions. If entry conditions are met, it emits a `BUY` signal. If exit conditions are met while in a position, it emits a `SELL` signal.
5. **Backtesting**: `backtester.py` receives the signals and the enriched candles. It simulates opening and closing trades, actively checking High/Low prices against defined Stop Loss and Take Profit percentages.
6. **Persistence**: The backtester calculates final metrics (Profit, Win Rate, Score). The API layer saves the overall run summary to the `backtest_runs` collection and individual trades to the `trades` collection.
7. **API Response**: The API returns the run ID and metrics as a JSON response.
8. **UI Display**: The Jinja2 templates query the database to display aggregated strategy summaries and detailed historical run data on the dashboard.

---

# 5. STRATEGY SYSTEM

The most powerful feature of the engine is the ability to define strategies via JSON without altering Python code.

Strategies consist of `entry_conditions` and `exit_conditions` (lists of rules) and a `risk` profile.

### Supported Operators:
- `>` : Strictly greater than.
- `<` : Strictly less than.
- `crosses_above`: The previous value was `<=`, and the current value is `>`.
- `crosses_below`: The previous value was `>=`, and the current value is `<`.

### Evaluation Logic:
- **Entries**: ALL conditions in the `entry_conditions` list must be `True` simultaneously to trigger a `BUY`.
- **Exits**: ANY single condition in the `exit_conditions` list evaluating to `True` will trigger a `SELL`.

### Example Strategy JSON:
```json
{
  "name": "EMA Crossover Strategy",
  "entry_conditions": [
    {"field": "ema_12", "operator": "crosses_above", "value_field": "ema_26"}
  ],
  "exit_conditions": [
    {"field": "ema_12", "operator": "crosses_below", "value_field": "ema_26"}
  ],
  "risk": {
    "stop_loss_pct": 5,
    "take_profit_pct": 10
  }
}
```

---

# 6. CURRENT BEST STRATEGY

**Strategy ID**: `momentum_hist_v3_exit` (Dynamic Exit)

### Logic
- **Entry**: 
  - `histogram` crosses_above 0 
  - AND `close_price` > `ema_12`
- **Exit**: 
  - `histogram` crosses_below 0 
  - OR `rsi_14` crosses_above 70
- **Risk**: 5% Stop Loss, 10% Take Profit.

### Why It Works:
This strategy successfully captures MACD momentum shifts while ensuring the short-term trend is bullish (price above short EMA). The critical innovation is the dynamic exit: it secures profits early if the market becomes overextended (RSI > 70) before waiting for the lagging MACD histogram to cross back below zero.

### Current Performance (Approximate based on BTC 1d tests):
- **Total Profit**: ~40.7%
- **Win Rate**: ~42.3%
- **Trades Executed**: ~52
- **System Score**: ~32.05

---

# 7. BACKTESTING ENGINE

The backtester processes the signals generated by the strategy executor to simulate market reality.

### Execution Logic:
- **Opening Trades**: When a `BUY` signal is received, a long position is opened at the `close_price` of the candle where the signal occurred.
- **Risk Management**: During an active position, the engine evaluates every subsequent candle. It checks the candle's `low_price` to see if the Stop Loss was breached, and the `high_price` to see if the Take Profit was hit.
- **Intra-candle Handling**: If a candle's range breaches *both* the SL and TP limits, the engine must make an assumption. Currently, it adopts a conservative approach or processes based on high/low sequences if available.
- **Closing Trades**: Trades are closed by hitting SL/TP limits, or by receiving a `SELL` signal from the strategy logic (executed at that candle's `close_price`).

### Limitations:
- The assumption of fill prices at exact `close_price` or exact SL/TP limits without slippage.

---

# 8. API ENDPOINTS

- **`GET /`**
  - **Purpose**: Renders the web UI dashboard.
  - **Inputs**: Optional query params (`strategy_id`, `symbol`, `sort_by`).
  - **Outputs**: HTML page populated with aggregated summaries and detailed run data from MongoDB.

- **`POST /run-strategy`**
  - **Purpose**: Executes a backtest for a single strategy.
  - **Inputs**: JSON payload `{"strategy_id": "...", "symbol": "BTCUSDT", "interval": "1d", "limit": 2000}`.
  - **Outputs**: JSON object containing `run_id` and calculated `metrics` (profit, win rate, etc.).

- **`POST /run-all`**
  - **Purpose**: Iterates through all strategies in the database and runs a backtest for each.
  - **Inputs**: None.
  - **Outputs**: Redirects to the dashboard (`GET /`) after completion.

- **`GET /results`**
  - **Purpose**: API endpoint to fetch raw historical run data.
  - **Inputs**: Optional query params for filtering (`strategy_id`, `symbol`, `interval`).
  - **Outputs**: JSON array of backtest run documents.

---

# 9. DATABASE STRUCTURE

The system relies on MongoDB, structured into specific collections:

- **`binance_data_ai`**: Stores the raw historical candlestick data fetched from exchanges.
- **`strategies`**: Stores the JSON definitions of all trading strategies.
- **`backtest_runs`**: Stores the aggregate summary metrics of a completed backtest execution.
- **`trades`**: Stores the individual historical trades generated during a backtest run, linked via `run_id` to `backtest_runs`.

---

# 10. HOW TO RUN THE PROJECT

**Prerequisites:** Python 3.9+, MongoDB instance.

1. **Clone the project repository.**
2. **Create a virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: .\venv\Scripts\activate
   ```
3. **Install requirements:**
   ```bash
   pip install -r requirements.txt
   ```
4. **Configure MongoDB:**
   - Open `config/config.py`.
   - Update `MONGO_URI` to point to your MongoDB instance (e.g., `mongodb://192.168.0.130:27017/` or `localhost`).
5. **Run the API server:**
   From the project root directory:
   ```bash
   uvicorn api.api:app --host 0.0.0.0 --port 8000
   ```
6. **Access the Dashboard:**
   Open a web browser and navigate to `http://127.0.0.1:8000`.

---

# 11. CURRENT LIMITATIONS

- **No Trading Fees or Slippage**: Currently, profitability calculations assume perfect execution without exchange fees or bid/ask spread slippage, resulting in overly optimistic profit metrics.
- **Asset Testing Scope**: Testing has primarily been optimized and validated against BTC on a 1-day interval.
- **No Live Execution**: The system is currently a research backtester only; it cannot place live orders on exchanges.
- **No ML Integration Yet**: The architecture supports it, but machine learning predictive models are not yet implemented.

---

# 12. NEXT STEPS (IMPORTANT)

The roadmap for advancing the system includes:

1. **Implement Realistic Costs**: Add trading fees and slippage models to the backtester for realistic profitability.
2. **Expanded Testing**: Run automated test suites across multiple symbols (ETH, SOL, etc.) and lower timeframes (1h, 4h).
3. **Machine Learning Integration**: Develop ML pipelines to feed predictive data directly into `data_loader.py` for use in strategies.
4. **Sentiment Integration**: Connect external APIs (Twitter, News) to create sentiment indicators.
5. **Signal Generation API**: Create a `/signal` endpoint that evaluates the *current* live candle and returns `BUY/SELL/HOLD` instructions for external systems.
6. **Live Trading Integration**: Connect the signal output to the planned external Laravel execution layer to automate real-money trading.

---

# 13. SYSTEM DESIGN PRINCIPLES

- **Modular Design**: Components (Data, Indicators, Strategy, Backtester, API) are decoupled. You can swap out the backtester or indicator logic without breaking the API.
- **Separation of Concerns**: Python handles heavy data processing and backtesting math, MongoDB handles state and definitions, FastAPI handles routing, and Jinja/HTML handles presentation.
- **Strategy-Driven Architecture**: The core logic is defined via data (JSON in MongoDB) rather than hardcoded logic loops, enabling infinite permutations without code deployment.
- **Extensibility**: Designed to easily accommodate new technical indicators or entirely new data sources (like ML predictions) by simply adding a function in `indicators.py` and referencing it in a strategy JSON.
