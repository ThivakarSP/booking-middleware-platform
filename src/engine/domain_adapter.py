from pydantic import BaseModel, Field

class DomainConfig(BaseModel):
    domain_name: str = Field(description="Name of the domain, e.g. seat_booking")
    unit_type: str = Field(description="Type of the booking unit, e.g. seat, time_slot")
    hold_duration_secs: int = Field(description="How long a pending hold lasts in seconds")
    cancellation_rule: str = Field(description="Rule dictating cancellation behavior")
    capacity_mode: str = Field(description="strict or overbooking_allowed")
    overbooking_tolerance_percent: float = Field(default=0.0)
    resource_id_regex: str = Field(description="Regex for valid resource IDs")
    max_capacity: int = Field(default=1, description="Base capacity for a resource")
