"""Handler for JSON knowledge base - passes full context to LLM."""
import json
import os
from typing import Optional

# Cache for JSON data
_json_cache = {}


def load_json(course: str, data_type: str) -> dict:
    """Load JSON data for a course and type."""
    cache_key = f"{course}_{data_type}"
    if cache_key in _json_cache:
        return _json_cache[cache_key]
    
    filepath = f"data/{course}_{data_type}.json"
    if not os.path.exists(filepath):
        return {}
    
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    _json_cache[cache_key] = data
    return data


def get_ta_context(course: str) -> Optional[str]:
    """Get ALL TA information as context for LLM."""
    data = load_json(course, "ta_list")
    if not data:
        return None
    
    # Format all TA data as clear context
    context = f"# TA Information for {course} ({data.get('semester', 'Current Semester')})\n\n"
    
    ta_list = data.get("ta_directory", [])
    context += f"## Total TAs: {len(ta_list)}\n\n"
    
    # Full TA details
    for i, ta in enumerate(ta_list, 1):
        context += f"### TA {i}: {ta.get('name', 'N/A')}\n"
        context += f"- Email: {ta.get('email', 'N/A')}\n"
        
        assigned = ta.get('assigned_sections', [])
        if assigned:
            context += "- Assigned Sections:\n"
            for section in assigned:
                sections = '/'.join(section.get('sections', []))
                context += f"  - Sections {sections}: {section.get('lab_time', '')} in Room {section.get('room', '')}\n"
        context += "\n"
    
    # Section lookup table
    sections = data.get("sections", [])
    if sections:
        context += "## Section Schedule\n"
        for s in sections:
            context += f"- Sections {'/'.join(s.get('sections', []))}: {s.get('ta_name', 'N/A')}, {s.get('lab_time', '')}, Room {s.get('room', '')}\n"
    
    return context


def get_schedule_context(course: str) -> Optional[str]:
    """Get ALL schedule information as context for LLM."""
    data = load_json(course, "lab_schedule")
    if not data:
        return None
    
    context = f"# Lab Schedule for {course} ({data.get('semester', 'Current')})\n\n"
    
    # Schedule rules
    rules = data.get("schedule_rules", {})
    if rules:
        context += "## Schedule Rules\n"
        context += f"- ODD section numbers (ending in 1,3,5,7,9): Follow WEEK ACID schedule\n"
        context += f"- EVEN section numbers (ending in 0,2,4,6,8): Follow WEEK BASE schedule\n"
        if rules.get("example"):
            context += f"- Example: {rules.get('example')}\n"
        context += "\n"
    
    # Deadlines
    deadlines = data.get("deadlines", [])
    if deadlines:
        context += "## All Deadlines\n"
        for d in deadlines:
            context += f"- {d}\n"
        context += "\n"
    
    # Week by week
    weeks = data.get("weeks", [])
    if weeks:
        context += "## Week-by-Week Schedule\n\n"
        for week in weeks:
            date_range = week.get("date_range", "").replace("\n", " - ")
            context += f"### Week {week.get('week_number', '?')} ({date_range})\n"
            
            acid = week.get("week_acid", {})
            base = week.get("week_base", {})
            
            if acid:
                activity = acid.get("activity", "N/A").replace("\n", ", ")
                reqs = acid.get("requirements", "").replace("\n", ", ")
                context += f"**ODD Sections (Week Acid):**\n"
                context += f"- Activity: {activity}\n"
                if reqs:
                    context += f"- Requirements: {reqs}\n"
                context += f"- Go to lab: {'Yes' if acid.get('go_to_lab') else 'No'}\n"
            
            if base:
                activity = base.get("activity", "N/A").replace("\n", ", ")
                reqs = base.get("requirements", "").replace("\n", ", ")
                context += f"**EVEN Sections (Week Base):**\n"
                context += f"- Activity: {activity}\n"
                if reqs:
                    context += f"- Requirements: {reqs}\n"
                context += f"- Go to lab: {'Yes' if base.get('go_to_lab') else 'No'}\n"
            
            context += "\n"
    
    # Important notes
    notes = data.get("important_notes", [])
    if notes:
        context += "## Important Notes\n"
        for note in notes:
            context += f"- {note}\n"
    
    return context


def get_course_outline_context(course: str) -> Optional[str]:
    """Get ALL course outline information as context for LLM."""
    data = load_json(course, "course_outline")
    if not data:
        return None
    
    context = f"# Course Outline for {course} ({data.get('semester', '')})\n\n"
    
    # Course title and description
    if data.get('title'):
        context += f"**Course Title:** {data.get('title')}\n\n"
    if data.get('calendar_description'):
        context += f"**Course Description:** {data.get('calendar_description')}\n\n"
    if data.get('prerequisites'):
        context += f"**Prerequisites:** {data.get('prerequisites')}\n\n"
    if data.get('credits'):
        context += f"**Credits:** {data.get('credits')}\n\n"
    
    # Course Coordinator
    coordinator = data.get('course_coordinator', {})
    if coordinator:
        context += "## Course Coordinator\n"
        context += f"- **Name:** {coordinator.get('name', 'N/A')}\n"
        if coordinator.get('email'):
            context += f"- **Email:** {coordinator.get('email')}\n"
        context += "\n"
    elif data.get('email'):
        # Some courses have email directly without coordinator object
        context += f"## Contact Email\n"
        context += f"- **Email:** {data.get('email')}\n\n"
    
    # Instructors and Lecture Sections
    instructors = data.get("instructors", [])
    if instructors:
        context += "## Instructors and Lecture Sections\n"
        for inst in instructors:
            if isinstance(inst, dict):
                context += f"- **{inst.get('name', 'N/A')}**\n"
                if inst.get('email'):
                    context += f"  - Email: {inst.get('email')}\n"
                # Handle both single section and multiple sections
                sections = inst.get('sections', [])
                if inst.get('section'):
                    sections = [inst.get('section')]
                if sections:
                    context += f"  - Lecture Section(s): {', '.join(sections)}\n"
                # Handle both single time and multiple times
                times = inst.get('times', [])
                if isinstance(times, str):
                    times = [times]
                if times:
                    for t in times:
                        context += f"  - Time: {t}\n"
                if inst.get('location'):
                    context += f"  - Location: {inst.get('location')}\n"
                if inst.get('office'):
                    context += f"  - Office: {inst.get('office')}\n"
                if inst.get('office_hours'):
                    context += f"  - Office Hours: {inst.get('office_hours')}\n"
        context += "\n"
        
        # Summary of all lecture sections
        context += "## Lecture Sections Summary\n"
        for inst in instructors:
            if isinstance(inst, dict):
                sections = inst.get('sections', [])
                if inst.get('section'):
                    sections = [inst.get('section')]
                times = inst.get('times', [])
                if isinstance(times, str):
                    times = [times]
                location = inst.get('location', 'TBA')
                name = inst.get('name', 'TBA')
                for i, sec in enumerate(sections):
                    time_str = times[i] if i < len(times) else (times[0] if times else 'TBA')
                    context += f"- **Section {sec}**: {name}, {time_str}, {location}\n"
        context += "\n"
    
    # Evaluation
    eval_data = data.get("evaluation", {})
    if eval_data:
        context += "## Evaluation & Grading\n"
        for comp in eval_data.get("components", []):
            name = comp.get("assessment", comp.get("name", ""))
            weight = comp.get("weight", "")
            date = comp.get("date", "")
            details = comp.get("details", "")
            context += f"- **{name}**: {weight}\n"
            if date:
                context += f"  - Date: {date}\n"
            if details:
                context += f"  - Details: {details}\n"
        
        schemes = eval_data.get("grading_schemes", {})
        if schemes:
            context += "\n### Grading Schemes\n"
            context += json.dumps(schemes, indent=2) + "\n"
        context += "\n"
    
    # Materials
    materials = data.get("materials_and_textbook", data.get("materials", {}))
    if materials:
        context += "## Required Materials & Textbooks\n"
        for item in materials.get("required", []):
            if isinstance(item, dict):
                item_name = item.get('item', item.get('name', ''))
                context += f"- **{item_name}**\n"
                if item.get('source'):
                    context += f"  - Where to buy: {item.get('source')}\n"
                if item.get('cost'):
                    context += f"  - Cost: {item.get('cost')}\n"
                if item.get('requirements'):
                    context += f"  - Requirements: {item.get('requirements')}\n"
                if item.get('notes'):
                    context += f"  - Note: {item.get('notes')}\n"
            else:
                context += f"- {item}\n"
        
        optional = materials.get("optional", [])
        if optional:
            context += "\n### Optional Materials\n"
            for item in optional:
                if isinstance(item, dict):
                    item_name = item.get('item', item.get('name', ''))
                    context += f"- **{item_name}**\n"
                    if item.get('title'):
                        context += f"  - Title: {item.get('title')}\n"
                    if item.get('editions'):
                        context += f"  - Editions: {item.get('editions')}\n"
                    if item.get('source'):
                        context += f"  - Where to buy: {item.get('source')}\n"
                    if item.get('cost'):
                        context += f"  - Cost: {item.get('cost')}\n"
                    if item.get('notes'):
                        context += f"  - Note: {item.get('notes')}\n"
                else:
                    context += f"- {item}\n"
        context += "\n"
    
    # Policy on missed work
    policy = data.get("policy_on_missed_work", {})
    if policy:
        context += "## Policy on Missed Work\n"
        
        if policy.get("lab_absences"):
            context += "### Lab Absences\n"
            lab = policy["lab_absences"]
            if isinstance(lab, dict):
                for key, value in lab.items():
                    context += f"- {key}: {value}\n"
            else:
                context += f"- {lab}\n"
        
        if policy.get("missed_midterm"):
            context += "### Missed Midterm\n"
            midterm = policy["missed_midterm"]
            if isinstance(midterm, dict):
                for key, value in midterm.items():
                    context += f"- {key}: {value}\n"
            else:
                context += f"- {midterm}\n"
        
        if policy.get("missed_final"):
            context += "### Missed Final Exam\n"
            final_exam = policy["missed_final"]
            if isinstance(final_exam, dict):
                for key, value in final_exam.items():
                    context += f"- {key}: {value}\n"
            else:
                context += f"- {final_exam}\n"
        context += "\n"
    
    # Learning outcomes
    outcomes = data.get("learning_outcomes", [])
    if outcomes:
        context += "## Learning Outcomes\n"
        for outcome in outcomes:
            context += f"- {outcome}\n"
        context += "\n"
    
    # Resources
    resources = data.get("resources", {})
    if resources:
        context += "## Resources\n"
        websites = resources.get("websites", [])
        for site in websites:
            if isinstance(site, dict):
                context += f"- **{site.get('name', '')}**: {site.get('description', '')}\n"
            else:
                context += f"- {site}\n"
        
        if resources.get("instructor_office_hours"):
            context += f"- **Instructor Office Hours**: {resources.get('instructor_office_hours')}\n"
        
        clc = resources.get("chemistry_learning_centre", {})
        if clc:
            context += f"- **Chemistry Learning Centre**: {clc.get('location', '')} - {clc.get('description', '')}\n"
        
        slg = resources.get("supported_learning_groups", {})
        if slg:
            context += f"- **Supported Learning Groups (SLGs)**: {slg.get('description', '')}\n"
        context += "\n"
    
    # Lecture Schedule
    lecture_schedule = data.get("lecture_schedule", [])
    if lecture_schedule:
        context += "## Lecture Schedule\n\n"
        for entry in lecture_schedule:
            if isinstance(entry, dict):
                if entry.get("final_exam"):
                    fe = entry["final_exam"]
                    context += f"### Final Exam\n"
                    context += f"- Date: {fe.get('date', 'TBA')}\n"
                    context += f"- Time: {fe.get('time', 'TBA')}\n"
                    context += f"- Format: {fe.get('format', 'TBA')}\n"
                    context += f"- Content: {fe.get('content', 'Cumulative')}\n\n"
                elif entry.get("break"):
                    brk = entry["break"]
                    context += f"### Break - {brk.get('name', 'Break')}\n"
                    context += f"- Dates: {brk.get('dates', 'TBA')}\n"
                    context += f"- Notes: {brk.get('notes', '')}\n\n"
                elif entry.get("is_break"):
                    context += f"### Week {entry.get('weeks', entry.get('week', '?'))} - {entry.get('break_name', 'Break')}\n"
                    context += f"- Dates: {entry.get('dates', 'TBA')}\n"
                    context += f"- Notes: {entry.get('notes', '')}\n\n"
                elif entry.get("exam"):
                    exam = entry["exam"]
                    context += f"### {exam.get('name', 'Exam')}\n"
                    context += f"- Date: {exam.get('date', 'TBA')}\n"
                    context += f"- Time: {exam.get('time', exam.get('start_time', 'TBA'))}\n"
                    context += f"- Format: {exam.get('format', 'TBA')}\n\n"
                else:
                    week_num = entry.get('week', entry.get('weeks', '?'))
                    context += f"### Week {week_num} ({entry.get('dates', '')})\n"
                    topics = entry.get("topics", [])
                    if topics:
                        if isinstance(topics, list):
                            context += f"- **Topics**: {', '.join(topics)}\n"
                        else:
                            context += f"- **Topics**: {topics}\n"
                    refs = entry.get("text_references", entry.get("text_reference", ""))
                    if refs:
                        if isinstance(refs, list):
                            context += f"- **Text References**: {', '.join(refs)}\n"
                        else:
                            context += f"- **Text References**: {refs}\n"
                    resources_list = entry.get("courselink_resources", [])
                    if resources_list:
                        context += f"- **CourseLink Resources**: {', '.join(resources_list)}\n"
                    context += "\n"
    
    # Land Acknowledgment
    land = data.get("land_acknowledgment")
    if land:
        context += "## Land Acknowledgment\n"
        context += f"{land}\n\n"
    
    # Student Advice (from previous students)
    advice = data.get("student_advice", [])
    if advice:
        context += "## Student Advice (from previous students)\n"
        for tip in advice:
            context += f"- {tip}\n"
        context += "\n"
    
    # Course Expectations
    expectations = data.get("expectations", {})
    if expectations:
        context += "## Course Expectations\n"
        for key, value in expectations.items():
            label = key.replace("_", " ").title()
            if isinstance(value, dict):
                context += f"### {label}\n"
                for k, v in value.items():
                    if isinstance(v, list):
                        context += f"- {k.replace('_', ' ').title()}: {', '.join(v)}\n"
                    elif isinstance(v, str):
                        context += f"- {k.replace('_', ' ').title()}: {v}\n"
            elif isinstance(value, str):
                context += f"- {label}: {value}\n"
        context += "\n"
    
    # Prerequisite Knowledge
    prereq = data.get("prerequisite_knowledge", {})
    if prereq:
        context += "## Prerequisite Knowledge\n"
        if prereq.get("description"):
            context += f"{prereq['description']}\n"
        for topic in prereq.get("topics", []):
            context += f"- {topic}\n"
        context += "\n"
    
    # University Policies
    uni_policies = data.get("university_policies", {})
    if uni_policies:
        context += "## University Policies\n"
        for key, value in uni_policies.items():
            label = key.replace("_", " ").title()
            if isinstance(value, dict):
                context += f"### {label}\n"
                for k, v in value.items():
                    if isinstance(v, list):
                        context += f"- {k.replace('_', ' ').title()}: {', '.join(str(x) for x in v)}\n"
                    elif isinstance(v, dict):
                        for k2, v2 in v.items():
                            context += f"- {k2.replace('_', ' ').title()}: {v2}\n"
                    elif isinstance(v, str):
                        context += f"- {k.replace('_', ' ').title()}: {v}\n"
                context += "\n"
            elif isinstance(value, str):
                context += f"- **{label}**: {value}\n\n"
    
    # Detailed Learning Objectives (compact)
    objectives = data.get("learning_objectives_detailed", {})
    if objectives:
        context += "## Detailed Learning Objectives by Topic\n"
        for topic, info in objectives.items():
            label = topic.replace("_", " ").title()
            if isinstance(info, dict):
                sections = info.get("sections", "")
                context += f"### {label} (Sections: {sections})\n"
                for obj in info.get("objectives", [])[:5]:
                    context += f"- {obj}\n"
                if len(info.get("objectives", [])) > 5:
                    context += f"- ... and {len(info['objectives']) - 5} more objectives\n"
                context += "\n"
    
    # Laboratory Details (important for student questions)
    lab_details = data.get("laboratory_details", {})
    if lab_details:
        context += "## Laboratory Details\n\n"
        
        if lab_details.get("completion_requirement"):
            context += f"**Completion Requirement:** {lab_details.get('completion_requirement')}\n\n"
        if lab_details.get("attendance_rule"):
            context += f"**Attendance Rule:** {lab_details.get('attendance_rule')}\n\n"
        
        # Pre-lab quizzes
        prelab = lab_details.get("pre_lab_quizzes", {})
        if prelab:
            context += "### Pre-Lab Quizzes\n"
            for key, value in prelab.items():
                if isinstance(value, (str, int)):
                    context += f"- {key}: {value}\n"
            context += "\n"
        
        # Data sheet submission
        datasheet = lab_details.get("data_sheet_submission", {})
        if datasheet:
            context += "### Data Sheet Submission\n"
            for key, value in datasheet.items():
                if isinstance(value, (str, int)):
                    context += f"- {key}: {value}\n"
            context += "\n"
        
        # Lab reports
        reports = lab_details.get("lab_reports", {})
        if reports:
            context += "### Lab Reports\n"
            for key, value in reports.items():
                if isinstance(value, (str, int)):
                    context += f"- {key}: {value}\n"
            context += "\n"
        
        # Dry labs
        drylabs = lab_details.get("dry_labs", {})
        if drylabs:
            context += "### Dry Labs\n"
            for key, value in drylabs.items():
                if isinstance(value, (str, int)):
                    context += f"- {key}: {value}\n"
                elif isinstance(value, dict):
                    context += f"- {key}:\n"
                    for k2, v2 in value.items():
                        if isinstance(v2, (str, int)):
                            context += f"  - {k2}: {v2}\n"
            context += "\n"
        
        # Self reflection
        reflection = lab_details.get("self_reflection_activity", {})
        if reflection:
            context += "### Self Reflection Activity\n"
            for key, value in reflection.items():
                if isinstance(value, (str, int)):
                    context += f"- {key}: {value}\n"
            context += "\n"
    
    return context


def get_faq_context(course: str) -> Optional[str]:
    """Get ALL FAQ information as context for LLM."""
    data = load_json(course, "faq")
    if not data:
        return None
    
    faqs = data.get("faqs", [])
    if not faqs:
        return None
    
    context = f"# Frequently Asked Questions for {course}\n\n"
    
    for i, faq in enumerate(faqs, 1):
        context += f"## Q{i}: {faq.get('question', 'N/A')}\n"
        context += f"{faq.get('answer', 'N/A')}\n\n"
    
    return context


def get_purple_page_context() -> Optional[str]:
    """Get Purple Page lab absence policy as context for LLM."""
    filepath = "data/purple_page_lab_absences.json"
    if not os.path.exists(filepath):
        return None
    
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    context = "# Purple Page - Lab Absence Policy (CHEM1040, CHEM1050, CHEM1140)\n\n"
    context += f"**Applies to:** {', '.join(data.get('applies_to', []))}\n\n"
    
    # Key points
    context += "## Key Points\n"
    for point in data.get("key_points", []):
        context += f"- {point}\n"
    context += "\n"
    
    # Detailed sections
    sections = data.get("sections", {})
    
    if "conflicts_between_exams_and_labs" in sections:
        s = sections["conflicts_between_exams_and_labs"]
        context += f"## {s.get('title', 'Conflicts')}\n"
        context += f"{s.get('policy', '')}\n"
        context += f"Reference: {s.get('reference', '')}\n\n"
    
    if "missed_wet_lab" in sections:
        s = sections["missed_wet_lab"]
        context += f"## {s.get('title', 'Missed Wet Lab')}\n"
        context += f"- Policy: {s.get('policy', '')}\n"
        context += f"- Consequence: {s.get('consequence', '')}\n"
        context += f"- Notification: {s.get('notification', '')}\n"
        context += f"- Grading: {s.get('grading', '')}\n"
        context += f"- Warning: {s.get('warning', '')}\n\n"
    
    if "late_submissions" in sections:
        s = sections["late_submissions"]
        context += f"## {s.get('title', 'Late Submissions')}\n"
        context += f"- Policy: {s.get('policy', '')}\n"
        context += f"- Grace Period: {s.get('grace_period', '')}\n"
        context += f"- After Grace Period: {s.get('after_grace_period', '')}\n"
        ext = s.get("extension_requests", {})
        if ext:
            context += f"- Extension Requests: Contact {ext.get('contact', '')}. {ext.get('deadline', '')} {ext.get('requirements', '')}\n\n"
    
    # Full content as backup
    context += "## Full Policy Text\n"
    context += data.get("content", "")[:2000]  # Limit to 2000 chars
    
    return context


def get_all_course_context(course: str) -> str:
    """Get ALL available information for a course as context for LLM."""
    contexts = []
    
    faq = get_faq_context(course)
    if faq:
        contexts.append(faq)
    
    ta = get_ta_context(course)
    if ta:
        contexts.append(ta)
    
    schedule = get_schedule_context(course)
    if schedule:
        contexts.append(schedule)
    
    outline = get_course_outline_context(course)
    if outline:
        contexts.append(outline)
    
    # Add Purple Page (applies to all courses)
    purple_page = get_purple_page_context()
    if purple_page:
        contexts.append(purple_page)
    
    return "\n\n---\n\n".join(contexts) if contexts else ""
