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