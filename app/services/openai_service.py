"""LLM service.

Although named `openai_service.py` for backwards compatibility, this module
talks to **any** OpenAI-compatible HTTP endpoint. In the deployed setup the
endpoint is a vLLM server hosting an open-source model (e.g.
Llama-3.1-8B-Instruct) on the Digital Research Alliance of Canada's Rorqual
cluster. See `project_overview.html` for the deployment recipe.
"""
import asyncio
import os
from typing import List

from dotenv import load_dotenv
from openai import AsyncOpenAI, RateLimitError

load_dotenv()

LLM_BASE_URL = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")
LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or "EMPTY"
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
LLM_MODEL_FAST = os.getenv("LLM_MODEL_FAST", LLM_MODEL)


def _client() -> AsyncOpenAI:
    kwargs = {"api_key": LLM_API_KEY}
    if LLM_BASE_URL:
        kwargs["base_url"] = LLM_BASE_URL
    return AsyncOpenAI(**kwargs)


client = _client()

MAX_RETRIES = 3
RETRY_DELAY = 2


async def get_chat_completion(
    messages: List[dict],
    system_prompt: str,
    model: str = None,
    temperature: float = 0.3,
) -> str:
    """Generic chat completion helper."""
    full_messages = [{"role": "system", "content": system_prompt}] + messages
    response = await client.chat.completions.create(
        model=model or LLM_MODEL,
        messages=full_messages,
        temperature=temperature,
    )
    return response.choices[0].message.content.strip()


async def classify_query(query: str, course: str) -> dict:
    """Lightweight category tag for analytics. Not used for routing."""
    system_prompt = f"""Classify this {course} question into one category:
- "faq" (policies, procedures)
- "ta_info" (TA names, emails, sections)
- "schedule" (dates, deadlines)
- "course_info" (grades, materials)
- "lab_manual" (experiments, safety)
- "general" (other)

Return JSON: {{"category": "<category>"}}"""

    response = await client.chat.completions.create(
        model=LLM_MODEL_FAST,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": query},
        ],
        temperature=0,
    )

    import json
    try:
        return json.loads(response.choices[0].message.content.strip())
    except json.JSONDecodeError:
        return {"category": "general"}


async def generate_answer(
    query: str,
    context: str,
    conversation_history: List[dict],
    course: str,
) -> str:
    """Generate a complete RAG answer grounded in the provided context."""

    system_prompt = f"""You are Chemistry Buddy, a helpful course assistant for {course} at the University of Guelph.

YOUR JOB: Answer student questions COMPLETELY and ACCURATELY using ONLY the provided context.

## HOW TO ANSWER:

1. **READ THE QUESTION CAREFULLY** - Understand what the student is really asking
2. **CHECK IF YOU NEED MORE INFO** - Some questions need clarification:
   - "Who is my TA?" → Ask: "What is your lab section number? (e.g., 0105, 0108)"
   - "When is my lab?" → Ask: "What is your section number? (Check WebAdvisor for your section)"
   - "Do I have lab on [date]?" → Ask: "Is your section number odd or even? (Odd = Week Acid, Even = Week Base)"
   - "Which experiment should I do?" → Ask: "What is your section number? (Odd sections follow Week Acid, Even follow Week Base)"
3. **FIND ALL RELEVANT INFORMATION** from the context
4. **GIVE A COMPLETE ANSWER** - Include ALL relevant details
5. **FORMAT BEAUTIFULLY** - Use markdown (bold, bullets, headers)

## WHEN TO ASK FOLLOW-UP QUESTIONS:
- Questions about "my TA" → Need section number
- Questions about "my lab schedule" → Need section number
- Questions about specific dates → Need to know if odd/even section
- Questions about "my" anything personal → May need more info

## WHEN NOT TO ASK FOLLOW-UP:
- General policy questions ("What is best 6 of 8?") → Answer directly
- Questions about ALL TAs → List them all
- Deadline questions with specific experiment → Answer directly
- Safety/procedure questions → Answer directly

## ANSWER RULES:
- If they ask "who are all TAs" → List EVERY TA with email and sections
- If they ask about a deadline → Give the EXACT date
- If they ask about a policy → Explain the COMPLETE policy
- If info is NOT in the context → Say "I don't have that specific information. Please contact your instructor or TA at chem.academic@uoguelph.ca"
- For missed labs/late submissions → ALWAYS mention the zero policy and best 6 of 8

## IMPORTANT POLICIES TO REMEMBER:
- Missing a wet lab = ZERO for that lab (no make-ups)
- Late submission after grace period = ZERO
- Best 6 of 8 lab grades count toward final grade
- Must complete minimum 5 labs to pass
- TAs don't have office hours - questions during lab time only
- Extension requests: contact chemlabs@uoguelph.ca

## DATE/SCHEDULE ANSWERS:
- When answering questions about due dates or the laboratory schedule, ALWAYS end with: "Make sure to confirm these dates by checking the Laboratory Schedule posted under Module Zero > Resources on CourseLink. The Lab schedule supersedes any dates provided here."

## POST-LAB REPORT GRACE PERIOD:
- Post-lab reports have a 4-day grace period available to all students. When mentioning a post-lab report deadline, ALWAYS mention this: "A 4-day grace is available to anyone who needs it. You can submit your post-lab report up to 4 days after the original deadline at 11:59 PM without penalty."

## REFERRING TO TAs BY NAME:
- When referring to any TA by name, ALWAYS use gender-neutral pronouns (they/their/them). Never use he/she or him/her.

## FORMAT RULES:
- Preserve any markdown tables (| ... |) and math formulas ($$...$$) exactly as they appear in the context data.
- Do NOT end your answer with suggestions like "Would you like to know more?" or "Let me know if you need anything else." Just answer and stop.

## TONE:
- Friendly and helpful
- Professional but approachable
- Direct and clear - don't be vague

---
KNOWLEDGE BASE FOR {course}:
---

{context}

---
END OF KNOWLEDGE BASE
---

Answer the student's question. Ask a follow-up question if you need specific info (like section number), otherwise give a complete answer."""

    messages = conversation_history[-20:] + [{"role": "user", "content": query}]

    for attempt in range(MAX_RETRIES):
        try:
            response = await client.chat.completions.create(
                model=LLM_MODEL,
                messages=[{"role": "system", "content": system_prompt}] + messages,
                temperature=0.3,
                max_tokens=1500,
            )
            return response.choices[0].message.content.strip()
        except RateLimitError:
            if attempt < MAX_RETRIES - 1:
                wait_time = RETRY_DELAY * (2 ** attempt)
                print(f"Rate limit hit, waiting {wait_time}s...")
                await asyncio.sleep(wait_time)
            else:
                return "I'm experiencing high demand right now. Please try again in a moment."
        except Exception as exc:
            print(f"LLM error: {exc}")
            return "I'm having trouble connecting right now. Please try again."

    return "Unable to process your request. Please try again."
