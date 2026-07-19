import sys
import os
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from src.anomaly.feature_extractor import extract_features
from src.anomaly.detector import detect_anomalies, update_history, history_windows
from src.data.models import Booking

def run_test():
    domain = "test_domain"
    
    for i in range(10):
        bookings = [
            Booking(user_id=f"u_{i}_{j}", resource_id=f"r_{i}_{j}")
            for j in range(12)
        ]
        features = extract_features(bookings)
        update_history(domain, features)
        
    print("Baseline loaded.")
    
    # Test 1: Volume spike
    bookings_spike = [
        Booking(user_id=f"u_spike_{j}", resource_id=f"r_spike_{j}")
        for j in range(30)
    ]
    features_spike = extract_features(bookings_spike)
    alerts = detect_anomalies(domain, features_spike)
    
    spike_detected = any(a["anomaly_type"] == "volume_spike" for a in alerts)
    print(f"Volume spike detected: {spike_detected}")
    assert spike_detected, "Failed to detect volume spike"
    
    # Test 2: Bot behavior (1 user makes 15 bookings)
    bookings_bot = [
        Booking(user_id=f"bot_user", resource_id=f"r_bot_{j}")
        for j in range(15)
    ]
    features_bot = extract_features(bookings_bot)
    alerts_bot = detect_anomalies(domain, features_bot)
    
    bot_detected = any(a["anomaly_type"] == "max_user_velocity_spike" for a in alerts_bot)
    print(f"Bot velocity detected: {bot_detected}")
    assert bot_detected, "Failed to detect bot velocity"
    
    # Test 3: Drops out of scope (volume 2)
    bookings_drop = [
        Booking(user_id=f"u_drop_{j}", resource_id=f"r_drop_{j}")
        for j in range(2)
    ]
    features_drop = extract_features(bookings_drop)
    alerts_drop = detect_anomalies(domain, features_drop)
    
    drop_detected = any(a["anomaly_type"] == "volume_spike" for a in alerts_drop)
    print(f"Drop falsely detected as spike: {drop_detected}")
    assert not drop_detected, "Falsely detected a drop as a spike"
    
    print("All anomaly tests passed!")

if __name__ == "__main__":
    run_test()
