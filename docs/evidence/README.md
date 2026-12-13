# Evidence

Screenshots and logs that back the ✅ rows in the main README. Each file is named after the milestone it proves.

| File | Shows | Milestone |
|---|---|---|
| `m1-local-curl.png` | `/readyz` returns ready and `POST /chat` returns a reply, from the Compose stack | M1 |
| `m1-ci-green.png` | GitHub Actions run for the M1 commit passing (tests on PostgreSQL, migration check, Docker build) | M1 |
| `m1-compose-logs.png` | Structured JSON request logs from the running container | M1 |

## Rules for adding evidence

- **Mask before committing:** AWS account IDs, ARNs that contain them, email addresses, access keys, tokens and anything in a URL query string. A public repository is permanent.
- Prefer a tight crop that shows the proof (the status, the output, the timestamp) over a full-screen capture.
- Keep file names lowercase with hyphens and the milestone prefix, for example `m2-alb-response.png`.
- Pair a screenshot with the matching row in the README status table, and write what it proves in one sentence in the table above.
- Raw command output (for example `terraform apply` or an `EXPLAIN ANALYZE` plan) can be added as a `.txt` file next to the screenshot.
