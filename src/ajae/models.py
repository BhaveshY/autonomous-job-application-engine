"""Core data models and JSON helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from hashlib import sha1
from typing import Any


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def stable_id(prefix: str, *parts: object, length: int = 12) -> str:
    digest = sha1("|".join(str(part) for part in parts).encode("utf-8")).hexdigest()
    return f"{prefix}_{digest[:length]}"


@dataclass(frozen=True)
class CandidateProfile:
    name: str
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    summary: str = ""
    skills: list[str] = field(default_factory=list)
    experience: list[str] = field(default_factory=list)
    source_path: str | None = None
    raw_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CandidateProfile:
        return cls(
            name=str(data.get("name") or "Unknown Candidate"),
            email=data.get("email"),
            phone=data.get("phone"),
            location=data.get("location"),
            summary=str(data.get("summary") or ""),
            skills=[str(item) for item in data.get("skills", [])],
            experience=[str(item) for item in data.get("experience", [])],
            source_path=data.get("source_path"),
            raw_text=str(data.get("raw_text") or ""),
        )


@dataclass(frozen=True)
class Job:
    id: str
    title: str
    company: str
    description: str
    location: str | None = None
    url: str | None = None
    source: str = "unknown"
    required_skills: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def search_text(self) -> str:
        return " ".join(
            part
            for part in [
                self.title,
                self.company,
                self.description,
                self.location or "",
                " ".join(self.required_skills),
            ]
            if part
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, source: str = "unknown") -> Job:
        title = str(data.get("title") or data.get("role") or "Untitled Role").strip()
        company = str(data.get("company") or data.get("employer") or "Unknown Company").strip()
        description = str(data.get("description") or data.get("summary") or "").strip()
        url = data.get("url")
        job_id = str(data.get("id") or stable_id("job", title, company, url or description))
        known = {
            "id",
            "title",
            "role",
            "company",
            "employer",
            "description",
            "summary",
            "location",
            "url",
            "source",
            "required_skills",
            "skills",
            "questions",
            "metadata",
        }
        metadata = dict(data.get("metadata") or {})
        metadata.update({key: value for key, value in data.items() if key not in known})
        return cls(
            id=job_id,
            title=title,
            company=company,
            description=description,
            location=data.get("location"),
            url=url,
            source=str(data.get("source") or source),
            required_skills=[
                str(skill) for skill in data.get("required_skills", data.get("skills", []))
            ],
            questions=[str(question) for question in data.get("questions", [])],
            metadata=metadata,
        )


@dataclass(frozen=True)
class MatchResult:
    job_id: str
    score: float
    matched_skills: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    llm_note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MatchResult:
        return cls(
            job_id=str(data["job_id"]),
            score=float(data["score"]),
            matched_skills=[str(item) for item in data.get("matched_skills", [])],
            reasons=[str(item) for item in data.get("reasons", [])],
            llm_note=data.get("llm_note"),
        )


@dataclass(frozen=True)
class ApplicationPackage:
    cover_letter: str
    answers: dict[str, str] = field(default_factory=dict)
    resume_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ApplicationPackage:
        return cls(
            cover_letter=str(data.get("cover_letter") or ""),
            answers={str(key): str(value) for key, value in data.get("answers", {}).items()},
            resume_summary=str(data.get("resume_summary") or ""),
        )


@dataclass(frozen=True)
class Proposal:
    id: str
    profile_name: str
    job: Job
    match: MatchResult
    package: ApplicationPackage
    status: str = "pending"
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Proposal:
        return cls(
            id=str(data["id"]),
            profile_name=str(data.get("profile_name") or "Unknown Candidate"),
            job=Job.from_dict(data["job"]),
            match=MatchResult.from_dict(data["match"]),
            package=ApplicationPackage.from_dict(data["package"]),
            status=str(data.get("status") or "pending"),
            created_at=str(data.get("created_at") or utc_now()),
            updated_at=str(data.get("updated_at") or utc_now()),
        )


@dataclass(frozen=True)
class SubmissionRecord:
    id: str
    proposal_id: str
    adapter: str
    status: str
    destination: str
    submitted_at: str = field(default_factory=utc_now)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SubmissionRecord:
        return cls(
            id=str(data["id"]),
            proposal_id=str(data["proposal_id"]),
            adapter=str(data["adapter"]),
            status=str(data["status"]),
            destination=str(data["destination"]),
            submitted_at=str(data.get("submitted_at") or utc_now()),
            metadata=dict(data.get("metadata") or {}),
        )
