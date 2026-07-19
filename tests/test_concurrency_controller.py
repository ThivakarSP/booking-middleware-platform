import pytest
from src.concurrency_controller.signal_collector import accumulator, collect_signals
from src.concurrency_controller.policy import calculate_new_limit

def test_atomic_swap():
    accumulator.record_request(100.0, False)
    accumulator.record_request(600.0, True)
    
    lats, errs, tot = accumulator.extract_and_reset()
    assert tot == 2
    assert errs == 1
    assert len(lats) == 2
    
    lats2, errs2, tot2 = accumulator.extract_and_reset()
    assert tot2 == 0
    assert errs2 == 0
    assert len(lats2) == 0

def test_policy_aimd():
    class MockSignals:
        p99_latency_ms = 600.0
        error_rate_percent = 0.0
        queue_depth = 0
        
    signals = MockSignals()
    
    # Latency > 500 -> multiplicative decrease
    new_limit = calculate_new_limit(100, signals, 'global')
    assert new_limit == 50
    
    # Latency < 100 and no error -> additive increase
    signals.p99_latency_ms = 50.0
    new_limit = calculate_new_limit(100, signals, 'global')
    assert new_limit == 110
    
    # Bounding check - going below min global limit (10)
    signals.p99_latency_ms = 600.0
    new_limit = calculate_new_limit(15, signals, 'global') # 15 * 0.5 = 7
    assert new_limit == 10 # clamped to 10
