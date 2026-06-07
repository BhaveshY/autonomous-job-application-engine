from __future__ import annotations

import json
import subprocess
import sys


def _run(args: list[str], *, cwd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "ajae", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def test_cli_smoke_flow(tmp_path) -> None:
    repo = str(tmp_path)
    cv = tmp_path / "cv.md"
    jobs = tmp_path / "jobs.json"
    state = tmp_path / "state"
    cv.write_text(
        """# Alex Rivera
alex@example.com
Location: Remote

## Summary
Python engineer building workflow automation.

## Skills
Python, workflow automation, pytest
""",
        encoding="utf-8",
    )
    jobs.write_text(
        json.dumps(
            {
                "jobs": [
                    {
                        "id": "automation",
                        "title": "Workflow Automation Engineer",
                        "company": "Example",
                        "location": "Remote",
                        "description": "Python workflow automation with pytest.",
                        "required_skills": ["Python", "workflow automation", "pytest"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    init = _run(["init", "--state-dir", str(state)], cwd=repo)
    assert init.returncode == 0, init.stderr

    run = _run(["run", "--cv", str(cv), "--jobs", str(jobs), "--state-dir", str(state)], cwd=repo)
    assert run.returncode == 0, run.stderr
    assert "pending" in run.stdout

    proposals = json.loads((state / "proposals.json").read_text(encoding="utf-8"))
    proposal_id = proposals[0]["id"]

    refused = _run(["submit", proposal_id, "--state-dir", str(state)], cwd=repo)
    assert refused.returncode == 2
    assert "explicit approval is required" in refused.stderr

    approve = _run(["approve", proposal_id, "--state-dir", str(state)], cwd=repo)
    assert approve.returncode == 0, approve.stderr

    submit = _run(["submit", proposal_id, "--state-dir", str(state)], cwd=repo)
    assert submit.returncode == 0, submit.stderr
    assert "dry-run submission" in submit.stdout

    status = _run(["status", "--state-dir", str(state)], cwd=repo)
    assert status.returncode == 0, status.stderr
    assert "submitted" in status.stdout


def test_cli_run_accepts_config_without_jobs_argument(tmp_path) -> None:
    repo = str(tmp_path)
    cv = tmp_path / "cv.md"
    jobs = tmp_path / "jobs.json"
    config = tmp_path / "ajae.toml"
    state = tmp_path / "state"
    cv.write_text(
        """# Alex Rivera
alex@example.com
Location: Remote

## Summary
Python engineer building workflow automation.

## Skills
Python, workflow automation, pytest
""",
        encoding="utf-8",
    )
    jobs.write_text(
        json.dumps(
            {
                "jobs": [
                    {
                        "id": "automation",
                        "title": "Workflow Automation Engineer",
                        "company": "Example",
                        "location": "Remote",
                        "description": "Python workflow automation with pytest.",
                        "required_skills": ["Python", "workflow automation", "pytest"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    config.write_text(
        """
[run]
cv = "cv.md"
jobs = "jobs.json"
state_dir = "state"
limit = 1

[llm]
provider = "offline"
""".lstrip(),
        encoding="utf-8",
    )

    run = _run(["run", "--config", str(config)], cwd=repo)

    assert run.returncode == 0, run.stderr
    assert "pending" in run.stdout
    proposals = json.loads((state / "proposals.json").read_text(encoding="utf-8"))
    assert len(proposals) == 1


def test_cli_propose_uses_persisted_discovery_without_source_argument(tmp_path) -> None:
    repo = str(tmp_path)
    cv = tmp_path / "cv.md"
    jobs = tmp_path / "jobs.json"
    state = tmp_path / "state"
    cv.write_text(
        """# Alex Rivera
alex@example.com
Location: Remote

## Summary
Python engineer building workflow automation.

## Skills
Python, workflow automation, pytest
""",
        encoding="utf-8",
    )
    jobs.write_text(
        json.dumps(
            {
                "jobs": [
                    {
                        "id": "automation",
                        "title": "Workflow Automation Engineer",
                        "company": "Example",
                        "location": "Remote",
                        "description": "Python workflow automation with pytest.",
                        "required_skills": ["Python", "workflow automation", "pytest"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    init = _run(["init", "--state-dir", str(state)], cwd=repo)
    assert init.returncode == 0, init.stderr

    discover = _run(
        ["discover", "--cv", str(cv), "--jobs", str(jobs), "--state-dir", str(state)],
        cwd=repo,
    )
    assert discover.returncode == 0, discover.stderr
    assert "Discovered 1 jobs" in discover.stdout

    propose = _run(["propose", "--cv", str(cv), "--state-dir", str(state)], cwd=repo)
    assert propose.returncode == 0, propose.stderr
    assert "pending" in propose.stdout
