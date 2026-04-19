# Crypto Trading Strategy Backtester

This project is a backtesting engine and API for cryptocurrency trading strategies. It fetches historical data, calculates indicators, evaluates strategies defined in JSON, and simulates trades to compute performance metrics.

## Features
- Custom strategy definitions in JSON format
- Automatic calculation of technical indicators (EMA, RSI, MACD, etc.)
- Backtesting engine to evaluate profitability, win rate, and score
- FastAPI backend serving endpoints and a web dashboard

## How to Run

1. **Install Dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Run the API:**
   From the `crypto` directory, run:
   ```bash
   uvicorn api.api:app --host 0.0.0.0 --port 8000 --reload
   ```

3. **Access the Dashboard:**
   Open a browser and navigate to `http://localhost:8000/`.

## Directory Structure
- `api/` - FastAPI endpoints and web routes
- `config/` - Configuration settings for the database
- `src/` - Core logic
  - `data/` - Fetching and processing candlestick data
  - `indicators/` - Calculating technical indicators
  - `strategy/` - Evaluating entry/exit logic against data
  - `backtester/` - Simulating trades based on strategy signals
- `docs/` - Detailed project documentation