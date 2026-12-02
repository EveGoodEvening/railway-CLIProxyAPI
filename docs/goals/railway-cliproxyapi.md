# CLIProxyAPI on Railway

## Control summary

- ASSESS the ledger and checkout, CHOOSE the next evidence-driven move, EXECUTE with delegates, EVALUATE against AC, UPDATE the ledger and checkpoint. Resume with status, worktrees, and active/review bookkeeping.
- Proactive: no user questions. Resolve uncertainty with research, proposals or spikes; record every decision and scope change. Only implement firm reviewed scope (single-slice exception).
- Independent implementer and reviewer; triage every finding. Replan on broken assumptions or loop limits. Commit only owned green changes with Conventional Commits; do not push.
- Pause only for unavailable required tools/access/external state, unsafe external changes, or review budget exhaustion; complete unblocked moves, record unblock condition, and commit before stopping.
- Reread the ledger. The gate passes only when every AC has verified evidence or a valid recorded blocker or deferral; every dropped, weakened, superseded, or invalidated AC or work item cites its decision-log entry; no decision is open; no finding is open with triage Fix or Replan; no plan section is still unknown-until unless its trigger is recorded as blocked; a final whole-change REVIEW-LOOP has converged; and you have rerun the full project gates (build/typecheck, tests, lint as applicable) on the final tree after the last change, and they pass. If any item is still doable now, continue the loop instead. When the gate passes, quote every work item that is not done with its status and reason, commit the final ledger, then stop.

## Acceptance criteria

1. A Railway-compatible repository template deploys upstream CLIProxyAPI from this repository, following the applicable conventions of [railway-t3-code](https://github.com/tpkowastaken/railway-t3-code); specify how the public domain, port, and health check work.
2. Config and authentication state, including credentials refreshed or added by CLIProxyAPI, survive redeploy with the same volume; startup is repeatable and does not replace existing state. Verify with a restart test, not only documentation.
3. Deployment instructions cover volume setup, secret handling, authentication, and access to the proxy; no real credentials are checked in or exposed by the default deployment. Verify locally without real credentials; cloud publication/deployment is external.

## Plan

- Tentative, unreviewed: inspect reference and actual upstream, establish deployment and persistence contracts, then implement the smallest operational template and document deployment.

## Work items

| ID | Kind | AC | Status | Evidence |
| --- | --- | --- | --- | --- |
| R1 | research | 1–3 | active | Reference, Railway contracts, upstream contracts, and plan pending |
| I1 | impl | 1–3 | todo | Template, docs, and executable gates |
| V1 | review | 1–3 | todo | Independent whole-change review and final gates |

## Decision log

- D1 — Resume or bootstrap? Options: adopt existing artifacts or create one ledger. Empty checkout and unborn branch (`git ls-files --cached --others --exclude-standard`, `git worktree list`); create this ledger. No artifacts to migrate.

## Findings and open questions

- Q1 — Open: how Railway provisions or imports templates and volume mounts, and what can be verified without publication. Resolve via reference and platform research.
- Q2 — Open: supported upstream image, config and credential paths, headless login, health endpoint and security defaults. Resolve via upstream research.

## Iteration log

- 1 — Bootstrap tracker and choose independent research on Railway and upstream rather than guessing deployment or persistence; contradictory platform or image contracts change the implementation plan.
