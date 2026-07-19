import csv
import json
import os

data = [
    *[
        {
            "request_id": f"req_c_{i}",
            "domain": "seat_booking",
            "user_id": f"normal_user_{i}",
            "resource_id": f"L-{100+i}",
            "extra_data_json": json.dumps({"travel_time_mins": 30, "distance_km": 10, "is_suspicious": False}),
            "fraud_type": "clean",
            "is_fraud": 0
        }
        for i in range(20)
    ],
    *[
        {
            "request_id": f"req_r_{i}",
            "domain": "seat_booking",
            "user_id": f"scammer_99" if i < 5 else f"normal_user_{i+100}",
            "resource_id": f"L-{200+i}",
            "extra_data_json": json.dumps({"travel_time_mins": 1, "distance_km": 100}) if i >= 5 else json.dumps({}),
            "fraud_type": "rule_violation",
            "is_fraud": 1
        }
        for i in range(10)
    ],
    *[
        {
            "request_id": f"req_l_{i}",
            "domain": "seat_booking",
            "user_id": f"normal_user_{i+200}",
            "resource_id": f"L-{300+i}",
            "extra_data_json": json.dumps({"is_suspicious": True}),
            "fraud_type": "llm_violation",
            "is_fraud": 1
        }
        for i in range(10)
    ]
]

os.makedirs('evaluation/datasets', exist_ok=True)
with open('evaluation/datasets/labeled_fraud_test_set.csv', 'w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=data[0].keys())
    writer.writeheader()
    writer.writerows(data)

print("Dataset generated.")
