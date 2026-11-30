"""The README agrees with the repository: case-study table, counts, links and dashes.

A case study missing from the table, a stale "<n> case studies" claim, a broken relative
link or an em/en dash in tracked text fails the build.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
         "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
         "eighteen", "nineteen", "twenty"]
NUMBER = r"(\d+|" + "|".join(WORDS) + r")"
BINARY = {".png", ".jpg", ".gif", ".ico", ".parquet", ".csv"}


def tracked(*suffixes: str) -> list[Path]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout.splitlines()
    files = [ROOT / f for f in out if (ROOT / f).is_file()]
    return [f for f in files if f.suffix in suffixes] if suffixes else files


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def count_claims(text: str, noun: str) -> list[tuple[str, int]]:
    """Every '<number> [up to two words] <noun>' phrase, with its number."""
    pattern = rf"\b{NUMBER}\s+(?:[\w-]+\s+){{0,2}}?{noun}\b"
    return [(m[0], int(m[1]) if m[1].isdigit() else WORDS.index(m[1].lower()))
            for m in re.finditer(pattern, text, re.IGNORECASE)]


CASE_DIR = ROOT / "case-studies"
CASES = sorted({f.relative_to(CASE_DIR).parts[0] for f in tracked()
                if f.is_relative_to(CASE_DIR)})


def test_readme_table_lists_every_case_study() -> None:
    rows = re.findall(r"^\| (\d\d) \| \[[^\]]+\]\(case-studies/([\w-]+)/\)",
                      read(ROOT / "README.md"), re.MULTILINE)
    assert [name for _, name in rows] == CASES, "README case table differs from case-studies/"
    assert all(name.startswith(num + "-") for num, name in rows), "row number != folder number"


def test_every_case_study_has_a_readme() -> None:
    assert [c for c in CASES if not (CASE_DIR / c / "README.md").is_file()] == []


def test_case_study_count_claims() -> None:
    for path in tracked(".md"):
        where = path.relative_to(ROOT)
        for phrase, n in count_claims(read(path), r"case[- ]stud(?:y|ies)"):
            assert n == len(CASES), f'{where}: "{phrase}", but there are {len(CASES)}'


def test_no_em_or_en_dashes() -> None:
    hits = [f"{p.relative_to(ROOT)}:{i}" for p in tracked() if p.suffix not in BINARY
            for i, line in enumerate(read(p).splitlines(), 1) if re.search("[\u2013\u2014]", line)]
    assert not hits, f"em/en dashes at {hits}"


def test_relative_links_resolve() -> None:
    broken = []
    for path in tracked(".md"):
        for target in re.findall(r"\]\(([^)\s]+)\)", read(path)):
            target = target.split("#")[0]
            if target and not re.match(r"[a-z]+:", target) and not (path.parent / target).exists():
                broken.append(f"{path.relative_to(ROOT)}: {target}")
    assert not broken, f"broken relative links: {broken}"
