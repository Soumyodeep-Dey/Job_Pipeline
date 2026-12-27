"""Suggest JD facts for review. Never write a requirement review or approval here."""
import re

from app.discovery.location import INDIA_LOCATIONS
from app.discovery.matching import contains
from app.resumes import resume_contains, skills_list

SKILLS = (
    "Python|Java|JavaScript|TypeScript|SQL|PostgreSQL|MongoDB|Docker|Linux|React|Next.js|"
    "Node.js|Express.js|FastAPI|REST APIs|RAG|LangChain|MCP|Kafka|Spark|Airflow|AWS|Azure|GCP|"
    "Snowflake|Databricks|ETL|dbt|Kubernetes|Redis|TensorFlow|PyTorch|LLMs|SIP|Twilio|Amazon Connect|"
    "C++|C#|Golang|Rust|Scala|Bash|BigQuery|Hadoop|Datadog|Splunk|SIEM|SOC|EDR|OWASP|"
    "incident response|network security|machine learning|NLP|OpenAI|Qdrant|Pandas|NumPy|"
    "Terraform|Jenkins|Git|CI/CD|MySQL|SQLite|Power BI|Tableau|Excel|React Native"
).split("|")
REQUIRED = re.compile(r"^(?:(?:required|minimum|basic|mandatory|essential|key|technical) )?"
                      r"(?:qualifications|skills required|requirements|competencies)|"
                      r"^(?:(?:required|mandatory|essential|must.have|key) skills|must.haves?|"
                      r"what (?:you.ll need|you.ll bring(?: to the table)?|you bring(?: to the role)?|we.re looking for)|who you are|you should have|candidate persona|your background|your qualifications)\b", re.I)
PREFERRED = re.compile(r"^(?:preferred|desirable|nice.to.have|good.to.have|bonus|additional qualifications|"
                       r"it.s a plus|extra credit|what makes you stand out)", re.I)
STOP = re.compile(r"^(?:(?:key|your|job|role) )?(?:responsibilities|benefits|perks|compensation|"
                  r"about\b|our (?:team|company|values)|what (?:you.ll do|we offer|you will do)|"
                  r"equal opportunity|why (?:join|work)|how to apply|additional information|salary|"
                  r"the role|job description|privacy|diversity|what you.ll be doing)", re.I)
YEARS = re.compile(r"\b(\d{1,2}(?:\.\d+)?)(?:\s*(?:-|–|—|to)\s*\d+)?\s*\+?\s*(?:years?|yrs?)\b", re.I)
UNCERTAIN = re.compile(r"\b(?:not required|no .{0,30} required|optional|not mandatory|not necessary|"
                       r"not essential|no prior|not a requirement)\b", re.I)
MANDATE = re.compile(r"\b(?:must|mandatory|required|minimum|at least|proficiency in|experience with)\b", re.I)
MODES = {"hybrid": r"\bhybrid\b", "remote": r"\bremote\b", "on_site": r"\bon[ -]?site\b|\bin.office\b"}


# Older imports collapsed headings and bullet separators into one paragraph.
FLAT_HEADING = re.compile(
    r"\b(?:(?:(?:minimum|basic|required|preferred|technical) )?(?:requirements|qualifications)|"
    r"required skills|preferred skills|what you.ll (?:need|bring(?: to the table)?)|"
    r"what we.re looking for|nice to have|responsibilities|benefits|about us|what we offer)\s*:", re.I)


def requirement_lines(description):
    text = (description or "").strip()
    if "\n" in text or not FLAT_HEADING.search(text):
        return text.splitlines()
    # Keep the introduction intact. Only restore sentence boundaries inside labeled sections.
    start = FLAT_HEADING.search(text).start()
    body = FLAT_HEADING.sub(r"\n\g<0>\n", text[start:])
    body = re.sub(r"(?<!\be\.g)(?<!\bi\.e)\.\s+(?:\.\s+)*(?=[A-Z0-9])", ".\n", body)
    return [text[:start], *body.splitlines()]


def suggest(job, description, data):
    evidence = []
    section = None
    location = job.location or ""
    issues = data["unresolved_requirements"]
    if any(contains(location, x) for x in INDIA_LOCATIONS):
        data["india_eligible"] = True
    cities = [x for x in INDIA_LOCATIONS if x != "India" and contains(location, x)]
    if "Navi Mumbai" in cities and "Mumbai" in cities:
        cities.remove("Mumbai")
    if len(cities) == 1:
        data["city"] = cities[0]
    elif cities:
        issues.append("Check which office city applies: " + ", ".join(cities))
    modes = {key for key, pattern in MODES.items() if re.search(pattern, location, re.I)}
    for raw in requirement_lines(description):
        line = raw.strip(" \t-•")
        if not line:
            continue
        if STOP.match(line):
            section = None
            continue
        if PREFERRED.match(line):
            section = "preferred"
        elif REQUIRED.match(line):
            section = "required"
        preferred = section == "preferred" or re.search(r"\b(?:preferred|desirable|a plus|nice.to.have|bonus)\b", line, re.I)
        if UNCERTAIN.search(line):
            issues.append(line[:500])
            continue
        if not preferred:
            if re.search(r"\b(?:work (?:mode|model|arrangement)|location|based in|on.site role|remote role|hybrid role|work from|work on.site|work in a hybrid)\b", line, re.I):
                found_modes = {k for k, pattern in MODES.items() if re.search(pattern, line, re.I)}
                if found_modes:
                    evidence.append({"field": "work_mode", "quote": line[:1000]})
                    modes.update(found_modes)
            if re.search(r"(?:no|without) (?:visa )?sponsorship|cannot (?:provide|offer) sponsorship", line, re.I):
                data["no_sponsorship"] = True
                evidence.append({"field": "no_sponsorship", "quote": line[:1000]})
        years = YEARS.search(line)
        experience = years and re.search(r"experience|\byears?\s+(?:in |working |building |developing )", line, re.I)
        if experience and not section and not MANDATE.search(line) and not re.search(
                r"^(?:you (?:have|bring) )?\d|\byears? (?:of )?(?:relevant |professional |work )?experience\b", line, re.I):
            experience = False
        if not (preferred or section or MANDATE.search(line) or experience):
            continue
        if len(line) > 950:
            issues.append("Review long or unstructured requirement: " + line[:440])
            continue
        if experience and re.search(r"\b(?:up to|maximum|less than|at most)\b", line, re.I):
            issues.append(line[:500])
            continue
        if experience and not preferred and float(years[1]) <= 60:
            data["minimum_experience_years"] = max(data["minimum_experience_years"] or 0, float(years[1]))
            evidence.append({"field": "minimum_experience_years", "quote": line})
        found = [s for s in SKILLS if resume_contains(line, s.casefold())]
        if "React Native" in found and not re.search(r"\breact\b(?! native)", line, re.I):
            found.remove("React")
        # A parenthetical example of an action need not introduce alternative skills.
        alternatives = re.sub(r"\(e\.g\.,?[^()]*\)", "", line, flags=re.I)
        if any(not resume_contains(alternatives, skill.casefold()) for skill in found):
            alternatives = line
        if not preferred and ((found and re.search(r"\b(?:or|one of|such as|either|any of)\b|\be\.g\.", alternatives, re.I))
                              or (len(found) > 1 and re.search(r"\w\s*/\s*\w", line))
                              or re.search(r"degree|bachelor|master.s|certification|clearance|citizenship", line, re.I)):
            issues.append(line[:500])
            continue
        if found:
            key = "preferred_skills" if preferred else "required_skills"
            data[key].extend(found)
            evidence.append({"field": key, "quote": line})
        elif not preferred and not experience and not REQUIRED.fullmatch(line.rstrip(": ")):
            issues.append(line[:500])
    if len(modes) == 1:
        data["work_mode"] = modes.pop()
    elif modes:
        issues.append("Check which of the listed work arrangements applies.")
    for key in ("required_skills", "preferred_skills"):
        data[key] = skills_list(",".join(data[key]))
    data["preferred_skills"] = [s for s in data["preferred_skills"] if s not in data["required_skills"]]
    data["unresolved_requirements"] = list(dict.fromkeys(issues))[:40]
    return {"data": data, "evidence": evidence,
            "note": "Suggestions only. Check the source, including alternatives, education and domain-specific experience."}
