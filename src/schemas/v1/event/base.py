from src.schemas.v1 import * 
 
# Schema for EventBase
class EventBase(BaseModel):
    event_name: str = Field(..., max_length=30, pattern="^[A-Za-z ]+$") # Letters and spaces only; two events may share a name
    location : str = Field(..., max_length=100, pattern="^[A-Za-z ]+$") # Letters and spaces only
    date : datetime = Field(..., description="Date of the event")

# Schema for EventPhotosBase
class EventPhotosBase(BaseModel):
    event_id : UUID   