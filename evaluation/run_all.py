import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from evaluation.fraud_eval import run_fraud_eval
from evaluation.concurrency_eval import run_concurrency_eval

if __name__ == "__main__":
    print("========================================")
    print("      RUNNING FRAUD EVALUATION")
    print("========================================")
    run_fraud_eval()
    
    print("\n========================================")
    print("    RUNNING CONCURRENCY EVALUATION")
    print("========================================")
    run_concurrency_eval()
