import sys
import os
import time
import csv
import json
import asyncio
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Patch LLM Scorer to be deterministic and cost-free
from typing import Tuple, List
class MockFraudScorerClient:
    async def evaluate_fraud_risk(self, domain: str, user_id: str, extra_data: dict) -> Tuple[float, List[str]]:
        if extra_data.get('is_suspicious') is True:
            return 0.9, ["Mock high risk detected"]
        return 0.1, ["Mock low risk"]

import src.fraud_scoring.llm_scorer as llm_scorer
llm_scorer.scorer_instance = MockFraudScorerClient()

from fastapi.testclient import TestClient
from src.gateway.api import app, SessionLocal, engine
from src.data.models import FraudScore, Booking, Base

def run_fraud_eval():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    
    dataset_path = 'evaluation/datasets/labeled_fraud_test_set.csv'
    results = []
    
    with TestClient(app) as client:
        with open(dataset_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                request_id = row['request_id']
                domain = row['domain']
                user_id = row['user_id']
                resource_id = row['resource_id']
                extra_data = json.loads(row['extra_data_json'])
                is_fraud = int(row['is_fraud'])
                fraud_type = row['fraud_type']
                
                resp = client.post("/bookings", json={"domain": domain, "resource_id": resource_id, "extra_data": extra_data}, headers={"X-User-Id": user_id})
                
                if resp.status_code == 403: # Blocked by pre-filter
                    results.append({
                        "req": row,
                        "pre_filter_blocked": True,
                        "llm_blocked": False
                    })
                elif resp.status_code in [200, 202]:
                    results.append({
                        "req": row,
                        "pre_filter_blocked": False,
                        "llm_blocked": False
                    })
                else:
                    print(f"Warning: Unexpected status code {resp.status_code} for {request_id}: {resp.json()}")
        
        print("Waiting for async fraud scorer to process the queue...")
        time.sleep(3)
        
        db = SessionLocal()
        for res in results:
            if not res['pre_filter_blocked']:
                req = res['req']
                bookings = db.query(Booking).filter_by(user_id=req['user_id'], resource_id=req['resource_id']).all()
                if bookings:
                    b_id = bookings[-1].id
                    fs = db.query(FraudScore).filter_by(booking_id=b_id).first()
                    if fs and fs.llm_score is not None and fs.llm_score >= 0.8:
                        res['llm_blocked'] = True
                        
        db.close()
        
        # Compute metrics
        pre_tp, pre_fp, pre_fn, pre_tn = 0, 0, 0, 0
        full_tp, full_fp, full_fn, full_tn = 0, 0, 0, 0
        
        for res in results:
            is_fraud = int(res['req']['is_fraud'])
            is_pre_blocked = res['pre_filter_blocked']
            is_full_blocked = is_pre_blocked or res['llm_blocked']
            
            if is_fraud:
                if is_pre_blocked: pre_tp += 1
                else: pre_fn += 1
                if is_full_blocked: full_tp += 1
                else: full_fn += 1
            else:
                if is_pre_blocked: pre_fp += 1
                else: pre_tn += 1
                if is_full_blocked: full_fp += 1
                else: full_tn += 1
                
        def calc(tp, fp, fn):
            p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            return p, r
            
        pre_p, pre_r = calc(pre_tp, pre_fp, pre_fn)
        full_p, full_r = calc(full_tp, full_fp, full_fn)
        
        print(f"--- Fraud Evaluation Metrics ---")
        print(f"Pre-Filter Only : Precision={pre_p:.2f}, Recall={pre_r:.2f}")
        print(f"Full Pipeline   : Precision={full_p:.2f}, Recall={full_r:.2f}")

if __name__ == "__main__":
    run_fraud_eval()
