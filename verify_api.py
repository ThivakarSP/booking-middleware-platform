import sys
import os
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from fastapi.testclient import TestClient
from src.gateway.api import app, Base, engine

Base.metadata.create_all(bind=engine)
client = TestClient(app)

def run_test():
    # test user limit = 5
    for i in range(5):
        resp = client.post("/bookings", json={"domain": "seat_booking", "resource_id": f"B-{100+i}"}, headers={"X-User-Id": "test_user_1"})
        if resp.status_code != 200:
            print(f"Failed at {i}: {resp.text}")
            sys.exit(1)
            
    # 6th should be queued
    resp = client.post("/bookings", json={"domain": "seat_booking", "resource_id": "B-105"}, headers={"X-User-Id": "test_user_1"})
    if resp.status_code != 202:
        print(f"Failed to queue! Status: {resp.status_code}")
        sys.exit(1)
        
    print("Rate limit test passed successfully!")

if __name__ == "__main__":
    run_test()
