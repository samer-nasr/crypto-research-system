import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from pymongo import MongoClient
from config.config import MONGO_URI, DB_NAME, BACKTEST_RUNS_COLLECTION

client = MongoClient(MONGO_URI)
db = client[DB_NAME]
col = db[BACKTEST_RUNS_COLLECTION]

pipeline = [
    {'$sort': {'executed_at': -1}},
    {'$group': {
        '_id': '$strategy_id',
        'latest_run': {'$first': '$$ROOT'}
    }}
]

results = list(col.aggregate(pipeline))

print(f"{'Strategy ID':<30} | {'Profit %':<10} | {'Win Rate %':<12} | {'Score':<10} | {'Trades':<8}")
print("-" * 80)

for res in results:
    run = res['latest_run']
    metrics = run.get('metrics', {})
    sid = res['_id']
    profit = metrics.get('total_profit_pct', 0)
    win_rate = metrics.get('win_rate', 0)
    score = metrics.get('score', 0)
    trades = metrics.get('total_trades', 0)
    
    print(f"{sid:<30} | {profit:<10.2f} | {win_rate:<12.2f} | {score:<10.2f} | {trades:<8}")
