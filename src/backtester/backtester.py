def run_backtest(candles, signals, risk_params=None):
    trade_history = []
    total_profit_pct = 0.0
    
    if risk_params is None:
        risk_params = {}
    stop_loss_pct = risk_params.get("stop_loss_pct")
    take_profit_pct = risk_params.get("take_profit_pct")
    
    signal_map = {s["index"]: s["signal"] for s in signals}
    
    in_position = False
    entry_price = None
    entry_time = None
    entry_index = None
    
    for i, candle in enumerate(candles):
        price = candle.get("close_price")
        low_price = candle.get("low_price")
        high_price = candle.get("high_price")
        time = candle.get("open_time")
        
        if price is None or low_price is None or high_price is None:
            continue
            
        if in_position:
            exit_reason = None
            exit_price = None
            
            if stop_loss_pct is not None and low_price <= entry_price * (1 - stop_loss_pct / 100.0):
                exit_reason = "stop_loss"
                exit_price = entry_price * (1 - stop_loss_pct / 100.0)
            elif take_profit_pct is not None and high_price >= entry_price * (1 + take_profit_pct / 100.0):
                exit_reason = "take_profit"
                exit_price = entry_price * (1 + take_profit_pct / 100.0)
            elif signal_map.get(i) == "SELL":
                exit_reason = "signal"
                exit_price = price
                
            if exit_reason:
                profit_pct = (exit_price - entry_price) / entry_price
                total_profit_pct += profit_pct
                candles_held = i - entry_index
                
                trade = {
                    "entry_time": entry_time,
                    "entry_price": entry_price,
                    "exit_time": time,
                    "exit_price": exit_price,
                    "profit_pct": profit_pct * 100,
                    "candles_held": candles_held,
                    "exit_reason": exit_reason
                }
                trade_history.append(trade)
                
                in_position = False
                entry_price = None
                entry_time = None
                entry_index = None
        else:
            if signal_map.get(i) == "BUY":
                in_position = True
                entry_price = price
                entry_time = time
                entry_index = i
                
    trades_count = len(trade_history)
    wins = sum(1 for t in trade_history if t["profit_pct"] > 0)
    losses = sum(1 for t in trade_history if t["profit_pct"] < 0)
    win_rate = (wins / trades_count * 100) if trades_count > 0 else 0.0
    avg_profit = (total_profit_pct * 100 / trades_count) if trades_count > 0 else 0.0
    avg_candles_held = (sum(t["candles_held"] for t in trade_history) / trades_count) if trades_count > 0 else 0.0
    
    max_profit_trade = max(trade_history, key=lambda x: x["profit_pct"]) if trade_history else None
    max_loss_trade = min(trade_history, key=lambda x: x["profit_pct"]) if trade_history else None
    
    max_loss = max_loss_trade["profit_pct"] if max_loss_trade else 0.0
    score = (total_profit_pct * 100 * 0.5) + (win_rate * 0.3) - (abs(max_loss) * 0.2)
    
    return {
        "total_trades": trades_count,
        "wins": wins,
        "losses": losses,
        "win_rate": win_rate,
        "total_profit_pct": total_profit_pct * 100,
        "avg_profit_pct": avg_profit,
        "avg_candles_held": avg_candles_held,
        "max_profit_trade": max_profit_trade,
        "max_loss_trade": max_loss_trade,
        "score": score,
        "trade_history": trade_history
    }