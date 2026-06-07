import json

import pytest

from ajae.approval import ApprovalGate, ProposalStore
from ajae.composition import ApplicationComposer
from ajae.errors import ApprovalRequiredError
from ajae.matching import MatchingAgent
from ajae.models import CandidateProfile, Job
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
