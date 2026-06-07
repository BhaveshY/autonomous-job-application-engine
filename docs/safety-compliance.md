# Safety and Compliance

This MVP is intentionally human-in-the-loop.

- Job discovery respects robots.txt for HTTP sources.
- Missing or unreachable robots.txt is treated conservatively by default and is not fetched.
- The CLI has no bulk submit command.
- Submission requires an explicit approval record for a single proposal ID.
- The included submitter is a dry-run file adapter. It writes a local JSON record and does not contact job sites.
- Real submitters should be implemented as adapters and must handle site-specific terms, authentication, rate limits, and user consent outside the core pipeline.
- The engine does not bypass CAPTCHAs, logins, paywalls, robots.txt, or site terms.
- Secrets are never stored in config examples or source code. Optional LLM credentials are read from environment variables only.

The approval gate is enforced in `SubmissionService`, so command defaults cannot submit a pending or rejected proposal.
