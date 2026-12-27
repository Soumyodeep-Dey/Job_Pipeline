"""Local evidence matching and extractive tailoring. Never copy employer prose into a résumé."""
import re

from app.discovery.requirements import SKILLS
from app.discovery.vacancies import unavailable
from app.models import JobEvidence, JobRequirementReview, Resume
from app.phase9 import extract_requirements, source_hash
from app.resumes import master_resume_id, resume_contains, skills_list

VERSION = "extractive-v1"
# These topics can move a project up the page. They never count as a qualification.
TOPICS = {
    "AI": (r"\b(?:ai|ml|machine learning|llms?|rag|nlp|generative|deep learning)\b",
           ("embeddings", "openai", "qdrant", "rag", "large language models", "langchain")),
    "Data": (r"\b(?:data engineer\w*|etl|analytics|pipelines?|data ingestion|data platform|big data)\b",
             ("sql", "postgresql", "ingestion", "normalized", "data research", "database")),
    "Web": (r"\b(?:full[ -]?stack|web|frontend|front.end|ui developer|react)\b",
            ("react", "next.js", "typescript", "browser", "web", "javascript")),
    "Services": (r"\b(?:back.end|backend|apis?|distributed systems|connectors?|microservices?)\b",
                 ("rest apis", "fastapi", "express.js", "docker", "node.js")),
    "Security": (r"\b(?:security|cybersecurity|soc|siem|monitoring|incident response)\b",
                 ("network security", "role-based access", "telemetry", "monitor", "linux")),
}
SECTION = re.compile(r"^(?:technical skills|skills|(?:engineering |selected |personal |technical )?projects|"
                     r"internships and practical experience|(?:work |professional )?experience|education|"
                     r"community and leadership|certifications(?: and training)?|languages|awards|summary)$", re.I)
DUTY = re.compile(r"^.{1,60}\s+/\s+.{2,90}$")
ALTERNATIVE = re.compile(r"\b(?:or|either|one of|any of)\b|\w\s*/\s*\w", re.I)


def terms(values):
    return skills_list(",".join(values or []))


def evidence_for(text, keys):
    """Keep the matching lines for the reviewer. Preserve exact spellings in the draft."""
    lines = text.splitlines()
    rows = []
    for k in keys:
        quote = next((s.strip() for s in lines if resume_contains(s, k)), "")
        supported = resume_contains(text, k)
        if supported and not quote:
            quote = next((a + "\n" + b for a, b in zip(lines, lines[1:])
                          if resume_contains(a + "\n" + b, k)), "")
        rows.append({"requirement": k, "supported": supported, "source_quote": quote})
    return rows


def coverage(rows, has_master):
    hits = [r["requirement"] for r in rows if r["supported"]]
    return {"matched": hits, "missing": [r["requirement"] for r in rows if not r["supported"]],
            "percent": round(100 * len(hits) / len(rows), 1) if rows and has_master else None}


def plan(db, job, master=None, ev=None):
    ev = ev or db.get(JobEvidence, job.job_id)
    if master is None:
        identifier = master_resume_id(db)
        master = db.get(Resume, identifier) if identifier else None
    text = master.text if master else ""
    review = db.get(JobRequirementReview, job.job_id)
    reviewed = bool(review and review.source_hash == source_hash(db, job))
    description = (ev.explanation.get("requirements_text") or ev.description) if ev else ""
    data = review.data if reviewed else extract_requirements(
        job, description, posting_only=bool(review and description))["data"]
    required = terms(data.get("required_skills"))
    preferred = [k for k in terms(data.get("preferred_skills")) if k not in required]
    issues = data.get("unresolved_requirements", [])
    choices = []
    for line in issues:
        if ALTERNATIVE.search(line):
            options = terms([s for s in SKILLS if resume_contains(line, s.casefold())])
            if len(options) >= 2:
                choices.append({"quote": line, "options": options,
                                "supported": [s for s in options if resume_contains(text, s)]})
    req = evidence_for(text, required)
    pref = evidence_for(text, preferred)
    return {"version": VERSION, "master_id": master.id if master else None,
            "reviewed": reviewed, "available": not unavailable(ev),
            "requirements": req, "preferred": pref,
            "required_coverage": coverage(req, bool(master)),
            "preferred_coverage": coverage(pref, bool(master)),
            "alternatives": choices, "unresolved": issues,
            "minimum_years": data.get("minimum_experience_years"),
            "title_topics": [name for name, (pattern, _) in TOPICS.items()
                             if re.search(pattern, job.role, re.I)],
            "topics": [name for name, (pattern, _) in TOPICS.items()
                       if re.search(pattern, job.role + " " + description, re.I)]}


def split_sections(original):
    sections = [("", [])]
    for raw in original.splitlines():
        line = raw.strip()
        if not line:
            continue
        if SECTION.fullmatch(line.rstrip(":")):
            sections.append((line, []))
        elif len(sections) > 1 and sections[0][1] and line == sections[0][1][0]:
            continue  # repeated page heading
        else:
            sections[-1][1].append(line)
    return sections


def rank_block(lines, match):
    text = " ".join(lines)
    score = 0
    reasons = []
    for key, weight in (("required_coverage", 10), ("preferred_coverage", 4)):
        for skill in match[key]["matched"]:
            if resume_contains(text, skill):
                reasons.append(skill)
                score += weight
    for group in match["alternatives"]:
        for skill in group["supported"]:
            if resume_contains(text, skill):
                reasons.append(skill)
                score += 3
    for topic in match["topics"]:
        related = [t for t in TOPICS[topic][1] if resume_contains(text, t)]
        if related:
            score += min(3, len(related)) * (2 if topic in match["title_topics"] else 1)
            reasons.extend(related)
    return score, list(dict.fromkeys(reasons))


def paragraphs(lines):
    """Join line wraps within one block, never across project or employer boundaries."""
    result = []
    for line in lines:
        if result and not result[-1].endswith((".", "!", "?", ":")) and not line.startswith(("•", "- ")):
            result[-1] += " " + line
        else:
            result.append(line)
    return result


def tailor(original, match):
    """Rank intact skills and projects. Leave unrecognized layouts intact."""
    sections = split_sections(original)
    changes = []
    selected = []
    if not match["topics"] and not any((match["required_coverage"]["matched"],
                                        match["preferred_coverage"]["matched"], match["alternatives"])):
        return original, [], ["No specific evidence to prioritize. Kept the original wording."]
    if not sections[0][1] or len(sections) == 1:
        return original, [], ["Unrecognized layout. Kept the master wording and order for review."]

    output = list(sections[0][1])
    keep = match["required_coverage"]["matched"] + match["preferred_coverage"]["matched"]
    keep += [s for choice in match["alternatives"] for s in choice["supported"]]
    for heading, lines in sections[1:]:
        output.append(heading)
        name = heading.casefold().rstrip(":")
        if name in ("technical skills", "skills") and all(
                re.search(r"\s{2,}|:\s", s) for s in lines):
            ordered = sorted(lines, key=lambda s: -rank_block([s], match)[0])
            if ordered != lines:
                changes.append("Moved the most relevant skill groups to the top.")
            output.extend(ordered)
        elif lines and (name.endswith("projects") or "experience" in name) and DUTY.match(lines[0]):
            groups = []
            for line in lines:
                if DUTY.match(line):
                    groups.append([line])
                else:
                    groups[-1].append(line)
            if name.endswith("projects"):
                ranked = [(block, *rank_block(block, match)) for block in groups]
                ranked.sort(key=lambda row: -row[1])
                if ranked[0][1]:
                    # Prefer two strong examples, retaining any other unique evidence.
                    groups = []
                    for block, score, why in ranked:
                        if len(groups) < 2 or any(resume_contains(" ".join(block), s) for s in keep):
                            groups.append(block)
                            selected.append({"title": block[0], "terms": why, "source": "\n".join(block)})
                    changes.append("Prioritized " + groups[0][0].split("/")[0].strip() +
                                   " using the posting and supported skills.")
                    if len(groups) < len(ranked):
                        changes.append("Omitted lower-priority projects from this draft only.")
            for block in groups:
                output.append(block[0])
                output.extend(paragraphs(block[1:]))
        else:
            output.extend(lines)
    content = "\n".join(output)
    if any(not resume_contains(content, s) for s in keep):
        return original, [], ["Kept the master because restructuring would remove skill evidence."]
    return content, selected, changes or ["Kept the existing order and joined wrapped lines."]


def priority(match, eligibility):
    """Order review work without granting any approvals or mixing job and skill scores."""
    actual = eligibility.get("experience_years")
    minimum = match["minimum_years"]
    gap = minimum is not None and actual is not None and minimum > actual
    evidence = match["required_coverage"]
    if not match["available"]:
        return "Unavailable", 5
    if gap or eligibility.get("status") == "not_eligible":
        return ("Experience gap" if gap else "Eligibility gap"), 4
    if evidence["percent"] is None:
        return "Verify requirements", 2
    if evidence["percent"] < 80:
        return "Review skill gaps", 3
    if not match["reviewed"] or match["unresolved"] or eligibility.get("status") != "eligible":
        return "Verify conditions", 1
    return "Strong skill match", 0
