from pydantic import BaseModel
from typing import Optional, Dict, Any
import uuid
from datetime import datetime

class BookingRequest(BaseModel):
    domain: str
    resource_id: str
    extra_data: Optional[Dict[str, Any]] = None

class BookingResponse(BaseModel):
    booking_id: uuid.UUID
    status: str
    hold_expires_at: Optional[datetime] = None
