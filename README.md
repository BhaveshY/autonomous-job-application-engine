# Autonomous Job Application Engine

A human-in-the-loop, robots.txt-aware agentic pipeline for finding, ranking, preparing,
approving, and submitting job applications.

This repository is a practical MVP. It runs offline by default against local fixtures, uses
deterministic ranking, prepares tailored application packages, and refuses submission until a
specific proposal has been explicitly approved.

## What It Does

- Parses a CV/resume into a candidate profile.
- Loads jobs from a local JSON source, or from HTTP URLs only when robots.txt allows fetching.
- Ranks jobs deterministically with a heuristic matching agent.
- Optionally attaches notes from an LLM provider abstraction.
- Composes cover letters and application answers.
- Stores pending proposals for human review.
- Enforces approval in the submission service.
- Records dry-run submissions to local files for safe end-to-end testing.
- Writes audit records for discovery, ranking, proposal, approval, and submission events.

## Install

```bash
python -m pip install -e .[dev]
```

## Happy Path

Run the bundled demo:

```bash
ajae demo
ajae status --state-dir .ajae-demo
```

Or run the same flow explicitly:

```bash
ajae init --state-dir .ajae-demo
ajae run --cv examples/cv.md --jobs examples/jobs.json --state-dir .ajae-demo --limit 3
ajae status --state-dir .ajae-demo
```

Submission is blocked until approval:

```bash
ajae submit <proposal_id> --state-dir .ajae-demo
```

Approve exactly one proposal, then record a dry-run submission:

```bash
ajae approve <proposal_id> --state-dir .ajae-demo
ajae submit <proposal_id> --state-dir .ajae-demo
```

The dry-run adapter writes a JSON package under `.ajae-demo/dry-run-submissions/`. No external
job site is contacted.

## CLI Commands

- `ajae init`: initialize local state.
- `ajae demo`: run the bundled offline fixture flow.
- `ajae discover`: discover and rank jobs.
- `ajae propose`: create pending proposals from discovered jobs or provided sources.
- `ajae run`: discover, rank, and propose in one command.
- `ajae approve <proposal_id>`: approve one proposal.
- `ajae reject <proposal_id>`: reject one proposal.
- `ajae submit <proposal_id>`: submit one approved proposal through the dry-run adapter.
- `ajae status`: list proposals and statuses.

## Local Sources

`examples/jobs.json` shows the supported fixture format:

```json
{
  "jobs": [
    {
      "id": "python-platform-engineer",
      "title": "Python Platform Engineer",
      "company": "Northstar Data",
      "description": "Build Python services..."
    }
  ]
}
```

## HTTP Sources and robots.txt

HTTP job discovery is opt-in with `--web-url`. The engine checks the origin's `robots.txt` before
fetching each URL. Missing or unreachable robots.txt is treated conservatively by default, so the
job URL is not fetched.

## LLM Providers

The default provider is `offline`. To use an OpenAI-compatible chat completions endpoint, set:

```bash
export AJA_LLM_PROVIDER=openai-compatible
export AJA_LLM_CHAT_COMPLETIONS_URL=https://provider.example/v1/chat/completions
export AJA_LLM_MODEL=model-name
export AJA_LLM_API_KEY=...
```

The source code and example config do not contain secrets.

## Development

```bash
python -m ruff check .
python -m pytest -q
```

GitHub Actions runs install, lint, and tests on pull requests and pushes to `main`.

More detail:

- [Safety and compliance](docs/safety-compliance.md)
- [Adapter extension](docs/adapters.md)
- [LLM provider extension](docs/llm-providers.md)
