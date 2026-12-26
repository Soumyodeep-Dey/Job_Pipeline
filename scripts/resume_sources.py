"""Index local source material without changing the active résumé or sending data."""
from collections import defaultdict
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from zipfile import ZipFile
import json
import re
import subprocess
import shutil
import argparse
import time
import unicodedata

from docx import Document
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1] / "resume"
MASTER = ROOT / "master"


class WordHtml(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "head"):
            self.skip = True
        if tag in ("div", "li", "p", "br", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head"):
            self.skip = False

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def extract(path):
    if path.stat().st_size > 10485760:
        raise ValueError("Over 10 MB")
    if path.suffix.lower() == ".pdf":
        doc = PdfReader(path)
        if doc.is_encrypted or len(doc.pages) > 30:
            raise ValueError("Encrypted or over 30 pages")
        return "\n".join(page.extract_text() or "" for page in doc.pages)
    if path.suffix.lower() == ".docx":
        with ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > 33554432:
                raise ValueError("Expanded document over 32 MB")
        doc = Document(path)
        paragraphs = list(doc.paragraphs)
        for table in doc.tables:
            paragraphs.extend(p for row in table.rows for cell in row.cells for p in cell.paragraphs)
        for section in doc.sections:
            paragraphs.extend(section.header.paragraphs)
            paragraphs.extend(section.footer.paragraphs)
        return "\n".join(p.text for p in paragraphs)
    data = path.read_bytes()
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        command = shutil.which("antiword") or r"C:\Program Files\Git\ucrt64\bin\antiword.exe"
        result = subprocess.run([command, "-m", "UTF-8.txt", "-w", "0", str(path)],
                                capture_output=True, check=True, timeout=15)
        return result.stdout.decode("utf-8", "replace")
    html = data.decode("utf-8-sig")
    if "<html" not in html.lower():
        raise ValueError("Unsupported .doc format")
    parser = WordHtml()
    parser.feed(html)
    return "".join(parser.parts)


def clean(value):
    return " ".join(unicodedata.normalize("NFKC", value).split()).strip("• \t")


def key(line):
    return re.sub(r"\s+", " ", line.casefold().replace("–", "-").replace("—", "-")).strip()


def inventory():
    paths = list(ROOT.glob("*")) + list((ROOT / "originals").rglob("*"))
    return {path: (path.stat().st_size, path.stat().st_mtime_ns)
            for path in paths if not path.is_symlink() and path.is_file()
            and not path.name.startswith("~$") and path.suffix.lower() in {".doc", ".pdf", ".docx"}
            and path.resolve().is_relative_to(ROOT.resolve())}


def scan():
    MASTER.mkdir(exist_ok=True)
    target = MASTER / "evidence.json"
    previous = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    files = {}
    evidence = {}
    groups = defaultdict(list)
    for path in sorted(inventory(), key=lambda x: str(x).casefold()):
        name = path.relative_to(ROOT).as_posix()
        try:
            content = extract(path)
            lines = [clean(line) for line in content.splitlines() if clean(line)]
            if len(" ".join(lines)) < 100:
                raise ValueError("Too little readable text")
            fingerprint = sha256(key(" ".join(lines)).encode()).hexdigest()
            groups[fingerprint].append(name)
            files[name] = {"hash": sha256(path.read_bytes()).hexdigest(), "lines": len(lines)}
            for number, line in enumerate(lines, 1):
                item = evidence.setdefault(key(line), {"text": line, "sources": {}})
                item["sources"].setdefault(name, number)
        except Exception as exc:
            files[name] = {"error": str(exc)[:160] if isinstance(exc, ValueError) else type(exc).__name__}
    old = previous.get("files", {})
    delta = {"added": sorted(files.keys() - old.keys()), "removed": sorted(old.keys() - files.keys()),
             "changed": sorted(k for k in files.keys() & old.keys() if files[k] != old[k])}
    fresh = set(delta["added"] + delta["changed"])
    for claim in evidence.values():
        claim["new"] = bool(old and set(claim["sources"]) <= fresh)
    data = {"files": files, "unique_documents": len(groups), "changes": delta,
            "duplicates": [g for g in groups.values() if len(g) > 1], "evidence": list(evidence.values())}
    if old == files and previous.get("evidence"):
        print("Source inventory unchanged. Previous comparison retained.")
        return
    if not evidence:
        raise SystemExit("No readable documents. Existing evidence retained.")
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(target)
    print(len(files), "files,", len(groups), "distinct texts,", len(evidence), "distinct lines")
    for name, entry in files.items():
        if "error" in entry:
            print(name, entry["error"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Rescan when a source changes. Stop with Ctrl+C.")
    options = parser.parse_args()
    baseline = inventory()
    scan()
    if options.watch:
        print("Watching local sources. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(10)
                try:
                    current = inventory()
                    if current != baseline:
                        time.sleep(2)
                        if current == inventory():
                            scan()
                            baseline = current
                except OSError:
                    print("Source folder busy. Will retry.")
        except KeyboardInterrupt:
            pass
