"""
Query router - TRUE RAG approach.
Include all available context and let the LLM find relevant information.
No keyword matching - just pass everything to the LLM.
"""
from typing import Optional, Tuple
from app.services import faq_handler, json_handler, labmanual_handler, openai_service


async def route_and_answer(
    course: str,
    query: str,
    conversation_history: list
) -> Tuple[str, Optional[dict]]:
    """
    TRUE RAG approach:
    1. Gather ALL available context
    2. Try to search lab manual for additional context
    3. Let the LLM find relevant information and generate answer
    """
    
    # Check if query is just a number (FAQ selection)
    # Only treat as FAQ if: it's a valid FAQ number (1-N) AND the bot wasn't
    # just asking for a section number or other follow-up info
    query_stripped = query.strip()
    if query_stripped.isdigit():
        number = int(query_stripped)
        max_faq = faq_handler.get_faq_count(course)
        
        bot_asked_followup = False
        if conversation_history:
            last_msg = conversation_history[-1].get("content", "").lower()
            followup_phrases = ["section number", "section", "which section",
                                "odd or even", "lab section", "more info",
                                "provide your", "what is your"]
            bot_asked_followup = any(p in last_msg for p in followup_phrases)
        
        if 1 <= number <= max_faq and not bot_asked_followup:
            faq = faq_handler.get_faq_by_number(course, number)
            if faq:
                return faq["answer"], None
    
    # Build context - include ALL available data
    context_parts = []
    
    # 1. FAQ - predefined questions and answers
    faq_context = json_handler.get_faq_context(course)
    if faq_context:
        context_parts.append(faq_context)
    
    # 2. Course outline - lectures, materials, grading, policies
    outline_context = json_handler.get_course_outline_context(course)
    if outline_context:
        context_parts.append(outline_context)
    
    # 3. Lab schedule - week by week activities
    schedule_context = json_handler.get_schedule_context(course)
    if schedule_context:
        context_parts.append(schedule_context)
    
    # 4. TA information - names, emails, sections
    ta_context = json_handler.get_ta_context(course)
    if ta_context:
        context_parts.append(ta_context)
    
    # 5. Purple page - lab absence policies
    purple_page = json_handler.get_purple_page_context()
    if purple_page:
        context_parts.append(purple_page)
    
    # 6. Course outline PDF - DocTree search as fallback for JSON gaps
    try:
        outline_pdf_result = await labmanual_handler.search_course_outline(course, query)
        if outline_pdf_result and outline_pdf_result.get("content"):
            context_parts.append(f"# Course Outline (PDF Source)\n\n{outline_pdf_result['content']}")
    except Exception as e:
        print(f"Course outline PDF search error (non-critical): {e}")

    # 7. Lab manual - targeted search using DocTree (precise and lighter)
    lab_result = None
    try:
        lab_result = await labmanual_handler.search_lab_manual(course, query)
        if lab_result and lab_result.get("content"):
            context_parts.append(f"# Lab Manual Content\n\n{lab_result['content']}")
    except Exception as e:
        print(f"Lab manual search error (non-critical): {e}")

    # If no specific section found, at least include the topics so LLM knows coverage
    if not lab_result:
        labmanual_topics = labmanual_handler.get_labmanual_topics_context(course)
        if labmanual_topics:
            context_parts.append(labmanual_topics)
    
    # Combine context
    full_context = "\n\n---\n\n".join(context_parts) if context_parts else ""
    
    if not full_context:
        return (
            "I don't have information for this course yet. "
            "Please contact your instructor or TA for assistance."
        ), None
    
    # Generate answer
    answer = await openai_service.generate_answer(
        query=query,
        context=full_context,
        conversation_history=conversation_history,
        course=course
    )
    
    return answer, None
