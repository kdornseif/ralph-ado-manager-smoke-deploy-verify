import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

_DOT_NOTATION_RE = re.compile(
    r"^[A-Za-z][A-Za-z0-9]*(\.[A-Za-z][A-Za-z0-9]*)*\.?$"
)


class SubscriptionCreate(BaseModel):
    subscriber: str
    artifact_prefix: str

    @field_validator("subscriber")
    @classmethod
    def subscriber_nonempty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("subscriber must not be empty")
        return v.strip()

    @field_validator("artifact_prefix")
    @classmethod
    def artifact_prefix_dot_notation(cls, v: str) -> str:
        if not _DOT_NOTATION_RE.match(v):
            raise ValueError(
                "artifact_prefix must be dot-notation (e.g. 'Custom.', 'Scrum.Epic')"
            )
        return v


class SubscriptionRead(SubscriptionCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
