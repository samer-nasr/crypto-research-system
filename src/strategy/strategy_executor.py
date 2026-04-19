def check_condition(cond, current_candle, prev_candle):
    field = cond.get("field")
    operator = cond.get("operator")
    
    if "value_field" in cond:
        val = current_candle.get(cond["value_field"])
        prev_val = prev_candle.get(cond["value_field"]) if prev_candle else None
    else:
        val = cond.get("value")
        prev_val = val
        
    current_field_val = current_candle.get(field)
    prev_field_val = prev_candle.get(field) if prev_candle else None
    
    if current_field_val is None or val is None:
        return False
        
    if operator == '>':
        return current_field_val > val
    elif operator == '<':
        return current_field_val < val
    elif operator == 'crosses_above':
        if prev_field_val is None or prev_val is None:
            return False
        return prev_field_val <= prev_val and current_field_val > val
    elif operator == 'crosses_below':
        if prev_field_val is None or prev_val is None:
            return False
        return prev_field_val >= prev_val and current_field_val < val
    
    return False

def evaluate_strategy(candles, strategy):
    entry_conditions = strategy.get("entry_conditions") or strategy.get("entry", [])
    exit_conditions = strategy.get("exit_conditions") or strategy.get("exit", [])
    
    if not entry_conditions:
        import sys
        sys.exit(1)
    if not exit_conditions:
        import sys
        sys.exit(1)
        
    signals = []
    in_position = False
    
    for i in range(len(candles)):
        current_candle = candles[i]
        prev_candle = candles[i-1] if i > 0 else None
        
        if not in_position:
            all_met = True
            for cond in entry_conditions:
                if not check_condition(cond, current_candle, prev_candle):
                    all_met = False
                    break
            
            if all_met and entry_conditions:
                signals.append({"index": i, "signal": "BUY", "time": current_candle.get("open_time", "")})
                in_position = True
        else:
            any_met = False
            for cond in exit_conditions:
                if check_condition(cond, current_candle, prev_candle):
                    any_met = True
                    break
            
            if any_met and exit_conditions:
                signals.append({"index": i, "signal": "SELL", "time": current_candle.get("open_time", "")})
                in_position = False
                
    return signals