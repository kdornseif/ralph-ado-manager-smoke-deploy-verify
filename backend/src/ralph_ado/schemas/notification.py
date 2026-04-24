from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subscriber: str
    change_set_id: str
    change_set_title: str
    event_type: str
    old_status: str | None
    new_status: str | None
    created_at: datetime
