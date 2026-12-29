from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: int | None = None
    profile: dict[str, str] = Field(default_factory=dict)


class ChatResponse(BaseModel):
    conversation_id: int
    reply: str
    trace: list[dict[str, str]] = Field(default_factory=list)
    message_id: int
    profile_suggestion: dict | None = None
    attachment: dict | None = None


class ProfileRequest(BaseModel):
    data: dict[str, str] = Field(default_factory=dict)


class ProfileDecision(BaseModel):
    action: str
    data: dict[str, str] = Field(default_factory=dict)


class AuthRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="求职者", min_length=1, max_length=80)
