from fastapi import FastAPI, HTTPException, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from pymongo import MongoClient
from bson.objectid import ObjectId
import sys
import os
from datetime import datetime
from typing import Optional

# Add src to path so we can import modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from config.config import MONGO_URI, DB_NAME, STRATEGIES_COLLECTION, BACKTEST_RUNS_COLLECTION, TRADES_COLLECTION
from src.data.data_loader import load_candles
from src.strategy.strategy_executor import evaluate_strategy
from src.backtester.backtester import run_backtest

app = FastAPI()
templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), '../templates'))

# MongoDB connection
client = MongoClient(MONGO_URI)
db = client[DB_NAME]

# Collections
strategies_collection = db[STRATEGIES_COLLECTION]
backtest_runs_collection = db[BACKTEST_RUNS_COLLECTION]
trades_collection = db[TRADES_COLLECTION]

class RunStrategyRequest(BaseModel):
    strategy_id: str
    symbol: str = "BTCUSDT"
    interval: str = "1d"
    limit: int = 2000

@app.get("/")
def read_root(request: Request, strategy_id: Optional[str] = None, symbol: Optional[str] = None, sort_by: Optional[str] = "score"):
    query = {}
    if strategy_id:
        query["strategy_id"] = strategy_id
    if symbol:
        query["symbol"] = symbol

    runs = list(backtest_runs_collection.find(query, {"_id": 0}))
    
    if sort_by == "profit":
        runs.sort(key=lambda x: x.get("metrics", {}).get("total_profit_pct", -float("inf")), reverse=True)
    elif sort_by == "win_rate":
        runs.sort(key=lambda x: x.get("metrics", {}).get("win_rate", -float("inf")), reverse=True)
    else: # Default to score
        runs.sort(key=lambda x: x.get("metrics", {}).get("score", -float("inf")), reverse=True)

    # Group by strategy
    strategy_summary = {}
    for run in runs:
        sid = run.get("strategy_id")
        metrics = run.get("metrics", {})
        if not sid: continue
        
        if sid not in strategy_summary:
            strategy_summary[sid] = {
                "strategy_id": sid,
                "runs_count": 0,
                "total_profit": 0.0,
                "total_win_rate": 0.0,
                "best_score": -float('inf'),
                "worst_score": float('inf')
            }
            
        summary = strategy_summary[sid]
        summary["runs_count"] += 1
        summary["total_profit"] += metrics.get("total_profit_pct", 0)
        summary["total_win_rate"] += metrics.get("win_rate", 0)
        
        score = metrics.get("score", 0)
        if score > summary["best_score"]:
            summary["best_score"] = score
        if score < summary["worst_score"]:
            summary["worst_score"] = score

    # Calculate averages and format
    summary_list = []
    for sid, data in strategy_summary.items():
        if data["runs_count"] > 0:
            data["avg_profit"] = data["total_profit"] / data["runs_count"]
            data["avg_win_rate"] = data["total_win_rate"] / data["runs_count"]
        else:
            data["avg_profit"] = 0
            data["avg_win_rate"] = 0
        summary_list.append(data)
        
    summary_list.sort(key=lambda x: x["best_score"], reverse=True)
        
    return templates.TemplateResponse(request=request, name="index.html", context={"request": request, "results": runs, "summary": summary_list})

@app.post("/run-all")
def run_all_strategies():
    strategies = list(strategies_collection.find({}))
    for strat in strategies:
        try:
            req = RunStrategyRequest(strategy_id=str(strat["_id"]))
            run_strategy(req)
        except Exception as e:
            print(f"Error running strategy {strat['_id']}: {e}")
    return RedirectResponse(url="/", status_code=303)

@app.post("/run-strategy-form")
def run_strategy_form(
    strategy_id: str = Form(...),
    symbol: str = Form("BTCUSDT"),
    interval: str = Form("1d")
):
    req = RunStrategyRequest(strategy_id=strategy_id, symbol=symbol, interval=interval)
    run_strategy(req)
    return RedirectResponse(url="/", status_code=303)

@app.get("/test-db")
def test_db():
    count = strategies_collection.count_documents({})
    return {"strategies_count": count}

@app.post("/run-strategy")
def run_strategy(req: RunStrategyRequest):
    try:
        strategy_id = ObjectId(req.strategy_id)
    except:
        strategy_id = req.strategy_id

    strategy = strategies_collection.find_one({"_id": strategy_id})
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    try:
        candles = load_candles(limit=req.limit, symbol=req.symbol, interval=req.interval)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error loading candles: {str(e)}")

    if not candles:
        raise HTTPException(status_code=404, detail="No candles found for given symbol and interval")

    try:
        signals = evaluate_strategy(candles, strategy)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error evaluating strategy: {str(e)}")

    try:
        results = run_backtest(candles, signals, strategy.get("risk", {}))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error running backtest: {str(e)}")

    trade_history = results.pop("trade_history", [])

    run_doc = {
        "strategy_id": req.strategy_id,
        "symbol": req.symbol,
        "interval": req.interval,
        "limit": req.limit,
        "executed_at": datetime.utcnow(),
        "metrics": results
    }

    run_insert_result = backtest_runs_collection.insert_one(run_doc)
    run_id = str(run_insert_result.inserted_id)

    if trade_history:
        trades_to_insert = []
        for trade in trade_history:
            trade_doc = trade.copy()
            trade_doc["run_id"] = run_id
            trade_doc["strategy_id"] = req.strategy_id
            trades_to_insert.append(trade_doc)
        
        trades_collection.insert_many(trades_to_insert)

    return {
        "run_id": run_id,
        "metrics": results
    }

@app.get("/results")
def get_results(
    strategy_id: Optional[str] = None,
    symbol: Optional[str] = None,
    interval: Optional[str] = None,
    sort_by: Optional[str] = None
):
    query = {}
    if strategy_id:
        query["strategy_id"] = strategy_id
    if symbol:
        query["symbol"] = symbol
    if interval:
        query["interval"] = interval

    runs = list(backtest_runs_collection.find(query, {"_id": 0}))
    
    if sort_by == "profit":
        runs.sort(key=lambda x: x.get("metrics", {}).get("total_profit_pct", -float("inf")), reverse=True)
    elif sort_by == "win_rate":
        runs.sort(key=lambda x: x.get("metrics", {}).get("win_rate", -float("inf")), reverse=True)
    elif sort_by == "score":
        runs.sort(key=lambda x: x.get("metrics", {}).get("score", -float("inf")), reverse=True)
        
    return {"results": runs}

@app.get("/signal")
def get_signal(
    strategy_id: str = "momentum_hist_v3_exit",
    symbol: str = "BTCUSDT",
    interval: str = "1d",
    limit: int = 200
):
    try:
        strat_id = ObjectId(strategy_id)
    except:
        strat_id = strategy_id

    strategy = strategies_collection.find_one({"_id": strat_id})
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    try:
        candles = load_candles(limit=limit, symbol=symbol, interval=interval, sort_desc=True)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error loading candles: {str(e)}")

    if not candles:
        raise HTTPException(status_code=404, detail="No candles found")

    try:
        signals = evaluate_strategy(candles, strategy)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error evaluating strategy: {str(e)}")

    latest_candle = candles[-1]
    latest_index = len(candles) - 1
    
    current_signal = "HOLD"
    reason = "no new signal"
    last_signal_data = None
    
    if signals:
        last_signal_data = signals[-1]
        if last_signal_data["index"] == latest_index:
            current_signal = last_signal_data["signal"]
            reason = "latest candle matched entry/exit conditions"
            
    # Format time
    latest_time = latest_candle.get("open_time")
    if hasattr(latest_time, "isoformat"):
        latest_time = latest_time.isoformat()
    
    first_time = candles[0].get("open_time")
    if hasattr(first_time, "isoformat"):
        first_time = first_time.isoformat()
        
    if last_signal_data and hasattr(last_signal_data.get("time"), "isoformat"):
         last_signal_data["time"] = last_signal_data["time"].isoformat()

    return {
        "strategy_id": strategy_id,
        "symbol": symbol,
        "interval": interval,
        "signal": current_signal,
        "price": latest_candle.get("close_price"),
        "time": latest_time,
        "reason": reason,
        "last_signal": last_signal_data,
        "latest_candle_time": latest_time,
        "latest_candle_price": latest_candle.get("close_price"),
        "data_window_start": first_time,
        "data_window_end": latest_time
    }

@app.get("/api/paper-test")
def api_paper_test(
    strategy_id: str = "momentum_hist_v3_exit",
    symbol: str = "BTCUSDT",
    interval: str = "1d",
    days: int = 30,
    initial_balance: float = 1000.0,
    warmup_candles: int = 200
):
    try:
        strat_id = ObjectId(strategy_id)
    except:
        strat_id = strategy_id

    strategy = strategies_collection.find_one({"_id": strat_id})
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    limit = warmup_candles + days
    try:
        candles = load_candles(limit=limit, symbol=symbol, interval=interval, sort_desc=True)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error loading candles: {str(e)}")

    if not candles:
        raise HTTPException(status_code=404, detail="No candles found")

    total_candles_loaded = len(candles)
    actual_days = min(days, max(0, total_candles_loaded - warmup_candles))
    target_indices = range(total_candles_loaded - actual_days, total_candles_loaded) if actual_days > 0 else []
    
    balance = float(initial_balance)
    position_size = 0.0
    open_position = False
    
    total_trades = 0
    winning_trades = 0
    losing_trades = 0
    
    daily_results = []
    
    for i in target_indices:
        c = candles[i]
        
        start_idx = max(0, i - warmup_candles + 1)
        window = candles[start_idx : i + 1]
        
        sig = "HOLD"
        try:
            signals = evaluate_strategy(window, strategy)
            if signals:
                last_sig = signals[-1]
                if last_sig["index"] == len(window) - 1:
                    sig = last_sig["signal"]
        except:
            pass
        
        close_price = c.get("close_price", 0)
        c_time = c.get("open_time")
        if hasattr(c_time, "isoformat"):
            c_time = c_time.isoformat()
            
        action_taken = "HOLD"
        realized_pnl = 0.0
        
        if sig == "BUY":
            if not open_position:
                position_size = balance / close_price
                balance = 0.0
                open_position = True
                action_taken = "BUY_EXECUTED"
                c["entry_price"] = close_price 
                entry_price = close_price 
            else:
                action_taken = "IGNORED_ALREADY_IN_POSITION"
                
        elif sig == "SELL":
            if open_position:
                revenue = position_size * close_price
                profit = revenue - (position_size * entry_price)
                balance = revenue
                position_size = 0.0
                open_position = False
                action_taken = "SELL_EXECUTED"
                realized_pnl = profit
                
                total_trades += 1
                if profit > 0:
                    winning_trades += 1
                else:
                    losing_trades += 1
            else:
                action_taken = "IGNORED_NO_POSITION"
                
        equity = balance + (position_size * close_price if open_position else 0.0)
        unrealized_pnl = (position_size * close_price) - (position_size * entry_price) if open_position else 0.0
        
        daily_results.append({
            "date": c_time,
            "close_price": close_price,
            "signal": sig,
            "action_taken": action_taken,
            "balance": balance,
            "position_size": position_size,
            "equity": equity,
            "realized_pnl": realized_pnl,
            "unrealized_pnl": unrealized_pnl
        })
        
    final_equity = balance + (position_size * candles[-1].get("close_price", 0) if open_position and target_indices else 0.0)
    total_return_pct = ((final_equity - initial_balance) / initial_balance) * 100 if initial_balance else 0
    win_rate = (winning_trades / total_trades) * 100 if total_trades > 0 else 0
    
    return {
        "summary": {
            "initial_balance": initial_balance,
            "final_equity": final_equity,
            "total_return_pct": total_return_pct,
            "total_trades": total_trades,
            "winning_trades": winning_trades,
            "losing_trades": losing_trades,
            "win_rate": win_rate,
            "open_position": open_position,
            "warmup_candles_used": warmup_candles,
            "visible_days": actual_days,
            "total_candles_loaded": total_candles_loaded,
            "first_candle_time": candles[0].get("open_time").isoformat() if hasattr(candles[0].get("open_time"), "isoformat") else candles[0].get("open_time"),
            "last_candle_time": candles[-1].get("open_time").isoformat() if hasattr(candles[-1].get("open_time"), "isoformat") else candles[-1].get("open_time")
        },
        "daily_data": daily_results
    }

@app.get("/paper-test")
def paper_test_ui(
    request: Request,
    strategy_id: str = "momentum_hist_v3_exit",
    symbol: str = "BTCUSDT",
    interval: str = "1d",
    days: int = 30,
    initial_balance: float = 1000.0,
    warmup_candles: int = 200
):
    try:
        data = api_paper_test(strategy_id, symbol, interval, days, initial_balance, warmup_candles)
    except Exception as e:
        data = {"summary": {}, "daily_data": []}
        
    return templates.TemplateResponse(
        request=request, 
        name="paper_test.html", 
        context={
            "request": request, 
            "data": data,
            "params": {
                "strategy_id": strategy_id,
                "symbol": symbol,
                "interval": interval,
                "days": days,
                "initial_balance": initial_balance,
                "warmup_candles": warmup_candles
            }
        }
    )