"""Build DocTree indices for the Chemistry Buddy source PDFs in source_documents/.

Run from the project root:
    python scripts/generate_trees.py
"""
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "DocTree"))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

from doctree import build_doctree


# (input_pdf, output_json) pairs. Add new ones here when you add documents.
JOBS = [
    ("source_documents/1040/W26 CHEM1040 Introduction to the Lab Manual.pdf",
     "data/CHEM1040_labmanual_tree.json"),
    ("source_documents/1050/W26 CHEM 1050 Introduction to the Lab Manual.pdf",
     "data/CHEM1050_labmanual_tree.json"),
    ("source_documents/1040/W26 CHEM1040 CourseOutline.pdf",
     "data/CHEM1040_course_outline_tree.json"),
    ("source_documents/1050/W26 CHEM1050 Course Outline.pdf",
     "data/CHEM1050_course_outline_tree.json"),
]


def generate(pdf_path: str, output_path: str) -> bool:
    print(f"\n{'=' * 60}\nProcessing: {pdf_path}\n{'=' * 60}")

    abs_pdf = PROJECT_ROOT / pdf_path
    abs_out = PROJECT_ROOT / output_path
    if not abs_pdf.exists():
        print(f"ERROR: missing source PDF -> {abs_pdf}")
        return False

    try:
        result = build_doctree(
            str(abs_pdf),
            model=os.getenv("LLM_MODEL_FAST") or os.getenv("LLM_MODEL"),
            if_add_node_summary="yes",
            if_add_doc_description="yes",
            if_add_node_id="yes",
        )
        abs_out.parent.mkdir(parents=True, exist_ok=True)
        with open(abs_out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)

        print(f"OK -> {abs_out}")
        structure = result.get("structure", []) or []
        print(f"   doc_name        : {result.get('doc_name', 'Unknown')}")
        print(f"   top-level nodes : {len(structure)}")
        return True
    except Exception as exc:
        print(f"FAILED: {exc}")
        import traceback
        traceback.print_exc()
        return False


def main() -> None:
    print("=" * 60)
    print("DocTree generation for Chemistry Buddy source documents")
    print("=" * 60)
    print(f"LLM endpoint: {os.getenv('LLM_BASE_URL') or '(default OpenAI)'}")
    print(f"LLM model   : {os.getenv('LLM_MODEL_FAST') or os.getenv('LLM_MODEL') or 'gpt-4o-mini'}")

    ok = sum(generate(src, dst) for src, dst in JOBS)
    print(f"\n{'=' * 60}\nFinished: {ok}/{len(JOBS)} trees built\n{'=' * 60}")


if __name__ == "__main__":
    main()
