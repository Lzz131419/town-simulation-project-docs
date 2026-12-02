#!/usr/bin/env python3
"""Check course deliverables and evidence integrity, never certify human acceptance."""
from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
errors = []
def check(condition, message):
    if not condition:
        errors.append(message)

def read_json(path):
    try:
        return json.loads((ROOT / path).read_text())
    except (OSError, ValueError) as exc:
        errors.append(f"{path}: {exc}")
        return None

required = [
    "plans/week10-sprint.md", "plans/week11-roles.md", "CLAUDE.md",
    "docs/coursework/README.md", "docs/coursework/requirements-09-11.md",
    "docs/coursework/version-baseline.md", "docs/coursework/sources.json",
    "docs/review/mvp1-demo-script.md", "docs/review/mvp1-acceptance.md",
    "docs/review/spec-badpoints.md", "docs/review/ai-hallucination-log.md",
    "docs/review/mvp1-patch-list.md", "docs/review/pr-index.md",
    "docs/review/test-evidence-2026-12-02.md", "docs/review/ai-use-2026-12-02.md",
    "docs/v3/acceptance-spec.md", "docs/review/v3-acceptance.md",
]
for path in required:
    check((ROOT / path).is_file(), f"missing {path}")
acs = set()
for path in (ROOT / "spec").glob("module-*.md"):
    acs.update(re.findall(r"^### (M\d-AC-\d{2})", path.read_text(), re.M))
rows = read_json("docs/coursework/ac-test-map.json") or []
check(len(rows) == len(acs) == 20, "expected twenty original AC mappings")
check({row["id"] for row in rows} == acs, "AC set mismatch")
for row in rows:
    check(row.get("expected") and row.get("tests"), f"missing expected/tests {row['id']}")
    for path in row.get("tests", []):
        check((ROOT / path).is_file(), f"missing test {path}")
    check((ROOT / f"docs/review/pr-{row['pr']}.md").is_file(), f"missing PR record {row['pr']}")
acceptance = ROOT / "docs/review/mvp1-acceptance.md"
if acceptance.exists():
    body = acceptance.read_text()
    check(re.findall(r"^## ([1-7])\.", body, re.M) == list("1234567"), "acceptance needs seven sections in PDF order")
    for ac in acs:
        check(f"| {ac} |" in body, f"missing acceptance row {ac}")
for pr in range(21, 33):
    path = ROOT / f"docs/review/pr-{pr}.md"
    check(path.is_file(), f"missing review {pr}")
    if path.exists():
        for field in ("记录起草方式", "结论责任人", "人工确认", "整改", "复查", "Spec"):
            check(field in path.read_text(), f"missing {field} in PR {pr}")
v3path = ROOT / "docs/v3/acceptance-spec.md"
if v3path.exists():
    body = v3path.read_text()
    ids = re.findall(r"^### (V3-AC-\d{2})", body, re.M)
    blocks = re.findall(r"```gherkin\n(.*?)```", body, re.S)
    check(len(set(ids)) == len(ids) == len(blocks) == 10, "v3 requires ten unique GWT ACs")
    for block in blocks:
        check(all(re.search(r"^" + word + r"\s+\S", block, re.M) for word in ("Given", "When", "Then")), "incomplete v3 GWT")
    mapping = (ROOT / "docs/review/v3-acceptance.md").read_text()
    for ac in ids:
        check(f"| {ac} |" in mapping, f"missing v3 mapping {ac}")
source = read_json("docs/coursework/sources.json") or {}
check([p.get("physicalPages") for p in source.get("pdfs", [])] == [24, 28, 25], "PDF source page counts mismatch")
check(len(source.get("templates", [])) == 4, "need four local 09.x template references")
for entry in source.get("pdfs", []) + source.get("templates", []):
    check(bool(re.fullmatch(r"[a-f0-9]{64}", entry.get("sha256", ""))), "invalid source digest")
evidence = ROOT / "docs/review/evidence/2026-12-02"
for stage in ("local", "retest"):
    manifest = read_json(str((evidence / stage / "checks.json").relative_to(ROOT))) or {}
    check(bool(manifest.get("checks")), f"empty {stage} evidence")
    for item in manifest.get("checks", []):
        path = evidence / stage / item["log"]
        check(path.is_file(), f"missing log {path.name}")
        if path.is_file():
            check(hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"], f"modified log {stage}/{path.name}")
    hashes = read_json(str((evidence / stage / "source-sha256.json").relative_to(ROOT))) or {}
    check(bool(hashes), f"empty source manifest {stage}")
    for path, digest in hashes.items():
        source_path = ROOT / path
        check(source_path.is_file() and hashlib.sha256(source_path.read_bytes()).hexdigest() == digest, f"evidence needs refresh: {path}")
# These source hashes intentionally pin the audited code. Future code changes need new evidence.
if errors:
    print("\n".join("FAIL: " + error for error in errors))
    sys.exit(1)
print("PASS: course 09-11 required deliverables; seven-section acceptance; 20 original + 10 v3 AC mappings; 12 PR records")
print("PASS: source references, raw log digests and audited business source hashes match")
print("LIMIT: no verification of human decisions, signatures, classroom execution or current GitHub board state")
