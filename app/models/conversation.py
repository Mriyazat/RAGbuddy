"""Data models for the chatbot."""
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import uuid


class Message(BaseModel):
    """A single message in a conversation."""
    role: str  # "user" or "assistant" or "system"
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)
    source: Optional[str] = None  # "faq_select", "faq_match", "llm", "error"
    faq_number: Optional[int] = None
    response_time_ms: Optional[int] = None


class Session(BaseModel):
    """A chat session with 5-minute timeout."""
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    course: Optional[str] = None
    email: Optional[str] = None
    messages: List[Message] = []
    created_at: datetime = Field(default_factory=datetime.now)
    last_activity: datetime = Field(default_factory=datetime.now)
    
    def is_expired(self, timeout_seconds: int = 300) -> bool:
        """Check if session has expired (default 5 minutes)."""
        elapsed = (datetime.now() - self.last_activity).total_seconds()
        return elapsed > timeout_seconds
    
    def time_remaining(self, timeout_seconds: int = 300) -> int:
        """Get remaining time in seconds."""
        elapsed = (datetime.now() - self.last_activity).total_seconds()
        remaining = timeout_seconds - elapsed
        return max(0, int(remaining))
    
    def add_message(self, role: str, content: str, source: Optional[str] = None,
                    faq_number: Optional[int] = None, response_time_ms: Optional[int] = None):
        """Add a message and update last activity."""
        self.messages.append(Message(
            role=role, content=content, source=source,
            faq_number=faq_number, response_time_ms=response_time_ms
        ))
        self.last_activity = datetime.now()
    
    def get_conversation_context(self) -> List[dict]:
        """Get messages formatted for OpenAI API."""
        return [{"role": m.role, "content": m.content} for m in self.messages]


class ChatRequest(BaseModel):
    """Incoming chat request."""
    session_id: str
    message: str


class ChatResponse(BaseModel):
    """Chat response to client."""
    response: str
    time_remaining: int
    session_expired: bool = False
    reference: Optional[dict] = None  # For lab manual references


class StartSessionRequest(BaseModel):
    """Request to start a new session."""
    course: str
    email: Optional[str] = None


class StartSessionResponse(BaseModel):
    """Response with session info."""
    session_id: str
    course: str
    time_remaining: int
    predefined_questions: List[dict]
