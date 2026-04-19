def calculate_ema(data, key, period, new_key):
    alpha = 2 / (period + 1)
    ema = None
    for i in range(len(data)):
        val = data[i].get(key)
        if val is None:
            data[i][new_key] = None
            continue
            
        if ema is None:
            ema = val
        else:
            ema = (val * alpha) + (ema * (1 - alpha))
        data[i][new_key] = ema

def calculate_rsi(data, key, period, new_key):
    gains = []
    losses = []
    avg_gain = 0
    avg_loss = 0
    
    for i in range(len(data)):
        if i == 0:
            data[i][new_key] = None
            continue
            
        current = data[i].get(key)
        prev = data[i-1].get(key)
        
        if current is None or prev is None:
            data[i][new_key] = None
            continue
            
        change = current - prev
        gain = change if change > 0 else 0
        loss = -change if change < 0 else 0
        
        if i <= period:
            gains.append(gain)
            losses.append(loss)
            if i == period:
                avg_gain = sum(gains) / period
                avg_loss = sum(losses) / period
                if avg_loss == 0:
                    data[i][new_key] = 100.0
                else:
                    rs = avg_gain / avg_loss
                    data[i][new_key] = 100.0 - (100.0 / (1.0 + rs))
            else:
                data[i][new_key] = None
        else:
            avg_gain = (avg_gain * (period - 1) + gain) / period
            avg_loss = (avg_loss * (period - 1) + loss) / period
            if avg_loss == 0:
                data[i][new_key] = 100.0
            else:
                rs = avg_gain / avg_loss
                data[i][new_key] = 100.0 - (100.0 / (1.0 + rs))