r"""Convert a Word (.docx) or Excel (.xlsx) document into a curated JSON file
that drops straight into Chemistry Buddy's `data/` knowledge base.

Two paths exist for any new document:

    Path A  (this script)   structured docx/xlsx  ->  data/<name>.json
                            FAQs, TA lists, schedules, policies, etc.
                            Loaded as context on every query.

    Path B  (DocTree)       long PDFs             ->  data/<name>_tree.json
                            Lab manuals, course outlines.
                            Searched at query time and quoted page-by-page.

Usage:

    # FAQ document
    python scripts/convert_to_json.py \
        --input  source_documents/1140/CHEM1140\ FAQ.docx \
        --kind   faq \
        --course CHEM1140 \
        --output data/CHEM1140_faq.json

    # TA list spreadsheet
    python scripts/convert_to_json.py \
        --input  "source_documents/1140/W26 CHEM1140 Lab TA List.xlsx" \
        --kind   ta_list \
        --course CHEM1140

The script:
  1. Reads the document into plain text (paragraphs + tables for .docx, all
     non-empty cells per sheet for .xlsx).
  2. Asks the configured LLM (LLM_BASE_URL / LLM_MODEL_FAST in your .env)
     to re-cast the content into a known JSON schema.
  3. Validates that the output is JSON and writes it to data/<name>.json.

Inspect the output before committing it -- LLM extraction is excellent but
not infallible.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "DocTree"))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

import openai

LLM_BASE_URL = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")
LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or "EMPTY"
LLM_MODEL = os.getenv("LLM_MODEL_FAST") or os.getenv("LLM_MODEL", "gpt-4o-mini")


# ── Reading source files ────────────────────────────────────────────────────

def read_docx(path: Path) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise SystemExit(
            "python-docx is required for .docx input. Install with: "
            "pip install python-docx"
        ) from exc

    doc = Document(path)
    parts: list[str] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            parts.append(text)

    for tbl_idx, table in enumerate(doc.tables, 1):
        parts.append(f"\n[Table {tbl_idx}]")
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            parts.append(" | ".join(cells))

    return "\n".join(parts)


def read_xlsx(path: Path) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise SystemExit(
            "openpyxl is required for .xlsx input. Install with: "
            "pip install openpyxl"
        ) from exc

    wb = load_workbook(path, data_only=True)
    parts: list[str] = []
    for sheet in wb.worksheets:
        parts.append(f"\n[Sheet: {sheet.title}]")
        for row in sheet.iter_rows(values_only=True):
            if any(cell not in (None, "") for cell in row):
                parts.append(" | ".join("" if c is None else str(c) for c in row))
    return "\n".join(parts)


# ── Target schemas ──────────────────────────────────────────────────────────
#
# Each schema gives the LLM (a) a one-line description, and (b) a small but
# complete example that pins down the exact field names. Add a new entry
# here when Chemistry Buddy needs a new "kind" of document.

SCHEMAS = {
    "faq": {
        "description": "Frequently asked questions and answers.",
        "example": {
            "course": "CHEM1140",
            "faq_count": 2,
            "faqs": [
                {
                    "question": "Where should I go for lab-related assistance?",
                    "answer": "Three options exist: (1) the Lab Course Forum, (2) your assigned wet-lab TA, (3) the Chemistry Learning Centre."
                },
                {
                    "question": "How do I identify my lab TA?",
                    "answer": "The four digits after the course code are your section number; cross-reference the TA list under Module Zero on CourseLink."
                }
            ]
        }
    },

    "ta_list": {
        "description": "Lab TA roster: who teaches which section, when, and where.",
        "example": {
            "course": "CHEM1140",
            "semester": "W26",
            "semester_name": "Winter 2026",
            "total_lab_slots": 1,
            "total_tas": 1,
            "note": "Each lab slot typically covers 2 section numbers (odd/even pairs).",
            "sections": [
                {
                    "sections": ["0101", "0102"],
                    "lab_time": "Monday 2:30 PM",
                    "room": "SSC 2105",
                    "ta_name": "Jane Doe",
                    "ta_email": "jdoe@uoguelph.ca"
                }
            ],
            "ta_directory": [
                {
                    "name": "Jane Doe",
                    "email": "jdoe@uoguelph.ca",
                    "assigned_sections": [
                        {"sections": ["0101", "0102"], "lab_time": "Monday 2:30 PM", "room": "SSC 2105"}
                    ]
                }
            ]
        }
    },

    "lab_schedule": {
        "description": "Week-by-week lab activities, split into Acid (odd) and Base (even) tracks.",
        "example": {
            "course": "CHEM1140",
            "semester": "W26",
            "semester_name": "Winter 2026",
            "lab_location": "SSC 2105",
            "schedule_rules": {
                "odd_sections": "Sections ending in odd digits follow the WEEK ACID schedule.",
                "even_sections": "Sections ending in even digits follow the WEEK BASE schedule.",
                "example": "Section 0108 -> WEEK BASE."
            },
            "weeks": [
                {
                    "week_number": 1,
                    "date_range": "Jan 5 - 9",
                    "is_break": False,
                    "week_acid": {"activity": "No labs", "requirements": "Lab manual sale", "go_to_lab": False},
                    "week_base": {"activity": "No labs", "requirements": "Lab manual sale", "go_to_lab": False}
                }
            ],
            "deadlines": [],
            "important_notes": []
        }
    },

    "policy": {
        "description": "Department policy or memo (e.g. lab absences, safety rules).",
        "example": {
            "document": "Purple Page for Lab Absences",
            "applies_to": ["CHEM1040", "CHEM1050", "CHEM1140"],
            "semester": "F25/W26",
            "key_points": [
                "Missed wet lab = zero for that lab.",
                "Best 6 of 8 lab grades count toward the final lab grade."
            ],
            "sections": {
                "missed_wet_lab": {
                    "title": "Missed Wet Lab",
                    "policy": "Make-up labs are not permitted.",
                    "consequence": "Absence = zero for that lab."
                }
            },
            "content": "<full original text, preserved verbatim>"
        }
    },

    "generic": {
        "description": "Free-form structured JSON. The model picks reasonable field names.",
        "example": {
            "title": "<short title>",
            "summary": "<one-paragraph summary>",
            "sections": [{"heading": "...", "content": "..."}]
        }
    },
}


# ── LLM call ────────────────────────────────────────────────────────────────

def _client_kwargs() -> dict:
    kwargs = {"api_key": LLM_API_KEY}
    if LLM_BASE_URL:
        kwargs["base_url"] = LLM_BASE_URL
    return kwargs


def call_llm(prompt: str) -> str:
    client = openai.OpenAI(**_client_kwargs())
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    return response.choices[0].message.content.strip()


def extract_json(content: str) -> dict:
    """Pull a JSON object out of an LLM response, stripping any markdown fences."""
    text = content.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.rsplit("```", 1)[0]
    return json.loads(text.strip())


def build_prompt(kind: str, course: str | None, raw_text: str) -> str:
    schema = SCHEMAS[kind]
    course_line = f"Course: {course}\n" if course else ""
    return (
        f"You are converting a chemistry-department document into a curated "
        f"JSON file for a course chatbot.\n\n"
        f"Target schema kind: {kind}\n"
        f"Schema description: {schema['description']}\n\n"
        f"Match this exact JSON shape (field names must be identical; "
        f"add as many array entries as the source document supports):\n"
        f"```json\n{json.dumps(schema['example'], indent=2)}\n```\n\n"
        f"{course_line}"
        f"Source document text follows. Extract every relevant detail. "
        f"Preserve the original wording inside string values where possible. "
        f"Do not invent facts that are not present in the document.\n\n"
        f"---\n{raw_text}\n---\n\n"
        f"Return ONLY the JSON object, nothing else."
    )


# ── Driver ──────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert a Word/Excel document into curated JSON for Chemistry Buddy."
    )
    parser.add_argument("--input", required=True,
                        help="Path to a .docx or .xlsx source document.")
    parser.add_argument("--kind", required=True, choices=list(SCHEMAS.keys()),
                        help="Which target schema to produce.")
    parser.add_argument("--course", default=None,
                        help="Course code to embed in the JSON (e.g. CHEM1140).")
    parser.add_argument("--output", default=None,
                        help="Output JSON path. Defaults to data/<input-stem>.json")
    args = parser.parse_args()

    src = Path(args.input)
    if not src.exists():
        raise SystemExit(f"Input file not found: {src}")

    suffix = src.suffix.lower()
    if suffix == ".docx":
        raw = read_docx(src)
    elif suffix == ".xlsx":
        raw = read_xlsx(src)
    else:
        raise SystemExit(f"Unsupported file type {suffix!r}. Use .docx or .xlsx.")

    if not raw.strip():
        raise SystemExit("Source document appears to be empty.")

    output = Path(args.output) if args.output else (
        PROJECT_ROOT / "data" / f"{src.stem}.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)

    print(f"Reading        : {src}")
    print(f"Schema kind    : {args.kind}  ({SCHEMAS[args.kind]['description']})")
    print(f"LLM model      : {LLM_MODEL}")
    print(f"LLM endpoint   : {LLM_BASE_URL or '(default OpenAI)'}")
    print(f"Output         : {output}")

    response = call_llm(build_prompt(args.kind, args.course, raw))
    try:
        data = extract_json(response)
    except json.JSONDecodeError as exc:
        debug_path = output.with_suffix(".raw.txt")
        debug_path.write_text(response, encoding="utf-8")
        raise SystemExit(
            f"LLM response was not valid JSON ({exc}). "
            f"Raw output written to {debug_path} for inspection."
        )

    with open(output, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"\nWrote {output}  ({len(json.dumps(data))} bytes)")
    print("Inspect the file before committing -- LLM extraction is not infallible.")


if __name__ == "__main__":
    main()
