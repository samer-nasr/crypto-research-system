import urllib.request
import json

url = 'http://localhost:8000/run-strategy'
strategies = ['momentum_hist_v1_ema', 'momentum_hist_v2_rsi', 'momentum_hist_v3_exit']

for strat_id in strategies:
    data = {
        'strategy_id': strat_id,
        'symbol': 'BTCUSDT',
        'interval': '1d',
        'limit': 2000
    }
    req = urllib.request.Request(url, data=json.dumps(data).encode('utf-8'))
    req.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode('utf-8'))
            print(f"Result for {strat_id}: {result}")
    except Exception as e:
        print(f"Error for {strat_id}: {e}")
