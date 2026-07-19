import yaml
import os
from typing import Dict, Any, Optional

config_path = os.path.join(os.path.dirname(__file__), '../../config/fraud_rules.yaml')
with open(config_path, 'r') as f:
    RULES = yaml.safe_load(f)

def evaluate_pre_filter(user_id: str, extra_data: Optional[Dict[str, Any]]) -> str:
    """
    Returns 'pass', 'flag', or 'block'.
    """
    blacklisted = RULES['pre_filter']['blacklisted_users']
    if user_id in blacklisted:
        return 'block'
        
    extra = extra_data or {}
    travel_time = extra.get('travel_time_mins')
    distance = extra.get('distance_km')
    if travel_time is not None and distance is not None and distance > 0:
        ratio = float(travel_time) / float(distance)
        if ratio < RULES['pre_filter']['impossible_travel_threshold']:
            return 'block'
            
    if extra.get('is_suspicious') is True:
        return 'flag'
        
    return 'pass'
