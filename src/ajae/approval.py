"""Approval store and gate."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .audit import AuditLogger
from .errors import ApprovalRequiredError, EngineError, ProposalNotFoundError
from .models import Proposal, utc_now

APPROVED = "approved"
PENDING = "pending"
REJECTED = "rejected"
SUBMITTED = "submitted"


@dataclass
class ProposalStore:
    path: Path

    def __post_init__(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.save_all([])

    def list(self) -> list[Proposal]:
        return sorted(self._load().values(), key=lambda proposal: proposal.created_at)

    def get(self, proposal_id: str) -> Proposal:
        proposals = self._load()
        if proposal_id not in proposals:
            raise ProposalNotFoundError(f"Unknown proposal: {proposal_id}")
        return proposals[proposal_id]

    def upsert_many(self, proposals: list[Proposal]) -> list[Proposal]:
        existing = self._load()
        updated: list[Proposal] = []
        for proposal in proposals:
            if proposal.id in existing:
                current = existing[proposal.id]
                status = current.status
                if _material_content_changed(current, proposal):
                    status = PENDING
                proposal = Proposal(
                    id=proposal.id,
                    profile_name=proposal.profile_name,
                    job=proposal.job,
                    match=proposal.match,
                    package=proposal.package,
                    status=status,
                    created_at=current.created_at,
                    updated_at=utc_now(),
                )
            existing[proposal.id] = proposal
            updated.append(proposal)
        self.save_all(list(existing.values()))
        return updated

    def update_status(self, proposal_id: str, status: str) -> Proposal:
        proposals = self._load()
        if proposal_id not in proposals:
            raise ProposalNotFoundError(f"Unknown proposal: {proposal_id}")
        current = proposals[proposal_id]
        updated = Proposal(
            id=current.id,
            profile_name=current.profile_name,
            job=current.job,
            match=current.match,
            package=current.package,
            status=status,
            created_at=current.created_at,
            updated_at=utc_now(),
        )
        proposals[proposal_id] = updated
        self.save_all(list(proposals.values()))
        return updated

    def save_all(self, proposals: list[Proposal]) -> None:
        data = [proposal.to_dict() for proposal in sorted(proposals, key=lambda item: item.id)]
        self.path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def _load(self) -> dict[str, Proposal]:
        if not self.path.exists():
            return {}
        payload = json.loads(self.path.read_text(encoding="utf-8") or "[]")
        if isinstance(payload, dict):
            payload = payload.get("proposals", [])
        return {
            proposal.id: proposal
            for proposal in (Proposal.from_dict(item) for item in payload)
        }


@dataclass
class ApprovalGate:
    store: ProposalStore
    audit: AuditLogger | None = None

    def approve(self, proposal_id: str) -> Proposal:
        current = self.store.get(proposal_id)
        if current.status == SUBMITTED:
            self._record(
                "approval_refused",
                {"proposal_id": proposal_id, "status": current.status, "reason": "submitted"},
            )
            raise EngineError(f"Proposal {proposal_id} is already submitted")
        proposal = self.store.update_status(proposal_id, APPROVED)
        self._record("approval_recorded", {"proposal_id": proposal_id, "status": APPROVED})
        return proposal

    def reject(self, proposal_id: str) -> Proposal:
        current = self.store.get(proposal_id)
        if current.status == SUBMITTED:
            self._record(
                "approval_refused",
                {"proposal_id": proposal_id, "status": current.status, "reason": "submitted"},
            )
            raise EngineError(f"Proposal {proposal_id} is already submitted")
        proposal = self.store.update_status(proposal_id, REJECTED)
        self._record("approval_recorded", {"proposal_id": proposal_id, "status": REJECTED})
        return proposal

    def require_approved(self, proposal_id: str) -> Proposal:
        proposal = self.store.get(proposal_id)
        if proposal.status == SUBMITTED:
            self._record(
                "submission_refused",
                {"proposal_id": proposal_id, "status": proposal.status, "reason": "submitted"},
            )
            raise ApprovalRequiredError(f"Proposal {proposal_id} is already submitted")
        if proposal.status != APPROVED:
            self._record(
                "submission_refused",
                {"proposal_id": proposal_id, "status": proposal.status, "reason": "not_approved"},
            )
            raise ApprovalRequiredError(
                f"Proposal {proposal_id} is {proposal.status}; explicit approval is required"
            )
        return proposal

    def _record(self, event_type: str, payload: dict[str, object]) -> None:
        if self.audit:
            self.audit.record(event_type, payload)


def _material_content_changed(current: Proposal, incoming: Proposal) -> bool:
    return (
        current.profile_name != incoming.profile_name
        or current.job != incoming.job
        or current.match != incoming.match
        or current.package != incoming.package
    )
