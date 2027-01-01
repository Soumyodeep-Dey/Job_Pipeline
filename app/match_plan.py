"""Local evidence matching and extractive tailoring. Never copy employer prose into a résumé."""
import re

from app.discovery.requirements import SKILLS
from app.discovery.vacancies import unavailable
from app.models import JobEvidence, JobRequirementReview, Resume
from app.phase9 import extract_requirements, source_hash
from app.resumes import master_resume_id, resume_contains, skills_list

VERSION = "focused-12.2"
# These topics can move a project up the page. They never count as a qualification.
TOPICS = {
    "AI": (r"\b(?:ai|ml|machine learning|llms?|rag|nlp|generative|deep learning)\b",
           ("embeddings", "openai", "qdrant", "rag", "large language models", "langchain")),
    "Data": (r"\b(?:data engineer\w*|etl|analytics|pipelines?|data ingestion|data platform|big data)\b",
             ("sql", "postgresql", "ingestion", "normalized", "data research", "database", "excel", "charts", "data pipelines")),
    "Web": (r"\b(?:full[ -]?stack|web|frontend|front.end|ui developer|react)\b",
            ("react", "next.js", "typescript", "browser", "react native", "javascript")),
    "Services": (r"\b(?:back.end|backend|apis?|distributed systems|connectors?|microservices?)\b",
                 ("rest apis", "fastapi", "express.js", "docker", "node.js", "software development", "application workflows", "onboarding features", "test changes")),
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
    # One unresolved statement counts once, even when it lists several alternatives.
    denominator = len(req) + len(issues)
    verified = sum(row["supported"] for row in req)
    coverage_summary = {"supported": verified, "total": denominator,
                        "percent": round(100 * verified / denominator, 1) if denominator and master else None}
    # Hints point to the original line. A mention never resolves the condition.
    hints = []
    for issue in issues:
        keys = [s.casefold() for s in SKILLS if resume_contains(issue, s.casefold())]
        hints.append({"condition": issue, "evidence": [row for row in evidence_for(text, keys)
                                                       if row["supported"] and row["source_quote"]]})
    return {"condition_hints": hints, "evidence_coverage": coverage_summary, "version": VERSION, "master_id": master.id if master else None,
            "reviewed": reviewed, "available": not unavailable(ev),
            "requirements": req, "preferred": pref,
            "required_coverage": coverage(req, bool(master)),
            "preferred_coverage": coverage(pref, bool(master)),
            "alternatives": choices, "unresolved": issues,
            "minimum_years": data.get("minimum_experience_years"),
            "software_role": bool(re.search(r"\b(?:sde|software (?:development )?engineer)\b", job.role, re.I)),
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


# Only these complete sentences can be paraphrased. Unrecognized claims stay verbatim.
REWRITES = {
    "Refine prompts for large language models and check outputs for accuracy and consistency.":
        "Evaluate large language model responses for accuracy and consistency and refine prompts.",
    "Monitor live RTSP video streams and system telemetry to investigate performance issues.":
        "Investigate performance issues using live RTSP video streams and system telemetry.",
    "Test application workflows, report defects and resolve support tickets within service targets.":
        "Test application workflows and report defects. Resolve support tickets within service targets.",
    "Built web and mobile onboarding features in Next.js and React Native.":
        "Developed onboarding features for web and mobile applications using Next.js and React Native.",
    "Reviewed scientific and business reports, summarized findings and created charts and presentations to explain the results.":
        "Analyzed scientific and business reports and presented the findings in charts and presentations.",
    "Turned secondary market research into charts for team decisions and updated web content using basic SEO practices.":
        "Created charts from secondary market research to inform team decisions.",
    "Built a Python and FastAPI service that imports employer records from Excel and collects listings from Greenhouse, Lever and Ashby.":
        "Built a Python service with FastAPI to import employer records from Excel and collect vacancies from Greenhouse, Lever and Ashby.",
    "Split documents into chunks, indexed embeddings in Qdrant and retrieved relevant passages for OpenAI responses.":
        "Indexed document chunks as embeddings in Qdrant and retrieved passages to support OpenAI responses.",
    "Designed REST APIs and role-based access for property listings and maintenance requests.":
        "Designed role-based access and REST APIs for property listings and maintenance requests.",
}
FOCUS = {"AI": "AI applications", "Web": "web development", "Security": "systems monitoring and access control",
         "Services": "backend services", "Data": "data processing"}


def tailor(original, match):
    sections = split_sections(original)
    primary = match["title_topics"] or match["topics"]
    keep = match["required_coverage"]["matched"] + match["preferred_coverage"]["matched"]
    keep += [s for choice in match["alternatives"] for s in choice["supported"]]
    if not sections[0][1] or len(sections) == 1 or not (primary or keep):
        return original, [], ["Kept the original text. Check the layout and evidence manually."]

    output = list(sections[0][1])
    intro = len(output)
    trace, selected, omitted, examples = [], [], [], []
    skill_terms = []
    for heading, lines in sections[1:]:
        name = heading.casefold().rstrip(":")
        if name in ("technical skills", "skills") and lines and all(re.search(r"\s{2,}|:\s", s) for s in lines):
            ranked = sorted(lines, key=lambda s: -rank_block([s], match)[0])
            output.append(heading)
            for index, line in enumerate(ranked):
                if index >= 3 and not any(resume_contains(line, s) for s in keep):
                    continue
                label, values = re.split(r"\s{2,}|:\s", line, maxsplit=1)
                output.append(label + " — " + values)
                skill_terms.extend(t for t in re.split(r",\s*| and ", values)
                                   if any(resume_contains(t, s) for s in keep))
            continue
        if name == "certifications and training":
            courses = [c.strip() for line in lines for c in line.split("•")]
            chosen = [c for c in courses if rank_block([c], match)[0] or
                      ("AI" in primary and re.search(r"\b(?:AI|prompting)\b", c, re.I))]
            if chosen:
                output.extend([heading, " • ".join(chosen)])
            continue
        if name in ("community and leadership", "languages", "certifications and training") and not any(
                resume_contains(" ".join(lines), s) for s in keep):
            continue
        projects = name.endswith("projects")
        if not lines or not (projects or "experience" in name) or not DUTY.match(lines[0]):
            output.extend([heading, *lines])
            continue
        groups = []
        for line in lines:
            if DUTY.match(line):
                groups.append([line])
            else:
                groups[-1].append(line)
        context = match if projects else {**match, "topics": primary}
        # A broad software title should favor building or testing software over incidental tool use.
        if not projects and match.get("software_role") and not match["title_topics"]:
            context = {**match, "topics": ["Services"]}
        ranked = sorted(range(len(groups)), key=lambda i: -rank_block(groups[i], context)[0])
        if projects:
            indices = ranked[:2]
        else:
            indices = sorted([i for i in ranked if rank_block(groups[i], context)[0] or len(groups) == 1][:3])
        omitted.extend(g[0] for i, g in enumerate(groups) if i not in indices)
        if not indices:
            continue
        output.append(heading)
        for i in indices:
            block = groups[i]
            _, reasons = rank_block(block, match)
            if projects:
                selected.append({"title": block[0], "terms": reasons, "source": "\n".join(block)})
            output.append(block[0])
            sentences = [s for para in paragraphs(block[1:]) for s in re.split(r"(?<=[.!?]) +(?=[A-Z])", para)]
            ranked_lines = sorted(sentences, key=lambda s: -rank_block([s], context)[0])
            for n, source in enumerate(ranked_lines[:3 if projects else 2]):
                if n and not projects and not rank_block([source], context)[0]:
                    continue
                claim = REWRITES.get(source, source)
                output.append(claim)
                trace.append({"heading": block[0], "source": source, "claim": claim})
            if projects and reasons and ranked_lines:
                examples.append(block[0].split(" / ")[-1].strip().lower())

    if examples and not any(h.lower().rstrip(":") == "summary" for h, _ in sections):
        summary = "Project work covers " + " as well as ".join(examples) + "."
        if skill_terms:
            skills = list(dict.fromkeys(skill_terms))
            summary += " Skills include " + (", ".join(skills[:-1]) + " and " if len(skills)>1 else "") + skills[-1] + "."
        if primary:
            summary = "Focused on " + " and ".join(FOCUS[t] for t in primary[:2]) + ". " + summary
        output[intro:intro] = ["PROFESSIONAL SUMMARY", summary]
        trace.insert(0, {"heading": "Summary · target focus and master evidence", "claim": summary,
                         "source": "\n".join([p["title"] for p in selected] + skill_terms)})
    content = "\n".join(output)
    if any(not resume_contains(content, s) for s in keep):
        return original, [], ["Kept the master because filtering would remove matched evidence."]
    if any(" ".join(row["source"].split()) not in " ".join(original.split())
           for row in trace if not row["heading"].startswith("Summary ·")):
        return original, [], ["Source verification failed. Kept original wording."]
    match.update(claim_sources=trace, omitted=omitted)
    changes = [f"Selected {len(selected)} projects and omitted {len(omitted)} less relevant entries.",
               f"Reworded {sum(t['source'] != t['claim'] for t in trace if t['heading'] != 'Summary · target focus and master evidence')} supported sentences."]
    return content, selected, changes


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
    if match["evidence_coverage"]["percent"] < 80:
        return ("Verify conditions", 1) if match["unresolved"] and not evidence["missing"] else ("Review skill gaps", 3)
    if not match["reviewed"] or match["unresolved"] or eligibility.get("status") != "eligible":
        return "Verify conditions", 1
    return "Strong skill match", 0
