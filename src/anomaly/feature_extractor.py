from typing import List, Dict
from collections import Counter
from src.data.models import Booking

def extract_features(bookings: List[Booking]) -> Dict[str, float]:
    total = len(bookings)
    if total == 0:
        return {
            "volume": 0.0,
            "user_concentration": 0.0,
            "resource_concentration": 0.0,
            "max_user_velocity": 0.0
        }
        
    users = [b.user_id for b in bookings]
    resources = [b.resource_id for b in bookings]
    
    distinct_users = len(set(users))
    # High concentration -> few users making many bookings
    user_concentration = 1.0 - (distinct_users / total)
    
    max_resource_count = max(Counter(resources).values())
    resource_concentration = max_resource_count / total
    
    max_user_velocity = max(Counter(users).values())
    
    return {
        "volume": float(total),
        "user_concentration": float(user_concentration),
        "resource_concentration": float(resource_concentration),
        "max_user_velocity": float(max_user_velocity)
    }
