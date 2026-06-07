"""Submission adapters and approval-enforcing service."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .approval import SUBMITTED, ApprovalGate, ProposalStore
from .audit import AuditLogger
from .models import Proposal, SubmissionRecord, stable_id, utc_now


class Submitter(Protocol):
    name: str

    def submit(self, proposal: Proposal) -> SubmissionRecord:
        """Submit an approved proposal and return an audit record."""


@dataclass
class DryRunFileSubmitter:
    output_dir: Path
    name: str = "dry-run-file"

    def __post_init__(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def submit(self, proposal: Proposal) -> SubmissionRecord:
        record = SubmissionRecord(
            id=stable_id("submission", proposal.id, utc_now()),
            proposal_id=proposal.id,
            adapter=self.name,
            status="dry-run-recorded",
            destination=str(self.output_dir / f"{proposal.id}.json"),
            metadata={"job_id": proposal.job.id, "company": proposal.job.company},
        )
        payload = {
            "record": record.to_dict(),
            "proposal": proposal.to_dict(),
            "notice": "Dry-run only. No external job site was contacted.",
        }
        Path(record.destination).write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return record


@dataclass
class SubmissionLedger:
    path: Path

    def __post_init__(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.save([])

    def append(self, record: SubmissionRecord) -> None:
        records = self.list()
        records.append(record)
        self.save(records)

    def list(self) -> list[SubmissionRecord]:
        payload = json.loads(self.path.read_text(encoding="utf-8") or "[]")
        return [SubmissionRecord.from_dict(item) for item in payload]

    def save(self, records: list[SubmissionRecord]) -> None:
        self.path.write_text(
            json.dumps([record.to_dict() for record in records], indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )


@dataclass
class SubmissionService:
    store: ProposalStore
    gate: ApprovalGate
    submitter: Submitter
    ledger: SubmissionLedger
    audit: AuditLogger | None = None
    submitted_status: str = field(default=SUBMITTED)

    def submit(self, proposal_id: str) -> SubmissionRecord:
        proposal = self.gate.require_approved(proposal_id)
        record = self.submitter.submit(proposal)
        self.ledger.append(record)
        self.store.update_status(proposal_id, self.submitted_status)
        if self.audit:
            self.audit.record(
                "submission_recorded",
                {
                    "proposal_id": proposal_id,
                    "adapter": record.adapter,
                    "status": record.status,
                    "destination": record.destination,
                },
            )
        return record
