import sys
import os
import time
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from fastapi.testclient import TestClient
from src.gateway.api import app, Base, engine

Base.metadata.create_all(bind=engine)

def run_test():
    with TestClient(app) as client:
        message_id = None
        for i in range(10):
            resp = client.post("/bookings", json={"domain": "seat_booking", "resource_id": f"C-{300+i}"}, headers={"X-User-Id": "queue_user_1"})
            if resp.status_code == 202:
                print(f"Request {i} was queued! {resp.json()}")
                message_id = resp.json()['message_id']
                
        if not message_id:
            print("Failed: No requests were queued.")
            sys.exit(1)
            
        # Poll status
        for _ in range(20):
            resp = client.get(f"/queue/{message_id}")
            status = resp.json()['status']
            print(f"Status: {status}")
            if status == "confirmed":
                print("Queue test passed successfully!")
                sys.exit(0)
            time.sleep(0.5)
            
        print("Failed: Queue message was never confirmed.")
        sys.exit(1)

if __name__ == "__main__":
    run_test()
