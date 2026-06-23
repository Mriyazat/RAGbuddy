"""Handler for lab-manual / course-outline queries.

Uses pre-built DocTree indices (`data/<COURSE>_*_tree.json`) to find the most
relevant section of a PDF for a question, then extracts the actual text of
those pages with PyMuPDF and feeds it back to the answer LLM.
"""
import json
import os
from typing import List, Optional

import pymupdf
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

LLM_BASE_URL = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")
LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or "EMPTY"
LLM_MODEL_FAST = os.getenv("LLM_MODEL_FAST") or os.getenv("LLM_MODEL", "gpt-4o-mini")


def _client() -> AsyncOpenAI:
    kwargs = {"api_key": LLM_API_KEY}
    if LLM_BASE_URL:
        kwargs["base_url"] = LLM_BASE_URL
    return AsyncOpenAI(**kwargs)


client = _client()

# In-process caches for tree JSON + parsed PDF pages
_tree_cache: dict = {}
_pdf_cache: dict = {}

# Lab manual locations under source_documents/
PDF_PATHS = {
    "CHEM1040": {
        "path": "source_documents/1040/W26 CHEM1040 Introduction to the Lab Manual.pdf",
        "filename": "CHEM1040_Lab_Manual.pdf",
    },
    "CHEM1050": {
        "path": "source_documents/1050/W26 CHEM 1050 Introduction to the Lab Manual.pdf",
        "filename": "CHEM1050_Lab_Manual.pdf",
    },
}

# Course outlines (used as a PDF fallback when JSON outline lacks detail)
OUTLINE_PDF_PATHS = {
    "CHEM1040": "source_documents/1040/W26 CHEM1040 CourseOutline.pdf",
    "CHEM1050": "source_documents/1050/W26 CHEM1050 Course Outline.pdf",
}


# ── PDF + tree loading ──────────────────────────────────────────────────────

def load_pdf_pages(course: str) -> Optional[List[str]]:
    """Load and cache all pages of a course's lab-manual PDF as plain text."""
    if course in _pdf_cache:
        return _pdf_cache[course]

    pdf_info = PDF_PATHS.get(course)
    if not pdf_info or not os.path.exists(pdf_info["path"]):
        if pdf_info:
            print(f"PDF not found: {pdf_info['path']}")
        return None

    try:
        doc = pymupdf.open(pdf_info["path"])
        pages = [page.get_text() for page in doc]
        doc.close()
        _pdf_cache[course] = pages
        print(f"Loaded {len(pages)} pages from {pdf_info['path']}")
        return pages
    except Exception as exc:
        print(f"Error loading PDF: {exc}")
        return None


def load_tree(course: str) -> Optional[dict]:
    """Load the DocTree JSON index for a course's lab manual."""
    if course in _tree_cache:
        return _tree_cache[course]

    filepath = f"data/{course}_labmanual_tree.json"
    if not os.path.exists(filepath):
        return None

    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    _tree_cache[course] = data
    return data


def flatten_tree(structure: list) -> list:
    flat = []
    for node in structure:
        flat.append(node)
        if "nodes" in node:
            flat.extend(flatten_tree(node["nodes"]))
    return flat


def get_tree_structure_text(structure: list) -> str:
    lines = []
    for node in flatten_tree(structure):
        node_id = node.get("node_id", "")
        title = node.get("title", "Untitled")
        start = node.get("start_index", "?")
        end = node.get("end_index", "?")
        summary = node.get("summary", "")[:300]
        lines.append(f"[{node_id}] {title} (Pages {start}-{end})")
        if summary:
            lines.append(f"    → {summary}...")
    return "\n".join(lines)


def get_labmanual_topics_context(course: str) -> Optional[str]:
    """Return a short topic outline of the lab manual (no LLM call)."""
    tree_data = load_tree(course)
    if not tree_data:
        return None

    structure = tree_data.get("structure", [])
    if not structure:
        return None

    context = f"# Lab Manual Topics for {course}\n\nThe lab manual covers these topics:\n\n"
    for node in structure:
        title = node.get("title", "Untitled")
        summary = node.get("summary", "")[:200]
        context += f"**{title}**\n{summary}...\n\n"
    return context


def get_pages_text(pages: List[str], start_page: int, end_page: int) -> str:
    parts = []
    for page_num in range(start_page - 1, min(end_page, len(pages))):
        if 0 <= page_num < len(pages):
            parts.append(f"--- Page {page_num + 1} ---\n{pages[page_num]}")
    return "\n\n".join(parts)


# ── DocTree-driven search ───────────────────────────────────────────────────

async def _ask_llm_for_section(prompt: str) -> Optional[dict]:
    response = await client.chat.completions.create(
        model=LLM_MODEL_FAST,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    content = response.choices[0].message.content.strip()
    if content.startswith("```"):
        content = content.split("```")[1]
        if content.startswith("json"):
            content = content[4:]
    try:
        return json.loads(content.strip())
    except json.JSONDecodeError:
        return None


async def search_lab_manual(course: str, query: str) -> Optional[dict]:
    """Find the most relevant section of the lab manual for `query`."""
    tree_data = load_tree(course)
    pdf_pages = load_pdf_pages(course)
    if not tree_data or not pdf_pages:
        return None

    structure = tree_data.get("structure", [])
    if not structure:
        return None

    tree_text = get_tree_structure_text(structure)

    search_prompt = f"""You are searching a chemistry lab manual ({course}).
Find the most relevant section(s) for this question.

Question: {query}

Lab Manual Table of Contents:
{tree_text}

Return JSON:
{{
    "thinking": "Your reasoning",
    "best_section": "node_id of most relevant section",
    "additional_sections": ["other relevant node_ids if any"]
}}

Pick the section(s) most likely to answer the question. Return JSON only."""

    result = await _ask_llm_for_section(search_prompt)
    if not result:
        return None

    best_section = result.get("best_section")
    additional = result.get("additional_sections", [])
    if not best_section:
        return None

    node_ids = [best_section] + additional[:2]
    flat_nodes = flatten_tree(structure)

    relevant_content = []
    all_pages = []
    primary_title = ""
    primary_page = None

    for node_id in node_ids:
        for node in flat_nodes:
            if node.get("node_id") == node_id:
                start = node.get("start_index", 1)
                end = node.get("end_index", start)
                title = node.get("title", "Section")
                page_text = get_pages_text(pdf_pages, start, end)
                if page_text:
                    relevant_content.append(f"## {title}\n\n{page_text}")
                    all_pages.extend(range(start, end + 1))
                    if not primary_title:
                        primary_title = title
                        primary_page = start
                break

    if not relevant_content:
        return None

    pdf_info = PDF_PATHS.get(course, {})
    return {
        "content": "\n\n---\n\n".join(relevant_content),
        "reference": {
            "title": primary_title,
            "page": primary_page,
            "course": course,
            "pdf_path": pdf_info.get("path", ""),
            "filename": pdf_info.get("filename", f"{course}_Lab_Manual.pdf"),
        },
        "all_pages": sorted(set(all_pages)),
        "sections": [primary_title],
    }


def get_pdf_download_info(course: str) -> Optional[dict]:
    return PDF_PATHS.get(course)


# ── Course outline PDF (DocTree fallback) ──────────────────────────────────

_outline_tree_cache: dict = {}
_outline_pdf_cache: dict = {}


def load_outline_tree(course: str) -> Optional[dict]:
    if course in _outline_tree_cache:
        return _outline_tree_cache[course]

    filepath = f"data/{course}_course_outline_tree.json"
    if not os.path.exists(filepath):
        return None

    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    _outline_tree_cache[course] = data
    return data


def load_outline_pdf_pages(course: str) -> Optional[List[str]]:
    if course in _outline_pdf_cache:
        return _outline_pdf_cache[course]

    pdf_path = OUTLINE_PDF_PATHS.get(course)
    if not pdf_path or not os.path.exists(pdf_path):
        return None

    try:
        doc = pymupdf.open(pdf_path)
        pages = [page.get_text() for page in doc]
        doc.close()
        _outline_pdf_cache[course] = pages
        print(f"Loaded {len(pages)} outline pages from {pdf_path}")
        return pages
    except Exception as exc:
        print(f"Error loading outline PDF: {exc}")
        return None


async def search_course_outline(course: str, query: str) -> Optional[dict]:
    """DocTree search over the course-outline PDF (fallback for JSON gaps)."""
    tree_data = load_outline_tree(course)
    pdf_pages = load_outline_pdf_pages(course)
    if not tree_data or not pdf_pages:
        return None

    structure = tree_data.get("structure", [])
    if not structure:
        return None

    tree_text = get_tree_structure_text(structure)

    search_prompt = f"""You are searching a university course outline for {course}.
Find the most relevant section(s) for this question.

Question: {query}

Course Outline Sections:
{tree_text}

Return JSON:
{{
    "thinking": "Your reasoning",
    "best_section": "node_id of most relevant section",
    "additional_sections": ["other relevant node_ids if any"]
}}

Pick the section(s) most likely to answer the question. Return JSON only."""

    result = await _ask_llm_for_section(search_prompt)
    if not result:
        return None

    best_section = result.get("best_section")
    additional = result.get("additional_sections", [])
    if not best_section:
        return None

    node_ids = [best_section] + additional[:2]
    flat_nodes = flatten_tree(structure)

    relevant_content = []
    for node_id in node_ids:
        for node in flat_nodes:
            if node.get("node_id") == node_id:
                start = node.get("start_index", 1)
                end = node.get("end_index", start)
                title = node.get("title", "Section")
                page_text = get_pages_text(pdf_pages, start, end)
                if page_text:
                    relevant_content.append(f"## {title}\n\n{page_text}")
                break

    if not relevant_content:
        return None

    return {"content": "\n\n---\n\n".join(relevant_content)}
