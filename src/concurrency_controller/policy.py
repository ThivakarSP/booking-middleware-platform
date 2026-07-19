from typing import Protocol

class SignalSource(Protocol):
    p99_latency_ms: float
    error_rate_percent: float
    queue_depth: int

MIN_LIMITS = {
    'global': 10,
    'per_domain': 5
}
MAX_LIMITS = {
    'global': 5000,
    'per_domain': 1000
}

def calculate_new_limit(current_limit: int, signals: SignalSource, scope: str) -> int:
    new_limit = current_limit
    
    # Additive Increase, Multiplicative Decrease (AIMD)
    if signals.p99_latency_ms > 500 or signals.error_rate_percent > 5.0:
        new_limit = int(current_limit * 0.5) # Multiplicative Decrease
    elif signals.p99_latency_ms < 100 and signals.error_rate_percent == 0:
        if signals.queue_depth > 50:
            new_limit = current_limit # Block additive increase if queue is deep
        else:
            new_limit = current_limit + 10 # Additive Increase
        
    min_limit = MIN_LIMITS.get(scope, 10)
    max_limit = MAX_LIMITS.get(scope, 1000)
    
    return max(min_limit, min(max_limit, new_limit))
