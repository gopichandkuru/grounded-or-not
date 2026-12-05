from pydantic import BaseModel, Field

MAX_REFERENCE_LENGTH = 100_000
MAX_ANSWER_LENGTH = 20_000

class VerifyRequest(BaseModel):
    reference: str = Field(min_length=1, max_length=MAX_REFERENCE_LENGTH)
    answer: str = Field(min_length=1, max_length=MAX_ANSWER_LENGTH)
    threshold: float = Field(default=0.55, ge=0.0, le=1.0)
