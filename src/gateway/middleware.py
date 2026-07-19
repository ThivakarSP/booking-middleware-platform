from datetime import datetime, timezone, timedelta
import uuid
from fastapi import Request, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy import case
from src.data.models import RateLimitState
import yaml
import os

RATE_LIMIT_STRATEGY = os.getenv("RATE_LIMIT_STRATEGY", "static")

with open('config/rate_limit_defaults.yaml', 'r') as f:
    RATE_LIMIT_CONFIG = yaml.safe_load(f)

def enforce_rate_limit(session: Session, scope: str, scope_key: str, limit: int, window_secs: int):
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=window_secs)
    
    if RATE_LIMIT_STRATEGY == "adaptive" and scope in ["global", "per_domain"]:
        current_limit_set = RateLimitState.current_limit
    else:
        current_limit_set = limit
    
    # Atomic Check-then-increment with Upsert and window rollover
    stmt = sqlite_insert(RateLimitState).values(
        id=uuid.uuid4(),
        scope=scope,
        scope_key=scope_key,
        current_limit=limit,
        current_usage=1,
        window_start=now
    ).on_conflict_do_update(
        index_elements=['scope', 'scope_key'],
        set_=dict(
            current_limit=current_limit_set,
            current_usage=case(
                (RateLimitState.window_start < cutoff, 1),
                else_=RateLimitState.current_usage + 1
            ),
            window_start=case(
                (RateLimitState.window_start < cutoff, now),
                else_=RateLimitState.window_start
            )
        )
    ).returning(RateLimitState.current_usage)
    
    result = session.execute(stmt)
    usage = result.scalar() or 1
    
    if usage > limit:
        session.rollback()
        raise HTTPException(status_code=429, detail=f"Rate limit exceeded for {scope}")
    session.commit()

from typing import Optional

def rate_limiter(request: Request, db: Session, domain: Optional[str] = None):
    window_secs = RATE_LIMIT_CONFIG['window_secs']
    limits = RATE_LIMIT_CONFIG['limits']
    
    user_id = request.headers.get('X-User-Id', 'anonymous')
    ip_addr = request.client.host if request.client else '127.0.0.1'
    
    enforce_rate_limit(db, 'global', 'global', limits.get('global', 1000), window_secs)
    enforce_rate_limit(db, 'per_ip', ip_addr, limits.get('per_ip', 50), window_secs)
    enforce_rate_limit(db, 'per_user', user_id, limits.get('per_user', 5), window_secs)
    
    if domain:
        enforce_rate_limit(db, 'per_domain', domain, limits.get('per_domain', 200), window_secs)
