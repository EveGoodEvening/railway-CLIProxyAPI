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
4. A hosted Railway template can be imported with the documented source, volume, environment, port and health settings and verified against a new deployment; track hosted creation and smoke verification separately from the repository implementation.

## Plan

- Firm candidate, unreviewed: [implementation plan §§1–3, 5–7](evidence/implementation-plan.md): pinned thin image, mounted `/data` for config/auth, first-boot seeding, direct `/healthz`, and exact dashboard/composer recipe with real Docker gates. Spike resolves image identity, listener and UID assumptions.
- Tentative, unreviewed: [implementation plan §4 and helper/tooling options](evidence/implementation-plan.md): choose the smallest supported operator auth/import/rotation paths and cut duplicated tooling or unnecessary upstream restrictions after review. Keep default management disabled, persistence and secret handling verified.
- Unknown-until(authorized Railway workspace and accessible published source), unreviewed: actual hosted template import, volume/network/composer behavior and sharing. Trigger blocked by D5/X1; review the handoff recipe locally.

## Work items

| ID | Kind | AC | Status | Evidence |
| --- | --- | --- | --- | --- |
| R1 | research | 1–3 | done | [Platform/reference](evidence/railway.md), [upstream](evidence/upstream.md), and [Docker spike](evidence/image-spike.md) establish deployment and persistence contracts |
| P1 | design | 1–4 | active | [Draft](evidence/implementation-plan.md) awaits [independent plan review](t3-thread://v2/97c551f1-aa14-49f0-a159-f347ef586a04/thread:delegated-task:command%3Amcp%3Ab951cd64-1559-4cd1-ae64-e190252da64c%3Adelegate-task%3A46e740d0-9ca6-4380-ad90-63af8e0b3796) of `1bff1b3` |
| I1 | impl | 1–3 | todo | Template, docs, and executable gates |
| V1 | review | 1–3 | todo | Independent whole-change review and final gates |
| X1 | review | 4 | blocked | D5: Railway workspace and published source unavailable here; creating, deploying, and sharing changes external state |

## Decision log

- D1 — Resume or bootstrap? Options: adopt existing artifacts or create one ledger. Empty checkout and unborn branch (`git ls-files --cached --others --exclude-standard`, `git worktree list`); create this ledger. No artifacts to migrate.
- D2 — Where to verify? Options: execute local container and static Railway contract checks, or deploy/publish in a live Railway account. Local Docker client and daemon both report `29.9.2`; checkout has no Git remote and `railway` CLI is absent. Use real local image checks, and track live Railway import, deployment and publication separately as external verification/action; do not imply public availability without evidence.
- D3 — What constitutes a Railway template? Options: GitHub template or legacy `railway.json`, current project IaC, and a Railway-hosted template snapshot. [Platform/reference evidence](evidence/railway.md) shows that the reference button points to a separately created Railway template and that legacy configuration is unavailable for new services. Deliver a deployable service source and exact composer settings; a genuine Railway template URL requires creating it in Railway. Do not copy the obsolete config or present a placeholder Deploy button. Decide whether current IaC adds value in the reviewed plan.
- D4 — Which deployment base? Options: floating `latest`, source rebuild, and official pinned image. [Tagged upstream source and registry evidence](evidence/upstream.md) support `eceasy/cli-proxy-api:v8.1.11` plus its multiarch index digest; use as design baseline without a source rebuild. Docker verification remains separate.
- D5 — Clarify AC4 to track hosted acceptance instead of conflating it with a green local build. Alternatives: claim an untested Railway import, or record the external blocker. Choose blocker: checkout has no published remote and no authenticated Railway workspace is available to this task; provisioning/deployment would change external systems. Unblock with a published GitHub source and an authorized Railway workspace, then create the shareable template, import it from scratch, verify public HTTPS/port/health plus same-volume redeploy and report the real URL. Do not equate a shareable URL with marketplace listing.
- D6 — Health and port contract. [Docker spike](evidence/image-spike.md) observed unauthenticated `GET /healthz` returning 200 with Railway's Host, a listener on `server.port` rather than injected `$PORT`, and survival of config plus app-written synthetic auth after container replacement. Use upstream `/healthz`, explicitly align listener and Railway port, and retain the entire auth tree alongside config. No extra reverse proxy for health; no claim of live OAuth refresh proof.
- D7 — Use the [implementation plan](evidence/implementation-plan.md) as the sole plan artifact linked here; it compares bootstrap, persistence, platform definition and access paths. Reconcile confirmed spike details under D6 and request review of remaining assumptions, scope and security before authorizing work.

## Findings and open questions

- Q1 — Closed via [Railway/reference research](evidence/railway.md): the composer provisions the volume, service variables, healthcheck, and networking; actual import, redeploy, and publication require external Railway state.
- Q2 — Closed via [tagged source](evidence/upstream.md) and [Docker spike](evidence/image-spike.md). Wrapper-specific bootstrap/auth persistence still needs I1's Docker gate; cloud proof is tracked by X1.

## Iteration log

- 1 — Bootstrap tracker and choose independent research on Railway and upstream rather than guessing deployment or persistence; contradictory platform or image contracts change the implementation plan.
- 2 — Start Railway/reference ([worker](t3-thread://v2/97c551f1-aa14-49f0-a159-f347ef586a04/thread:delegated-task:command%3Amcp%3Ab951cd64-1559-4cd1-ae64-e190252da64c%3Adelegate-task%3Aec95c407-8647-4f31-a9e7-441ee1b92bf5)) and upstream contract research ([worker](t3-thread://v2/97c551f1-aa14-49f0-a159-f347ef586a04/thread:delegated-task:command%3Amcp%3Ab951cd64-1559-4cd1-ae64-e190252da64c%3Adelegate-task%3Ab610a705-851a-43b3-8cb2-d1aae3b38922)) in parallel; output targets `docs/goals/evidence/railway.md`, `docs/goals/evidence/upstream.md`. Docker daemon is reachable for local image gates. Defer plan review until the evidence files exist; unsupported Railway mounts or an incompatible official image would change the design.
- 3 — Probe official image in scratch Docker state while static research runs, rather than treating image docs as runtime proof. Capture observed path, health, and volume behavior in `docs/goals/evidence/image-spike.md`; inconsistencies or failed reuse require choosing a different image/bootstrap contract.
- 4 — Accept the platform/reference evidence; reject a legacy-only template because new services cannot use it. If official current IaC can represent everything and be verified locally, consider it as an additional reproducible route in planning.
- 5 — Delegate concrete plan drafting with both static evidence files as inputs; reject implementing directly from examples because config, remote management, and test contracts need independent review. An image-spike contradiction changes the draft assumptions.
- 6 — Accept the image spike for the upstream boundary and commit the evidence. Reject copying the T3 health route or assuming upstream consumes Railway's `$PORT`; a deliberate port mismatch must be caught or avoided by the final design.
- 7 — Choose PLAN-REVIEW now rather than implement or run another general spike. Infeasible or overbuilt operator/bootstrap requirements should produce an explicit plan diff before implementation.
