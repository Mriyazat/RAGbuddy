"""Session management with 5-minute timeout."""
import json
import os
from datetime import datetime
from typing import Dict, Optional
from app.models.conversation import Session

# In-memory session storage
_sessions: Dict[str, Session] = {}

# Conversation logs directory
CONVERSATIONS_DIR = "conversations"


def create_session(course: str, email: Optional[str] = None) -> Session:
    """Create a new chat session."""
    session = Session(course=course, email=email)
    _sessions[session.session_id] = session
    return session


def get_session(session_id: str) -> Optional[Session]:
    """Get a session by ID, returns None if expired or not found."""
    session = _sessions.get(session_id)
    if session is None:
        return None
    
    if session.is_expired():
        # Save conversation before expiring
        save_conversation(session)
        del _sessions[session_id]
        return None
    
    return session


def update_session_activity(session_id: str):
    """Update the last activity timestamp."""
    session = _sessions.get(session_id)
    if session:
        session.last_activity = datetime.now()


def save_conversation(session: Session):
    """Save conversation to JSON file for monitoring."""
    os.makedirs(CONVERSATIONS_DIR, exist_ok=True)
    
    filename = f"{session.session_id}.json"
    filepath = os.path.join(CONVERSATIONS_DIR, filename)
    
    total_user = sum(1 for m in session.messages if m.role == "user")
    total_assistant = sum(1 for m in session.messages if m.role == "assistant")
    faq_selects = sum(1 for m in session.messages if m.source == "faq_select")
    llm_answers = sum(1 for m in session.messages if m.source == "llm")
    response_times = [m.response_time_ms for m in session.messages if m.response_time_ms]
    avg_response = int(sum(response_times) / len(response_times)) if response_times else 0

    data = {
        "session_id": session.session_id,
        "course": session.course,
        "email": session.email,
        "created_at": session.created_at.isoformat(),
        "ended_at": datetime.now().isoformat(),
        "duration_seconds": int((datetime.now() - session.created_at).total_seconds()),
        "summary": {
            "total_user_messages": total_user,
            "total_bot_responses": total_assistant,
            "faq_selections": faq_selects,
            "llm_generated_answers": llm_answers,
            "avg_response_time_ms": avg_response
        },
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "timestamp": m.timestamp.isoformat(),
                "source": m.source,
                "faq_number": m.faq_number,
                "response_time_ms": m.response_time_ms
            }
            for m in session.messages
        ]
    }
    
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def end_session(session_id: str):
    """End a session and save the conversation."""
    session = _sessions.get(session_id)
    if session:
        save_conversation(session)
        del _sessions[session_id]


def cleanup_expired_sessions():
    """Clean up all expired sessions."""
    expired = [sid for sid, session in _sessions.items() if session.is_expired()]
    for sid in expired:
        session = _sessions[sid]
        save_conversation(session)
        del _sessions[sid]
