"""Comprehensive chatbot test script with 50-100 questions."""
import asyncio
import httpx
import json
from datetime import datetime

BASE_URL = "http://localhost:8000"

# Test questions organized by category
TEST_QUESTIONS = {
    "CHEM1040": {
        "faq_by_number": [
            ("1", "FAQ #1 - Lab assistance options"),
            ("2", "FAQ #2 - Identify lab TA"),
            ("3", "FAQ #3 - TA feedback"),
            ("5", "FAQ #5 - Lab activities"),
            ("6", "FAQ #6 - Wet vs Dry lab"),
            ("10", "FAQ #10 - Lab assessments"),
            ("13", "FAQ #13 - Regrade request"),
        ],
        "ta_info": [
            ("Who is my TA for section 0101?", "TA for specific section"),
            ("What is Carlos Ramirez's email?", "TA email lookup"),
            ("Which TA teaches Monday 11:30 AM?", "TA by time"),
            ("List all TAs for this course", "All TAs list"),
            ("What room is section 0107 in?", "Room lookup"),
        ],
        "schedule": [
            ("What are the lab deadlines?", "All deadlines"),
            ("What happens in week 3?", "Specific week"),
            ("When is the Atomic Spectroscopy deadline?", "Specific deadline"),
            ("Do I have lab in week 1?", "First week check"),
            ("What's the schedule for odd sections?", "Odd section schedule"),
        ],
        "course_info": [
            ("What is the grade breakdown?", "Evaluation weights"),
            ("Who is the instructor?", "Instructor info"),
            ("What textbook do I need?", "Materials"),
            ("What are the prerequisites?", "Prerequisites"),
            ("What happens if I miss an exam?", "Missed work policy"),
            ("What are the learning outcomes?", "Learning outcomes"),
            ("When is the midterm?", "Exam dates"),
            ("How much is the final exam worth?", "Final exam weight"),
        ],
        "lab_manual": [
            ("What safety equipment do I need?", "Safety equipment"),
            ("How do I write a lab report?", "Lab report format"),
            ("What is the atomic spectroscopy experiment about?", "Experiment info"),
            ("What should I do before coming to lab?", "Pre-lab prep"),
            ("What PPE is required?", "Personal protective equipment"),
        ],
        "follow_up": [
            ("Tell me more about that", "Follow-up generic"),
            ("What's the email again?", "Follow-up specific"),
            ("Can you explain in more detail?", "More detail request"),
        ],
        "edge_cases": [
            ("asdfghjk", "Gibberish input"),
            ("", "Empty input - skip"),
            ("99", "Invalid FAQ number"),
            ("What about physics class?", "Off-topic"),
        ],
    },
    "CHEM1050": {
        "ta_info": [
            ("Who is Paige Kanters?", "TA by name"),
            ("What section does Emily teach?", "TA section lookup"),
            ("How many TAs are there?", "TA count"),
        ],
        "schedule": [
            ("When is the Bomb Calorimetry deadline?", "Course-specific deadline"),
            ("What experiments do we do?", "Experiment list"),
        ],
        "course_info": [
            ("What are the two grading schemes?", "Grading schemes"),
            ("What is Mastering Chemistry?", "MC component"),
            ("Who teaches the lectures?", "Instructors"),
            ("What is the 70-minute grace period?", "Grace period policy"),
        ],
        "lab_manual": [
            ("How do I prepare for the thermodynamics experiment?", "Experiment prep"),
            ("What is the electrochemistry lab about?", "Lab content"),
        ],
    },
    "CHEM1140": {
        "course_info": [
            ("What is different about CHEM1140?", "Course difference"),
            ("What chapters are covered?", "Course content"),
            ("When are the Mastering Chemistry assignments due?", "MC deadlines"),
            ("What are the end-of-chapter problems?", "Homework problems"),
        ],
        "faq": [
            ("1", "FAQ #1"),
            ("5", "FAQ #5"),
        ],
    }
}


async def start_session(client: httpx.AsyncClient, course: str, email: str = None) -> dict:
    """Start a new chat session."""
    response = await client.post(
        f"{BASE_URL}/api/session/start",
        json={"course": course, "email": email}
    )
    return response.json()


async def send_message(client: httpx.AsyncClient, session_id: str, message: str) -> dict:
    """Send a chat message."""
    response = await client.post(
        f"{BASE_URL}/api/chat",
        json={"session_id": session_id, "message": message}
    )
    return response.json()


async def test_course(client: httpx.AsyncClient, course: str, questions: dict) -> list:
    """Test all questions for a specific course."""
    results = []
    
    print(f"\n{'='*70}")
    print(f"📚 TESTING {course}")
    print(f"{'='*70}")
    
    # Start session
    session = await start_session(client, course, f"test_{course.lower()}@uoguelph.ca")
    session_id = session["session_id"]
    
    print(f"✅ Session started: {session_id[:8]}...")
    print(f"   Predefined questions: {len(session.get('predefined_questions', []))}")
    
    question_count = 0
    
    for category, q_list in questions.items():
        print(f"\n📁 Category: {category.upper()}")
        
        for question, description in q_list:
            if not question:  # Skip empty
                continue
                
            question_count += 1
            print(f"\n   Q{question_count}: {question[:50]}{'...' if len(question) > 50 else ''}")
            print(f"   Description: {description}")
            
            try:
                response = await send_message(client, session_id, question)
                
                answer = response.get("response", "")
                reference = response.get("reference")
                time_remaining = response.get("time_remaining", 0)
                session_expired = response.get("session_expired", False)
                
                # Evaluate response quality
                answer_length = len(answer)
                has_content = answer_length > 50
                has_error = "don't have" in answer.lower() or "error" in answer.lower()
                has_reference = reference is not None
                
                status = "✅" if has_content and not has_error else "⚠️" if has_content else "❌"
                
                result = {
                    "course": course,
                    "category": category,
                    "question": question,
                    "description": description,
                    "answer_preview": answer[:200] + "..." if len(answer) > 200 else answer,
                    "answer_length": answer_length,
                    "has_reference": has_reference,
                    "reference": reference,
                    "time_remaining": time_remaining,
                    "session_expired": session_expired,
                    "status": status
                }
                results.append(result)
                
                print(f"   {status} Response: {answer_length} chars")
                if has_reference:
                    print(f"   📖 Reference: {reference.get('title', 'N/A')}, Page {reference.get('page', 'N/A')}")
                print(f"   Preview: {answer[:100].replace(chr(10), ' ')}...")
                
                if session_expired:
                    print("   ⏰ Session expired! Starting new session...")
                    session = await start_session(client, course)
                    session_id = session["session_id"]
                    
            except Exception as e:
                print(f"   ❌ Error: {e}")
                results.append({
                    "course": course,
                    "category": category,
                    "question": question,
                    "description": description,
                    "error": str(e),
                    "status": "❌"
                })
            
            # Small delay to avoid overwhelming
            await asyncio.sleep(0.5)
    
    return results


async def run_comprehensive_test():
    """Run comprehensive test across all courses."""
    print("="*70)
    print("🧪 COMPREHENSIVE CHATBOT TEST")
    print(f"   Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)
    
    all_results = []
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        for course, questions in TEST_QUESTIONS.items():
            results = await test_course(client, course, questions)
            all_results.extend(results)
    
    # Summary
    print("\n" + "="*70)
    print("📊 TEST SUMMARY")
    print("="*70)
    
    total = len(all_results)
    passed = sum(1 for r in all_results if r.get("status") == "✅")
    warning = sum(1 for r in all_results if r.get("status") == "⚠️")
    failed = sum(1 for r in all_results if r.get("status") == "❌")
    
    print(f"\nTotal Questions Tested: {total}")
    print(f"✅ Passed (good answer): {passed} ({100*passed/total:.1f}%)")
    print(f"⚠️  Warnings (partial): {warning} ({100*warning/total:.1f}%)")
    print(f"❌ Failed: {failed} ({100*failed/total:.1f}%)")
    
    # By course
    print("\n📚 By Course:")
    for course in TEST_QUESTIONS.keys():
        course_results = [r for r in all_results if r.get("course") == course]
        course_passed = sum(1 for r in course_results if r.get("status") == "✅")
        print(f"   {course}: {course_passed}/{len(course_results)} passed")
    
    # By category
    print("\n📁 By Category:")
    categories = set(r.get("category") for r in all_results)
    for cat in sorted(categories):
        cat_results = [r for r in all_results if r.get("category") == cat]
        cat_passed = sum(1 for r in cat_results if r.get("status") == "✅")
        print(f"   {cat}: {cat_passed}/{len(cat_results)} passed")
    
    # Save results
    with open("test_results.json", "w") as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total": total,
                "passed": passed,
                "warning": warning,
                "failed": failed
            },
            "results": all_results
        }, f, indent=2)
    
    print(f"\n📄 Detailed results saved to: test_results.json")
    
    # Show failed questions
    if failed > 0:
        print("\n❌ FAILED QUESTIONS:")
        for r in all_results:
            if r.get("status") == "❌":
                print(f"   - [{r['course']}] {r['question'][:40]}...")
                if "error" in r:
                    print(f"     Error: {r['error']}")
    
    return all_results


if __name__ == "__main__":
    asyncio.run(run_comprehensive_test())
