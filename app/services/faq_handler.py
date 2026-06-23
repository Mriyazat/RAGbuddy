"""Handler for predefined FAQ questions."""
import json
import os
from typing import Optional, List

# Cache for FAQ data
_faq_cache = {}


def load_faq(course: str) -> dict:
    """Load FAQ data for a course."""
    if course in _faq_cache:
        return _faq_cache[course]
    
    filepath = f"data/{course}_faq.json"
    if not os.path.exists(filepath):
        return {"faqs": []}
    
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    _faq_cache[course] = data
    return data


def get_predefined_questions(course: str) -> List[dict]:
    """Get list of predefined questions for a course."""
    data = load_faq(course)
    questions = []
    for i, faq in enumerate(data.get("faqs", []), 1):
        questions.append({
            "number": i,
            "question": faq.get("question", "")
        })
    return questions


def get_faq_by_number(course: str, number: int) -> Optional[dict]:
    """Get a specific FAQ by number."""
    data = load_faq(course)
    faqs = data.get("faqs", [])
    
    if 1 <= number <= len(faqs):
        faq = faqs[number - 1]
        return {
            "question": faq.get("question", ""),
            "answer": faq.get("answer", "")
        }
    return None


def get_faq_count(course: str) -> int:
    """Get total number of FAQs for a course."""
    data = load_faq(course)
    return len(data.get("faqs", []))


def search_faq(course: str, query: str) -> Optional[dict]:
    """Search FAQs for a matching question (keyword matching with priority)."""
    data = load_faq(course)
    query_lower = query.lower()
    
    # Priority 1: Exact phrase patterns (most specific)
    exact_patterns = [
        # Late datasheet specifically
        (["datasheet late", "submitted my datasheet late", "datasheet was late", "late datasheet"],
         "datasheet late", "zero"),
        # Late submissions general
        (["submitted late", "late submission", "in late", "post-lab late", "report late"],
         "late", "zero"),
        # Can't find / can't see post-lab report
        (["can't see my post-lab", "cannot see my post-lab", "where is my post-lab", "can't see post-lab", "can't find post-lab", "post-lab not visible",
          "cannot find my post-lab", "can't find my post-lab", "where is post-lab", "post-lab not showing", "don't see post-lab", "don't see my post-lab"],
         "post-lab", "datasheet"),
        # Submit worksheets for dry lab
        (["submit my worksheet", "submit worksheet", "hand in worksheet", "submit dry lab", "worksheets for dry lab", "how do i submit my worksheets"],
         "worksheet", "not submitted"),
        # Unable to attend wet lab
        (["unable to attend my wet", "miss my wet lab", "can't attend my wet", "cannot attend my wet", "miss a scheduled wet",
          "unable to attend wet", "can't go to my wet", "cannot go to my wet", "can't make it to lab", "missing my wet lab"],
         "unable to attend", "no make-up"),
        # Datasheet vs worksheet - be very specific
        (["difference between datasheet", "datasheet and worksheet", "worksheet and datasheet", "difference datasheet worksheet"],
         "datasheet", "worksheet"),
        # Chemical safety / SDS
        (["concerned about chemical", "chemical safety", "safety of chemical", "worried about chemical", "dichloromethane", "handling chemical"],
         "concerned", "sds"),
        # Best 6 of 8 - very specific
        (["best 6 of 8", "best six of eight", "6 of 8 policy", "best 6 policy", "drop lowest"],
         "best 6", None),
        # Grace period - specific
        (["grace period", "70-minute", "70 minute grace"],
         "grace period", "70"),
    ]
    
    for patterns, faq_q_must_have, faq_a_must_have in exact_patterns:
        if any(p in query_lower for p in patterns):
            for faq in data.get("faqs", []):
                faq_q = faq.get("question", "").lower()
                faq_a = faq.get("answer", "").lower()
                
                q_match = faq_q_must_have is None or faq_q_must_have in faq_q
                a_match = faq_a_must_have is None or faq_a_must_have in faq_a
                
                if q_match and a_match:
                    return {"question": faq.get("question", ""), "answer": faq.get("answer", "")}
    
    # Priority 2: Wet vs dry lab difference (be specific about "difference")
    if "difference" in query_lower and ("wet" in query_lower or "dry" in query_lower):
        for faq in data.get("faqs", []):
            faq_q = faq.get("question", "").lower()
            if "wet" in faq_q and "dry" in faq_q:
                return {"question": faq.get("question", ""), "answer": faq.get("answer", "")}
    
    # Priority 3: General late submission (not just "in late")
    if "late" in query_lower and ("submit" in query_lower or "datasheet" in query_lower or "post-lab" in query_lower):
        for faq in data.get("faqs", []):
            faq_q = faq.get("question", "").lower()
            faq_a = faq.get("answer", "").lower()
            if "late" in faq_q and "zero" in faq_a:
                return {"question": faq.get("question", ""), "answer": faq.get("answer", "")}
    
    # Priority 4: Secondary patterns for common queries
    secondary_patterns = [
        # Lab assistance (only if asking about "assistance" or "help")
        (["lab-related assistance", "lab assistance", "need help with lab"],
         "assistance", None),
        # Identify TA
        (["who is my ta", "identify my ta", "find my ta"],
         "identify", "ta"),
    ]
    
    for patterns, faq_q_must_have, faq_a_must_have in secondary_patterns:
        if any(p in query_lower for p in patterns):
            for faq in data.get("faqs", []):
                faq_q = faq.get("question", "").lower()
                faq_a = faq.get("answer", "").lower()
                
                q_match = faq_q_must_have is None or faq_q_must_have in faq_q
                a_match = faq_a_must_have is None or faq_a_must_have in faq_a
                
                if q_match and a_match:
                    return {"question": faq.get("question", ""), "answer": faq.get("answer", "")}
    
    # Standard keyword matching for other questions (requires 4+ word overlap)
    for faq in data.get("faqs", []):
        question = faq.get("question", "").lower()
        query_words = set(query_lower.split())
        question_words = set(question.split())
        
        # Simple matching: if significant overlap, return this FAQ
        overlap = query_words & question_words
        # Require 4 or more common words for non-priority matches
        if len(overlap) >= 4:
            return {
                "question": faq.get("question", ""),
                "answer": faq.get("answer", "")
            }
    
    return None
