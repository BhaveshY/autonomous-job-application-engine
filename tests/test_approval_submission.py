import json
from dataclasses import replace

import pytest

from ajae.approval import APPROVED, PENDING, SUBMITTED, ApprovalGate, ProposalStore
from ajae.composition import ApplicationComposer
from ajae.errors import ApprovalRequiredError, EngineError
from ajae.matching import MatchingAgent
from ajae.models import CandidateProfile, Job, SubmissionRecord
from ajae.submission import DryRunFileSubmitter, SubmissionLedger, SubmissionService


def _proposal():
    profile = CandidateProfile(name="Alex", email="alex@example.com", skills=["Python"])
    job = Job(
        id="python-job",
        title="Python Engineer",
        company="Example Co",
        description="Python services",
    )
    match = MatchingAgent().score(profile, job)
    return ApplicationComposer().compose(profile, job, match)


class _CountingSubmitter:
    name = "counting-submitter"

    def __init__(self) -> None:
        self.calls = 0

    def submit(self, proposal):
        self.calls += 1
        return SubmissionRecord(
            id=f"submission-{self.calls}",
            proposal_id=proposal.id,
            adapter=self.name,
            status="recorded",
            destination=f"memory://{proposal.id}",
        )


@pytest.mark.parametrize("preserved_status", [APPROVED, SUBMITTED])
def test_changed_approved_or_submitted_proposal_returns_to_pending(
    tmp_path, preserved_status: str
) -> None:
    store = ProposalStore(tmp_path / "proposals.json")
    [proposal] = store.upsert_many([_proposal()])
    store.update_status(proposal.id, preserved_status)
    changed = replace(
        proposal,
        job=replace(proposal.job, description="Python services with new on-call duties"),
        match=replace(proposal.match, score=proposal.match.score + 1),
        package=replace(
            proposal.package,
            cover_letter=f"{proposal.package.cover_letter}\n\nAdditional unapproved content.",
        ),
    )

    [saved] = store.upsert_many([changed])

    assert saved.status == PENDING
    assert store.get(proposal.id).status == PENDING
    assert store.get(proposal.id).job.description == changed.job.description
    assert store.get(proposal.id).package.cover_letter == changed.package.cover_letter


def test_submitted_proposal_cannot_be_approved_or_rejected(tmp_path) -> None:
    store = ProposalStore(tmp_path / "proposals.json")
    [proposal] = store.upsert_many([_proposal()])
    store.update_status(proposal.id, SUBMITTED)
    gate = ApprovalGate(store)

    with pytest.raises(EngineError, match="already submitted"):
        gate.approve(proposal.id)

    assert store.get(proposal.id).status == SUBMITTED

    with pytest.raises(EngineError, match="already submitted"):
        gate.reject(proposal.id)

    assert store.get(proposal.id).status == SUBMITTED


def test_submitted_proposal_cannot_be_reapproved_for_duplicate_submission(tmp_path) -> None:
    store = ProposalStore(tmp_path / "proposals.json")
    [proposal] = store.upsert_many([_proposal()])
    gate = ApprovalGate(store)
    submitter = _CountingSubmitter()
    ledger = SubmissionLedger(tmp_path / "submissions.json")
    service = SubmissionService(
        store=store,
        gate=gate,
        submitter=submitter,
        ledger=ledger,
    )

    gate.approve(proposal.id)
    service.submit(proposal.id)

    with pytest.raises(EngineError, match="already submitted"):
        gate.approve(proposal.id)
    with pytest.raises(ApprovalRequiredError, match="already submitted"):
        service.submit(proposal.id)

    assert submitter.calls == 1
    assert len(ledger.list()) == 1


def test_submission_requires_explicit_approval(tmp_path) -> None:
    store = ProposalStore(tmp_path / "proposals.json")
    [proposal] = store.upsert_many([_proposal()])
    gate = ApprovalGate(store)
    service = SubmissionService(
        store=store,
        gate=gate,
        submitter=DryRunFileSubmitter(tmp_path / "out"),
        ledger=SubmissionLedger(tmp_path / "submissions.json"),
    )

    with pytest.raises(ApprovalRequiredError):
        service.submit(proposal.id)

    gate.approve(proposal.id)
    record = service.submit(proposal.id)

    assert record.status == "dry-run-recorded"
    assert store.get(proposal.id).status == "submitted"
    output = json.loads((tmp_path / "out" / f"{proposal.id}.json").read_text(encoding="utf-8"))
    assert output["notice"] == "Dry-run only. No external job site was contacted."
