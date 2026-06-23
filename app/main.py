"""Main FastAPI application for Chemistry Buddy."""
import os
import time
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.models.conversation import (
    ChatRequest, ChatResponse,
    StartSessionRequest, StartSessionResponse
)
from app.services import session_manager, faq_handler, query_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    print("Chemistry Buddy starting up...")
    yield
    print("Chemistry Buddy shutting down...")
    # Save any remaining sessions
    session_manager.cleanup_expired_sessions()


app = FastAPI(
    title="Chemistry Buddy",
    description="AI-powered course assistant for CHEM1040, CHEM1050, and CHEM1140 at the University of Guelph",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware for external access (ngrok)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")


# Supported courses (CHEM1140 not offered this term)
COURSES = ["CHEM1040", "CHEM1050"]


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the main chat interface."""
    with open("templates/index.html", "r") as f:
        return HTMLResponse(content=f.read())


@app.get("/api/courses")
async def get_courses():
    """Get list of available courses."""
    return {"courses": COURSES}


@app.post("/api/session/start", response_model=StartSessionResponse)
async def start_session(request: StartSessionRequest):
    """Start a new chat session."""
    if request.course not in COURSES:
        raise HTTPException(status_code=400, detail=f"Invalid course. Choose from: {COURSES}")
    
    session = session_manager.create_session(
        course=request.course,
        email=request.email
    )
    
    # Get predefined questions for this course
    predefined = faq_handler.get_predefined_questions(request.course)
    
    return StartSessionResponse(
        session_id=session.session_id,
        course=request.course,
        time_remaining=session.time_remaining(),
        predefined_questions=predefined
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Handle a chat message."""
    session = session_manager.get_session(request.session_id)
    
    if session is None:
        return ChatResponse(
            response="Your session has expired. Please start a new session by selecting your course.",
            time_remaining=0,
            session_expired=True
        )
    
    # Detect if FAQ number selected
    query_stripped = request.message.strip()
    faq_num = int(query_stripped) if query_stripped.isdigit() else None

    # Add user message to history
    session.add_message("user", request.message, faq_number=faq_num)
    
    # Get conversation history for context
    history = session.get_conversation_context()[:-1]  # Exclude current message
    
    # Route and get answer, track response time
    start_time = time.time()
    answer, reference = await query_router.route_and_answer(
        course=session.course,
        query=request.message,
        conversation_history=history
    )
    elapsed_ms = int((time.time() - start_time) * 1000)
    
    # Determine answer source
    source = "faq_select" if faq_num else "llm"
    
    # Add assistant response to history
    session.add_message("assistant", answer, source=source, response_time_ms=elapsed_ms)
    
    # Update session activity
    session_manager.update_session_activity(session.session_id)
    
    return ChatResponse(
        response=answer,
        time_remaining=session.time_remaining(),
        session_expired=False,
        reference=reference
    )


@app.get("/api/session/{session_id}/status")
async def get_session_status(session_id: str):
    """Get session status and remaining time."""
    session = session_manager.get_session(session_id)
    
    if session is None:
        return {"active": False, "time_remaining": 0}
    
    return {
        "active": True,
        "time_remaining": session.time_remaining(),
        "course": session.course
    }


@app.post("/api/session/{session_id}/end")
async def end_session(session_id: str):
    """End a session manually."""
    session_manager.end_session(session_id)
    return {"status": "Session ended"}


@app.get("/api/faq/{course}")
async def get_faq(course: str):
    """Get predefined questions for a course."""
    if course not in COURSES:
        raise HTTPException(status_code=400, detail=f"Invalid course")
    
    questions = faq_handler.get_predefined_questions(course)
    return {"course": course, "questions": questions}


@app.get("/download/{course}/lab_manual")
async def download_lab_manual(course: str):
    """Download lab manual PDF."""
    from app.services.labmanual_handler import PDF_PATHS
    
    if course not in PDF_PATHS:
        raise HTTPException(status_code=404, detail="Lab manual not found")
    
    pdf_info = PDF_PATHS[course]
    filepath = pdf_info["path"]
    
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Lab manual file not found")
    
    return FileResponse(
        path=filepath,
        filename=pdf_info["filename"],
        media_type="application/pdf"
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
