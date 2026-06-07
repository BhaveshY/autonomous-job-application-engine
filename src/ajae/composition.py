"""Application package composition."""

from __future__ import annotations

from dataclasses import dataclass

from .models import ApplicationPackage, CandidateProfile, Job, MatchResult, Proposal, stable_id


@dataclass
class ApplicationComposer:
    def compose(self, profile: CandidateProfile, job: Job, match: MatchResult) -> Proposal:
        package = ApplicationPackage(
            cover_letter=self._cover_letter(profile, job, match),
            answers=self._answers(profile, job, match),
            resume_summary=self._resume_summary(profile, match),
        )
        return Proposal(
            id=stable_id("proposal", profile.email or profile.name, job.id),
            profile_name=profile.name,
            job=job,
            match=match,
            package=package,
            status="pending",
        )

    def _cover_letter(self, profile: CandidateProfile, job: Job, match: MatchResult) -> str:
        matched = ", ".join(match.matched_skills[:5]) or "the role's requirements"
        summary = profile.summary or "my background and experience"
        return (
            f"Dear {job.company} hiring team,\n\n"
            f"I am interested in the {job.title} role. {summary}\n\n"
            f"My background is especially relevant to {matched}. I would bring a practical, "
            "measured approach to the team and would welcome the chance to discuss how my "
            "experience maps to your needs.\n\n"
            f"Sincerely,\n{profile.name}"
        )

    def _answers(
        self, profile: CandidateProfile, job: Job, match: MatchResult
    ) -> dict[str, str]:
        default_answers = {
            "Why are you interested in this role?": (
                f"The {job.title} role at {job.company} aligns with my experience in "
                f"{', '.join(match.matched_skills[:4]) or 'relevant delivery work'}."
            ),
            "What relevant experience do you bring?": (
                profile.summary
                or "I bring experience that maps to the responsibilities described in the job post."
            ),
        }
        for question in job.questions:
            default_answers.setdefault(
                question,
                self._answer_for_question(question, profile, match),
            )
        return default_answers

    def _answer_for_question(
        self, question: str, profile: CandidateProfile, match: MatchResult
    ) -> str:
        lower = question.lower()
        if "skill" in lower or "technology" in lower:
            return ", ".join(match.matched_skills) or ", ".join(profile.skills[:6])
        if "location" in lower:
            return profile.location or "Available to discuss location and remote expectations."
        return profile.summary or "Available to discuss in more detail."

    def _resume_summary(self, profile: CandidateProfile, match: MatchResult) -> str:
        skills = ", ".join(match.matched_skills[:8]) or ", ".join(profile.skills[:8])
        return f"{profile.name}: {profile.summary} Key relevant skills: {skills}."
