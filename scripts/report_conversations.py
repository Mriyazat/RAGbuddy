"""Generate detailed Q&A report from saved conversations."""
import json
import os
from collections import defaultdict
from datetime import datetime

CONVERSATIONS_DIR = "conversations"
OUTPUT_FILE = "conversation_report.md"


def main():
    reports = []
    by_course = defaultdict(list)
    all_qa = []
    total_faq = 0
    total_llm = 0
    emails_seen = set()

    if not os.path.exists(CONVERSATIONS_DIR):
        print(f"No {CONVERSATIONS_DIR} folder found.")
        return

    files = sorted([f for f in os.listdir(CONVERSATIONS_DIR) if f.endswith(".json")])

    for filename in files:
        filepath = os.path.join(CONVERSATIONS_DIR, filename)
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue

        session_id = data.get("session_id", filename[:-5])
        course = data.get("course", "?")
        email = data.get("email", "")
        created = data.get("created_at", "")[:19].replace("T", " ")
        duration = data.get("duration_seconds", 0)
        summary = data.get("summary", {})
        messages = data.get("messages", [])

        if email:
            emails_seen.add(email)

        pairs = []
        for i, m in enumerate(messages):
            if m.get("role") == "user":
                q = m.get("content", "").strip()
                a = ""
                a_source = ""
                a_time = 0
                if i + 1 < len(messages) and messages[i + 1].get("role") == "assistant":
                    a = messages[i + 1].get("content", "").strip()
                    a_source = messages[i + 1].get("source", "")
                    a_time = messages[i + 1].get("response_time_ms", 0) or 0
                if q:
                    pairs.append((q, a, a_source, a_time))
                    all_qa.append((course, q, a, a_source))
                    by_course[course].append((q, a, a_source, a_time))
                    if a_source == "faq_select":
                        total_faq += 1
                    else:
                        total_llm += 1

        if pairs:
            reports.append({
                "session_id": session_id,
                "course": course,
                "email": email or "(skipped)",
                "created": created,
                "duration": duration,
                "pairs": pairs,
                "summary": summary,
            })

    lines = [
        "# Chemistry Bot — Conversation Report",
        "",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"**Total sessions:** {len(reports)}",
        f"**Unique users (by email):** {len(emails_seen)}",
        f"**Total Q&A pairs:** {len(all_qa)}",
        f"**FAQ selections:** {total_faq} | **LLM-generated:** {total_llm}",
        "",
        "---",
        "",
    ]

    for course in sorted(by_course.keys()):
        qa_list = by_course[course]
        lines.append(f"## {course} ({len(qa_list)} questions)")
        lines.append("")
        for i, (q, a, source, resp_time) in enumerate(qa_list, 1):
            tag = f"[{source}]" if source else ""
            time_tag = f" ({resp_time}ms)" if resp_time else ""
            lines.append(f"### Q{i} {tag}{time_tag}")
            lines.append(f"**Question:** {q}")
            lines.append("")
            a_display = a[:1000] + "..." if len(a) > 1000 else a
            lines.append(f"**Answer:** {a_display}")
            lines.append("")
        lines.append("---")
        lines.append("")

    lines.append("## Session Details")
    lines.append("")
    lines.append("| Session | Course | Email | Started | Duration | Q&As | FAQ | LLM | Avg Response |")
    lines.append("|---------|--------|-------|---------|----------|------|-----|-----|--------------|")
    for r in reports:
        s = r["summary"]
        dur = f"{r['duration']}s" if r['duration'] else "?"
        avg = f"{s.get('avg_response_time_ms', 0)}ms" if s else "?"
        faq_c = s.get("faq_selections", 0) if s else 0
        llm_c = s.get("llm_generated_answers", 0) if s else 0
        lines.append(
            f"| {r['session_id'][:8]}... | {r['course']} | {r['email']} | "
            f"{r['created']} | {dur} | {len(r['pairs'])} | {faq_c} | {llm_c} | {avg} |"
        )

    report_text = "\n".join(lines)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(report_text)

    print(f"Report written to {OUTPUT_FILE}")
    print(f"Sessions: {len(reports)}, Total Q&As: {len(all_qa)}")
    print(f"  FAQ selections: {total_faq}, LLM answers: {total_llm}")
    print(f"  Unique users: {len(emails_seen)}")
    for c in sorted(by_course.keys()):
        print(f"  {c}: {len(by_course[c])} questions")


if __name__ == "__main__":
    main()
