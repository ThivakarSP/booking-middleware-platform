import asyncio
from typing import Dict, Any
from sqlalchemy.exc import SQLAlchemyError
from src.data.queue_client import queue_client_instance
from src.engine.booking_engine import BookingEngine

MAX_RETRIES = 3

def run_fraud_prefilter(payload: Dict[str, Any]) -> bool:
    """
    Hook point for Phase 6 rule-based fraud pre-filter.
    Queued requests must pass this before reaching the engine.
    For now, trivially allow all.
    """
    return True

async def run_queue_worker(db_session_factory, engines_map: Dict[str, BookingEngine], worker_id: int):
    while True:
        processed_any = False
        
        for domain, engine in engines_map.items():
            msg = queue_client_instance.dequeue(domain)
            if not msg:
                continue
                
            processed_any = True
            payload = msg.payload
            message_id = msg.message_id
            
            # Explicit bounded rate cap independent of the edge limiter
            # Paces the worker at roughly 10 requests per second.
            await asyncio.sleep(0.1)
            
            from src.fraud_scoring.pre_filter import evaluate_pre_filter
            from src.data.models import FraudScore
            
            pre_filter_result = evaluate_pre_filter(payload['user_id'], payload.get('extra_data', {}))
            
            if pre_filter_result == 'block':
                with db_session_factory() as db:
                    fs = FraudScore(booking_id=None, pre_filter_result="block")
                    db.add(fs)
                    db.commit()
                queue_client_instance.set_status(message_id, "failed: fraud rejected")
                queue_client_instance.ack(message_id)
                continue
                
            try:
                with db_session_factory() as db:
                    resource_id = payload['resource_id']
                    user_id = payload['user_id']
                    extra_data = payload.get('extra_data', None)
                    
                    booking = engine.reserve(db, resource_id, user_id, extra_data)
                    
                    if pre_filter_result == 'flag':
                        fpayload = payload.copy()
                        fpayload['booking_id'] = str(booking.id)
                        queue_client_instance.enqueue('fraud_scoring', fpayload)
                    else:
                        fs = FraudScore(booking_id=booking.id, pre_filter_result="pass")
                        db.add(fs)
                        
                    db.commit()
                    
                    queue_client_instance.set_status(message_id, "confirmed", str(booking.id))
                    queue_client_instance.ack(message_id)
                    
            except ValueError as e:
                # Deterministic logic failure (e.g. Capacity limit reached)
                queue_client_instance.set_status(message_id, f"failed: {str(e)}")
                queue_client_instance.ack(message_id)
            except SQLAlchemyError as e:
                # Transient DB failure
                if msg.retry_count >= MAX_RETRIES:
                    queue_client_instance.set_status(message_id, "failed: max retries exceeded")
                    queue_client_instance.ack(message_id)
                else:
                    queue_client_instance.nack_and_requeue(domain, message_id)
            except Exception as e:
                # Unexpected failure
                queue_client_instance.set_status(message_id, f"failed: unexpected error {e}")
                queue_client_instance.ack(message_id)
                
        if not processed_any:
            # Idle sleep to prevent busy spinning if all queues are empty
            await asyncio.sleep(1.0)
