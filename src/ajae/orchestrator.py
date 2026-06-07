"""Pipeline orchestration for discovery, ranking, proposal, and submission."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .approval import ApprovalGate, ProposalStore
from .audit import AuditLogger
from .composition import ApplicationComposer
from .cv import parse_cv
from .llm import LLMProvider
from .matching import MatchingAgent
from .models import CandidateProfile, Job, MatchResult, Proposal
from .sources import HTTPJobSource, LocalJSONJobSource, RobotsPolicy
from .submission import DryRunFileSubmitter, SubmissionLedger, SubmissionService


@dataclass
class PipelinePaths:
    state_dir: Path

    @property
    def audit(self) -> Path:
        return self.state_dir / "audit.ndjson"

    @property
    def proposals(self) -> Path:
        return self.state_dir / "proposals.json"

    @property
    def jobs(self) -> Path:
        return self.state_dir / "jobs.json"

    @property
    def rankings(self) -> Path:
        return self.state_dir / "rankings.json"

    @property
    def submissions(self) -> Path:
        return self.state_dir / "submissions.json"

    @property
    def dry_run_dir(self) -> Path:
        return self.state_dir / "dry-run-submissions"


@dataclass
class ApplicationPipeline:
    state_dir: Path
    llm_provider: LLMProvider | None = None

    def __post_init__(self) -> None:
        self.paths = PipelinePaths(self.state_dir)
        self.audit = AuditLogger(self.paths.audit)
        self.store = ProposalStore(self.paths.proposals)

    def init_state(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.store.save_all(self.store.list())
        _write_json(self.paths.jobs, [])
        _write_json(self.paths.rankings, [])
        SubmissionLedger(self.paths.submissions).save([])
        self.audit.record("state_initialized", {"state_dir": str(self.state_dir)})

    def discover_and_rank(
        self,
        *,
        cv_path: Path,
        jobs_path: Path | None = None,
        web_urls: list[str] | None = None,
        limit: int | None = None,
    ) -> tuple[CandidateProfile, list[Job], list[MatchResult]]:
        profile = parse_cv(cv_path)
        jobs: list[Job] = []
        if jobs_path:
            local_jobs = LocalJSONJobSource(jobs_path).discover()
            jobs.extend(local_jobs)
            self.audit.record(
                "discovery_loaded",
                {"source": "local-json", "path": str(jobs_path), "jobs": len(local_jobs)},
            )
        if web_urls:
            http_jobs = HTTPJobSource(
                web_urls,
                robots_policy=RobotsPolicy(),
                audit=self.audit,
            ).discover()
            jobs.extend(http_jobs)
        rankings = MatchingAgent(self.llm_provider).rank(profile, jobs)
        if limit is not None:
            rankings = rankings[:limit]
            keep_ids = {result.job_id for result in rankings}
            jobs = [job for job in jobs if job.id in keep_ids]
        _write_json(self.paths.jobs, [job.to_dict() for job in jobs])
        _write_json(self.paths.rankings, [result.to_dict() for result in rankings])
        for result in rankings:
            self.audit.record(
                "ranking_recorded",
                {"job_id": result.job_id, "score": result.score, "reasons": result.reasons},
            )
        return profile, jobs, rankings

    def propose(
        self,
        *,
        cv_path: Path,
        jobs_path: Path | None = None,
        web_urls: list[str] | None = None,
        limit: int | None = None,
    ) -> list[Proposal]:
        if jobs_path or web_urls:
            profile, jobs, rankings = self.discover_and_rank(
                cv_path=cv_path,
                jobs_path=jobs_path,
                web_urls=web_urls,
                limit=limit,
            )
        else:
            profile = parse_cv(cv_path)
            jobs = [Job.from_dict(item) for item in _read_json(self.paths.jobs, [])]
            rankings = [MatchResult.from_dict(item) for item in _read_json(self.paths.rankings, [])]
            if limit is not None:
                rankings = rankings[:limit]
        jobs_by_id = {job.id: job for job in jobs}
        composer = ApplicationComposer()
        proposals = [
            composer.compose(profile, jobs_by_id[result.job_id], result)
            for result in rankings
            if result.job_id in jobs_by_id
        ]
        saved = self.store.upsert_many(proposals)
        for proposal in saved:
            self.audit.record(
                "proposal_recorded",
                {
                    "proposal_id": proposal.id,
                    "job_id": proposal.job.id,
                    "status": proposal.status,
                    "score": proposal.match.score,
                },
            )
        return saved

    def submit_dry_run(self, proposal_id: str, output_dir: Path | None = None) -> object:
        gate = ApprovalGate(self.store, self.audit)
        submitter = DryRunFileSubmitter(output_dir or self.paths.dry_run_dir)
        service = SubmissionService(
            store=self.store,
            gate=gate,
            submitter=submitter,
            ledger=SubmissionLedger(self.paths.submissions),
            audit=self.audit,
        )
        return service.submit(proposal_id)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _read_json(path: Path, default: object) -> object:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8") or "null")
