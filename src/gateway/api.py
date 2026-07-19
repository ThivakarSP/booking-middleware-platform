import uuid
import time
import asyncio
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from contextlib import asynccontextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from pathlib import Path

from src.data.models import Base
from src.engine.config_loader import load_domain_config
from src.engine.booking_engine import BookingEngine
from src.gateway.request_schema import BookingRequest, BookingResponse
from src.gateway.middleware import rate_limiter
from src.concurrency_controller.signal_collector import accumulator
from src.concurrency_controller.controller import run_controller_loop
from src.data.queue_client import queue_client_instance
from src.workers.booking_worker import run_queue_worker

class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        try:
            response = await call_next(request)
            is_error = response.status_code >= 500
        except Exception:
            is_error = True
            raise
        finally:
            latency_ms = (time.time() - start_time) * 1000.0
            accumulator.record_request(latency_ms, is_error)
        return response

from sqlalchemy import event

# DB Setup
engine = create_engine("sqlite:///booking.db", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()

@asynccontextmanager
async def lifespan(app: FastAPI):
    controller_task = asyncio.create_task(run_controller_loop(SessionLocal))
    
    WORKER_COUNT = 2
    worker_tasks = []
    for i in range(WORKER_COUNT):
        worker_tasks.append(asyncio.create_task(run_queue_worker(SessionLocal, ENGINES, i)))
        
    from src.workers.fraud_worker import run_fraud_worker
    fraud_worker_task = asyncio.create_task(run_fraud_worker(SessionLocal, ENGINES))
        
    from src.anomaly.detector import run_anomaly_detector
    anomaly_task = asyncio.create_task(run_anomaly_detector(SessionLocal))
        
    yield
    controller_task.cancel()
    fraud_worker_task.cancel()
    anomaly_task.cancel()
    for task in worker_tasks:
        task.cancel()

app = FastAPI(title="Booking Middleware Platform", lifespan=lifespan)
app.add_middleware(MetricsMiddleware)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Load engines
ENGINES = {}
config_dir = Path("config/domains")
for filepath in config_dir.glob("*.yaml"):
    config = load_domain_config(filepath)
    ENGINES[config.domain_name] = BookingEngine(config)

@app.post("/bookings")
def reserve(booking: BookingRequest, request: Request, db: Session = Depends(get_db)):
    user_id = request.headers.get('X-User-Id', 'anonymous')
    
    from src.fraud_scoring.pre_filter import evaluate_pre_filter
    from src.data.models import FraudScore
    pre_filter_result = evaluate_pre_filter(user_id, booking.extra_data)
    
    if pre_filter_result == 'block':
        fs = FraudScore(booking_id=None, pre_filter_result="block")
        db.add(fs)
        db.commit()
        raise HTTPException(status_code=403, detail="Fraud filter block")
    
    try:
        rate_limiter(request, db, domain=booking.domain)
    except HTTPException as e:
        if e.status_code == 429:
            payload = booking.model_dump()
            payload['user_id'] = user_id
            msg_id = queue_client_instance.enqueue(booking.domain, payload)
            return JSONResponse(status_code=202, content={"status": "queued", "message_id": msg_id})
        raise
    
    if booking.domain not in ENGINES:
        raise HTTPException(status_code=400, detail="Unknown domain")
        
    engine = ENGINES[booking.domain]
    
    try:
        new_booking = engine.reserve(db, booking.resource_id, user_id, booking.extra_data)
        
        if pre_filter_result == 'flag':
            fpayload = booking.model_dump()
            fpayload['user_id'] = user_id
            fpayload['booking_id'] = str(new_booking.id)
            queue_client_instance.enqueue('fraud_scoring', fpayload)
        else:
            fs = FraudScore(booking_id=new_booking.id, pre_filter_result="pass")
            db.add(fs)
            
        db.commit()
        return BookingResponse(
            booking_id=new_booking.id,
            status=new_booking.status,
            hold_expires_at=new_booking.hold_expires_at
        )
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/queue/{message_id}")
def get_queue_status(message_id: str):
    status = queue_client_instance.get_status(message_id)
    if not status:
        raise HTTPException(status_code=404, detail="Message not found")
    return status

@app.post("/bookings/{booking_id}/commit", response_model=BookingResponse)
def commit(booking_id: uuid.UUID, request: Request, db: Session = Depends(get_db)):
    rate_limiter(request, db, domain=None)
    
    any_engine = next(iter(ENGINES.values()))
    
    try:
        confirmed = any_engine.commit(db, booking_id)
        db.commit()
        return BookingResponse(
            booking_id=confirmed.id,
            status=confirmed.status,
            hold_expires_at=confirmed.hold_expires_at
        )
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/bookings/{booking_id}/cancel", response_model=BookingResponse)
def cancel(booking_id: uuid.UUID, request: Request, db: Session = Depends(get_db)):
    rate_limiter(request, db, domain=None)
    
    from src.engine import state_store
    booking = state_store.get_booking_for_update(db, booking_id)
    if not booking:
        db.rollback()
        raise HTTPException(status_code=404, detail="Booking not found")
        
    domain_engine = ENGINES.get(booking.domain)
    if not domain_engine:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unknown domain on booking")
        
    try:
        cancelled = domain_engine.cancel(db, booking_id)
        db.commit()
        return BookingResponse(
            booking_id=cancelled.id,
            status=cancelled.status,
            hold_expires_at=cancelled.hold_expires_at
        )
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
