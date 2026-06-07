"""CV parsing and profile extraction."""

from __future__ import annotations

import re
from pathlib import Path

from .models import CandidateProfile

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$")
INLINE_SECTION_RE = re.compile(r"^\s*([A-Za-z][A-Za-z /&+-]{1,40}):\s*(.*?)\s*$")


def parse_cv(path: str | Path) -> CandidateProfile:
    cv_path = Path(path)
    text = cv_path.read_text(encoding="utf-8")
    return parse_cv_text(text, source_path=str(cv_path))


def parse_cv_text(text: str, *, source_path: str | None = None) -> CandidateProfile:
    lines = [line.rstrip() for line in text.splitlines()]
    non_empty = [line.strip() for line in lines if line.strip()]
    name = _extract_name(non_empty)
    email = _first_match(EMAIL_RE, text)
    phone = _first_match(PHONE_RE, text)
    sections = _collect_sections(lines)
    skills = _extract_skills(sections)
    summary = _extract_summary(sections, non_empty)
    experience = _extract_experience(sections)
    location = _extract_location(lines)
    return CandidateProfile(
        name=name,
        email=email,
        phone=phone,
        location=location,
        summary=summary,
        skills=skills,
        experience=experience,
        source_path=source_path,
        raw_text=text,
    )


def _extract_name(non_empty: list[str]) -> str:
    if not non_empty:
        return "Unknown Candidate"
    first = non_empty[0]
    if first.startswith("#"):
        return first.lstrip("#").strip() or "Unknown Candidate"
    if len(first.split()) <= 6 and "@" not in first:
        return first
    return "Unknown Candidate"


def _first_match(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(0).strip() if match else None


def _collect_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"top": []}
    current = "top"
    for line in lines:
        heading = HEADING_RE.match(line)
        inline = INLINE_SECTION_RE.match(line)
        if heading:
            current = _normalize_section(heading.group(1))
            sections.setdefault(current, [])
            continue
        if inline and inline.group(1).lower() in {
            "skills",
            "technical skills",
            "location",
            "summary",
        }:
            current = _normalize_section(inline.group(1))
            sections.setdefault(current, [])
            if inline.group(2):
                sections[current].append(inline.group(2))
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _normalize_section(name: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    aliases = {
        "professional summary": "summary",
        "profile": "summary",
        "about": "summary",
        "technical skills": "skills",
        "core skills": "skills",
        "work experience": "experience",
        "professional experience": "experience",
        "employment": "experience",
    }
    return aliases.get(normalized, normalized)


def _extract_skills(sections: dict[str, list[str]]) -> list[str]:
    raw_lines: list[str] = []
    for key, values in sections.items():
        if "skill" in key:
            raw_lines.extend(values)
    if not raw_lines:
        for line in sections.get("top", []):
            inline = INLINE_SECTION_RE.match(line)
            if inline and "skill" in inline.group(1).lower():
                raw_lines.append(inline.group(2))
    candidates: list[str] = []
    for line in raw_lines:
        cleaned = line.strip().lstrip("-*").strip()
        if not cleaned:
            continue
        pieces = re.split(r"[,;|]|\s+-\s+|\n", cleaned)
        candidates.extend(piece.strip() for piece in pieces if piece.strip())
    return _dedupe(candidates)


def _extract_summary(sections: dict[str, list[str]], non_empty: list[str]) -> str:
    summary_lines = [line.strip().lstrip("-*").strip() for line in sections.get("summary", [])]
    summary = " ".join(line for line in summary_lines if line)
    if summary:
        return summary
    top_lines = [
        line
        for line in non_empty[1:5]
        if "@" not in line and not PHONE_RE.search(line) and not line.lower().startswith("skills:")
    ]
    return " ".join(top_lines[:2])


def _extract_experience(sections: dict[str, list[str]]) -> list[str]:
    raw: list[str] = []
    for key, values in sections.items():
        if key in {"experience", "projects", "work"} or "experience" in key:
            raw.extend(values)
    cleaned = [line.strip().lstrip("-*").strip() for line in raw if line.strip()]
    return cleaned[:20]


def _extract_location(lines: list[str]) -> str | None:
    for line in lines:
        inline = INLINE_SECTION_RE.match(line)
        if inline and inline.group(1).lower() == "location":
            return inline.group(2).strip() or None
    for line in lines[:8]:
        lower = line.lower()
        if "remote" in lower:
            return "Remote"
    return None


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        normalized = re.sub(r"\s+", " ", item).strip()
        key = normalized.lower()
        if normalized and key not in seen:
            seen.add(key)
            unique.append(normalized)
    return unique
