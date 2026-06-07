"""Deterministic job matching with optional LLM notes."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .llm import LLMProvider, OfflineLLMProvider
from .models import CandidateProfile, Job, MatchResult

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#.-]*")
STOPWORDS = {
    "and",
    "or",
    "the",
    "a",
    "an",
    "to",
    "of",
    "in",
    "for",
    "with",
    "on",
    "at",
    "by",
    "from",
    "is",
    "are",
    "as",
    "you",
    "we",
    "our",
    "your",
    "will",
    "be",
    "role",
    "job",
}


@dataclass
class MatchingAgent:
    llm_provider: LLMProvider | None = None

    def rank(self, profile: CandidateProfile, jobs: list[Job]) -> list[MatchResult]:
        results = [self.score(profile, job) for job in jobs]
        return sorted(results, key=lambda result: (-result.score, result.job_id))

    def score(self, profile: CandidateProfile, job: Job) -> MatchResult:
        profile_text = " ".join(
            [profile.summary, " ".join(profile.skills), " ".join(profile.experience)]
        )
        profile_tokens = _tokens(profile_text)
        job_tokens = _tokens(job.search_text())
        job_text_lower = job.search_text().lower()

        matched_skills = [
            skill
            for skill in profile.skills
            if _skill_matches(skill, job_text_lower, job_tokens)
            or _skill_matches(skill, " ".join(job.required_skills).lower(), job_tokens)
        ]
        skill_score = 0.0
        if profile.skills:
            skill_score = min(60.0, 60.0 * len(matched_skills) / len(profile.skills))

        keyword_overlap = sorted((profile_tokens & job_tokens) - STOPWORDS)
        keyword_score = min(25.0, len(keyword_overlap) * 2.5)

        title_tokens = _tokens(job.title) - STOPWORDS
        title_score = 10.0 if title_tokens & profile_tokens else 0.0

        location_score = 0.0
        if profile.location and job.location:
            if profile.location.lower() in job.location.lower() or "remote" in job.location.lower():
                location_score = 5.0
        elif job.location and "remote" in job.location.lower():
            location_score = 3.0

        score = round(min(100.0, skill_score + keyword_score + title_score + location_score), 2)
        reasons = _reasons(
            matched_skills=matched_skills,
            keyword_overlap=keyword_overlap,
            title_score=title_score,
            location_score=location_score,
        )
        llm_note = self._llm_note(profile, job, score)
        return MatchResult(
            job_id=job.id,
            score=score,
            matched_skills=matched_skills,
            reasons=reasons,
            llm_note=llm_note,
        )

    def _llm_note(self, profile: CandidateProfile, job: Job, score: float) -> str | None:
        provider = self.llm_provider
        if provider is None or isinstance(provider, OfflineLLMProvider):
            return None
        prompt = (
            "Summarize the fit in one sentence. "
            f"Candidate: {profile.name}. Job: {job.title} at {job.company}. "
            f"Deterministic match score: {score}."
        )
        note = provider.complete(prompt, system="You evaluate job fit concisely.")
        return note.strip() or None


def _tokens(text: str) -> set[str]:
    return {token for token in TOKEN_RE.findall(text.lower()) if len(token) > 1}


def _skill_matches(skill: str, job_text_lower: str, job_tokens: set[str]) -> bool:
    skill_lower = skill.lower().strip()
    if not skill_lower:
        return False
    if skill_lower in job_text_lower:
        return True
    skill_tokens = _tokens(skill_lower)
    return bool(skill_tokens) and skill_tokens <= job_tokens


def _reasons(
    *,
    matched_skills: list[str],
    keyword_overlap: list[str],
    title_score: float,
    location_score: float,
) -> list[str]:
    reasons: list[str] = []
    if matched_skills:
        reasons.append("Matched skills: " + ", ".join(matched_skills[:8]))
    if keyword_overlap:
        reasons.append("Shared keywords: " + ", ".join(keyword_overlap[:8]))
    if title_score:
        reasons.append("Role title aligns with the candidate profile")
    if location_score:
        reasons.append("Location preference is compatible")
    if not reasons:
        reasons.append("Limited explicit overlap found")
    return reasons
