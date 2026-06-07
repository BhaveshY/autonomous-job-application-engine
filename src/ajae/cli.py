"""Command-line interface for the Autonomous Job Application Engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .approval import ApprovalGate, ProposalStore
from .config import load_config
from .errors import EngineError
from .llm import provider_from_env
from .orchestrator import ApplicationPipeline


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except EngineError as exc:
        print(str(exc), file=sys.stderr)
        return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ajae",
        description="Human-in-the-loop, robots.txt-aware job application engine.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Initialize local engine state")
    _add_state_arg(init_parser)
    init_parser.set_defaults(func=cmd_init)

    demo_parser = subparsers.add_parser("demo", help="Run the bundled offline demo")
    _add_state_arg(demo_parser, default=".ajae-demo")
    demo_parser.add_argument("--limit", type=int, default=3)
    demo_parser.set_defaults(func=cmd_demo)

    run_parser = subparsers.add_parser("run", help="Discover, rank, and propose applications")
    _add_common_run_args(run_parser, require_jobs=False)
    run_parser.set_defaults(func=cmd_run)

    discover_parser = subparsers.add_parser("discover", help="Discover and rank jobs")
    _add_common_run_args(discover_parser, require_jobs=False)
    discover_parser.set_defaults(func=cmd_discover)

    propose_parser = subparsers.add_parser("propose", help="Create pending application proposals")
    _add_common_run_args(propose_parser, require_jobs=False)
    propose_parser.set_defaults(func=cmd_propose)

    approve_parser = subparsers.add_parser("approve", help="Approve one pending proposal")
    _add_state_arg(approve_parser)
    approve_parser.add_argument("proposal_id")
    approve_parser.set_defaults(func=cmd_approve)

    reject_parser = subparsers.add_parser("reject", help="Reject one proposal")
    _add_state_arg(reject_parser)
    reject_parser.add_argument("proposal_id")
    reject_parser.set_defaults(func=cmd_reject)

    submit_parser = subparsers.add_parser("submit", help="Submit one approved proposal")
    _add_state_arg(submit_parser)
    submit_parser.add_argument("proposal_id")
    submit_parser.add_argument("--output-dir", type=Path)
    submit_parser.set_defaults(func=cmd_submit)

    status_parser = subparsers.add_parser("status", help="Show proposal and submission status")
    _add_state_arg(status_parser)
    status_parser.add_argument("--json", action="store_true", dest="as_json")
    status_parser.set_defaults(func=cmd_status)

    return parser


def _add_state_arg(parser: argparse.ArgumentParser, *, default: str = ".ajae") -> None:
    parser.add_argument("--state-dir", type=Path, default=Path(default))


def _add_common_run_args(
    parser: argparse.ArgumentParser, *, require_jobs: bool = True
) -> None:
    _add_state_arg(parser)
    parser.add_argument("--config", type=Path, help="Optional TOML config")
    parser.add_argument("--cv", type=Path, help="Path to the CV/resume file")
    parser.add_argument(
        "--jobs",
        type=Path,
        required=require_jobs,
        help="Path to local JSON job fixture/source",
    )
    parser.add_argument(
        "--web-url",
        action="append",
        default=[],
        help="HTTP job URL to fetch only if allowed by robots.txt",
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--llm-provider",
        default=None,
        help="Optional provider name; defaults to offline",
    )


def cmd_init(args: argparse.Namespace) -> int:
    pipeline = ApplicationPipeline(args.state_dir)
    pipeline.init_state()
    print(f"Initialized state in {args.state_dir}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    root = Path(__file__).resolve().parents[2]
    cv_path = root / "examples" / "cv.md"
    jobs_path = root / "examples" / "jobs.json"
    pipeline = ApplicationPipeline(args.state_dir)
    pipeline.init_state()
    proposals = pipeline.propose(cv_path=cv_path, jobs_path=jobs_path, limit=args.limit)
    _print_proposals(proposals)
    print("Generated pending proposals. Use `ajae approve <proposal_id>` before submit.")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    values = _run_values(args)
    pipeline = ApplicationPipeline(values["state_dir"], provider_from_env(values["llm_provider"]))
    proposals = pipeline.propose(
        cv_path=values["cv"],
        jobs_path=values["jobs"],
        web_urls=values["web_urls"],
        limit=values["limit"],
    )
    _print_proposals(proposals)
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    values = _run_values(args)
    pipeline = ApplicationPipeline(values["state_dir"], provider_from_env(values["llm_provider"]))
    _profile, jobs, rankings = pipeline.discover_and_rank(
        cv_path=values["cv"],
        jobs_path=values["jobs"],
        web_urls=values["web_urls"],
        limit=values["limit"],
    )
    print(f"Discovered {len(jobs)} jobs; recorded {len(rankings)} rankings")
    for result in rankings:
        print(f"{result.job_id}\t{result.score:.2f}\t{'; '.join(result.reasons)}")
    return 0


def cmd_propose(args: argparse.Namespace) -> int:
    values = _run_values(args)
    pipeline = ApplicationPipeline(values["state_dir"], provider_from_env(values["llm_provider"]))
    proposals = pipeline.propose(
        cv_path=values["cv"],
        jobs_path=values["jobs"],
        web_urls=values["web_urls"],
        limit=values["limit"],
    )
    _print_proposals(proposals)
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    store = ProposalStore(args.state_dir / "proposals.json")
    proposal = ApprovalGate(store).approve(args.proposal_id)
    print(f"Approved {proposal.id} for {proposal.job.title} at {proposal.job.company}")
    return 0


def cmd_reject(args: argparse.Namespace) -> int:
    store = ProposalStore(args.state_dir / "proposals.json")
    proposal = ApprovalGate(store).reject(args.proposal_id)
    print(f"Rejected {proposal.id} for {proposal.job.title} at {proposal.job.company}")
    return 0


def cmd_submit(args: argparse.Namespace) -> int:
    pipeline = ApplicationPipeline(args.state_dir)
    record = pipeline.submit_dry_run(args.proposal_id, output_dir=args.output_dir)
    print(f"Recorded dry-run submission {record.id} -> {record.destination}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    store = ProposalStore(args.state_dir / "proposals.json")
    proposals = store.list()
    if args.as_json:
        print(json.dumps([proposal.to_dict() for proposal in proposals], indent=2, sort_keys=True))
        return 0
    if not proposals:
        print("No proposals found")
        return 0
    for proposal in proposals:
        print(
            f"{proposal.id}\t{proposal.status}\t{proposal.match.score:.2f}\t"
            f"{proposal.job.title} at {proposal.job.company}"
        )
    return 0


def _run_values(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config(args.config)
    run_config = config.get("run", {}) if isinstance(config.get("run", {}), dict) else {}
    llm_config = config.get("llm", {}) if isinstance(config.get("llm", {}), dict) else {}
    cv = args.cv or _path_value(run_config.get("cv"))
    jobs = args.jobs or _path_value(run_config.get("jobs"))
    web_urls = args.web_url or list(run_config.get("web_urls", []))
    state_dir = args.state_dir
    if args.state_dir == Path(".ajae") and run_config.get("state_dir"):
        state_dir = _path_value(run_config.get("state_dir")) or args.state_dir
    limit = args.limit if args.limit is not None else run_config.get("limit")
    llm_provider = args.llm_provider or llm_config.get("provider")
    if cv is None:
        raise EngineError("--cv is required unless provided by --config")
    if args.command != "propose" and jobs is None and not web_urls:
        raise EngineError("--jobs or --web-url is required unless provided by --config")
    return {
        "cv": cv,
        "jobs": jobs,
        "web_urls": web_urls,
        "state_dir": state_dir,
        "limit": int(limit) if limit is not None else None,
        "llm_provider": llm_provider,
    }


def _path_value(value: object) -> Path | None:
    if isinstance(value, Path):
        return value
    if isinstance(value, str):
        return Path(value)
    return None


def _print_proposals(proposals: list[object]) -> None:
    print(f"Generated {len(proposals)} pending proposal(s)")
    for proposal in proposals:
        print(
            f"{proposal.id}\t{proposal.status}\t{proposal.match.score:.2f}\t"
            f"{proposal.job.title} at {proposal.job.company}"
        )
