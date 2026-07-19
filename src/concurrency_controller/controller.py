import asyncio
from sqlalchemy import update, select
from sqlalchemy.orm import Session
from src.concurrency_controller import signal_collector, policy
from src.data.models import RateLimitState
import os

RATE_LIMIT_STRATEGY = os.getenv("RATE_LIMIT_STRATEGY", "static")

async def run_controller_loop(db_session_factory):
    while True:
        try:
            if RATE_LIMIT_STRATEGY != "adaptive":
                await asyncio.sleep(5)
                continue
                
            signals = signal_collector.collect_signals()
            
            # Use a short-lived session context
            with db_session_factory() as session:
                # Fetch only aggregate scopes
                stmt = select(RateLimitState).where(RateLimitState.scope.in_(['global', 'per_domain']))
                rows = session.scalars(stmt).all()
                
                for row in rows:
                    new_limit = policy.calculate_new_limit(row.current_limit, signals, row.scope)
                    if new_limit != row.current_limit:
                        # Atomic single-column UPDATE without touching current_usage
                        upd = update(RateLimitState).where(RateLimitState.id == row.id).values(current_limit=new_limit)
                        session.execute(upd)
                        
                session.commit()
        except Exception as e:
            print(f"Controller loop error: {e}")
            
        # Run every 5 seconds
        await asyncio.sleep(5)
