import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from pymongo import MongoClient
from datetime import datetime
from config.config import MONGO_URI, DB_NAME, DATA_COLLECTION
from src.indicators.indicators import calculate_ema, calculate_rsi

def load_candles(limit=1000, symbol="BTCUSDT", interval="1d", sort_desc=False):
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]
    collection = db[DATA_COLLECTION]

    query = {"symbol": symbol, "interval": interval}
    if sort_desc:
        candles_cursor = collection.find(query).sort('open_time', -1).limit(limit)
        candles = list(candles_cursor)[::-1]
    else:
        candles_cursor = collection.find(query).sort('open_time', 1).limit(limit)
        candles = list(candles_cursor)

    processed_candles = []
    for candle in candles:
        processed_candle = candle.copy()
        for key, value in candle.items():
            if isinstance(value, str):
                try:
                    processed_candle[key] = float(value)
                except ValueError:
                    pass
            
            if key == 'open_time' and isinstance(value, (int, float)):
                processed_candle[key] = datetime.fromtimestamp(value / 1000)
            elif key == 'open_time' and isinstance(value, str):
                 try:
                     processed_candle[key] = datetime.fromtimestamp(float(value) / 1000)
                 except ValueError:
                     pass

        processed_candles.append(processed_candle)
    
    processed_candles.sort(key=lambda x: x['open_time'])

    calculate_ema(processed_candles, 'close_price', 12, 'ema_12')
    calculate_ema(processed_candles, 'close_price', 26, 'ema_26')
    calculate_ema(processed_candles, 'close_price', 50, 'ema_50')
    calculate_rsi(processed_candles, 'close_price', 14, 'rsi_14')
    
    for c in processed_candles:
        if c.get('ema_12') is not None and c.get('ema_26') is not None:
            c['macd'] = c['ema_12'] - c['ema_26']
        else:
            c['macd'] = None
            
    calculate_ema(processed_candles, 'macd', 9, 'signal_line')
    
    for c in processed_candles:
        if c.get('macd') is not None and c.get('signal_line') is not None:
            c['histogram'] = c['macd'] - c['signal_line']
        else:
            c['histogram'] = None

    return processed_candles
