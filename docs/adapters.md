# Adapter Extension

## Job Sources

Implement the `JobSource` protocol from `ajae.sources`:

```python
class MySource:
    def discover(self) -> list[Job]:
        ...
```

Use `LocalJSONJobSource` for offline fixtures and `HTTPJobSource` for robots.txt-aware HTTP discovery. HTTP discovery parses JSON job payloads first, then falls back to a minimal HTML extraction.

## Submitters

Implement the `Submitter` protocol from `ajae.submission`:

```python
class MySubmitter:
    name = "my-adapter"

    def submit(self, proposal: Proposal) -> SubmissionRecord:
        ...
```

Keep real submitters narrow and site-specific. They should never bypass CAPTCHAs, logins, robots.txt, or terms of service. The core service will call submitters only after `ApprovalGate.require_approved` succeeds.
