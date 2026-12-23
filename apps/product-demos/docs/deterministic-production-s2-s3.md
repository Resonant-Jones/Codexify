# Deterministic production S2/S3 evidence

Date: 2026-12-22 UTC. Accepted starting point:
`62bc6a9c48eed9f84c7b4e888bd8576417e54237`.
Temporary branch: `campaign/deterministic-showcase-axis-s1`.
Mode: EXECUTE -> PROOF. No push, main merge, deployment or release qualification.

## S2: reusable session lifecycle

**Passed.** The [session CLI](../scripts/production-session.py),
[operator templates](../production/capture-profile.json) and
[runbook](production-sessions.md) reuse the accepted S1 topology and actual
frontend. No production application file or authentication contract changed.

Two independently named detached worktrees were provisioned at the accepted
full source revision:

| Session | Frontend / backend loopback ports | Observed execution |
| --- | --- | --- |
| `showcase-fa648d29012bb1c6` | 5179 / 63643 | Frozen offline preparation, real migrations, actual Guardian/Vite startup, unchanged S1 driver, retained captures, full retirement. |
| `showcase-77e054096267818b` | 63918 / 63919 | Distinct source/port namespace, no second heavy stack, source retirement while the first runtime remained reachable. |

Both lived under the campaign checkout's ignored
`.scratch/production-sessions/`. Both worktrees were removed through Git.
The primary's five containers, two networks and database volume were removed
after ownership checks. Ports closed and generated credential files disappeared.
The second session's retirement did not retire the first: its subsequent
runtime inspection succeeded. The existing S1 proof had passed before that
retirement.

The primary source stayed pinned and clean. Guardian source was mounted
read-only on an internal network; the ordinary local auth and unqualified
operator profile were retained. Exact dependency image IDs, locks, resource
names/IDs, ownership labels, template/runner bytes and artifact hashes remain
in each session packet. No shared runtime was stopped or repurposed.

The unchanged S1 driver completed A/B/C/D/A with five settled settings/storage/
DOM readbacks, zero reloads and real Workspace pane open/close. Successful take:

`showcase-fa648d29012bb1c6/artifacts/proof-2026-12-22T18-12-43-021Z/`

Receipt SHA-256:
`5891f6d24d1a47c8eafc8f57b8d04fa5adf1ca2ec0739e8ea17b3feaceb2b90e`.

Thirteen allowed artifact files were retained, including the unedited WebM and
six actual PNG checkpoints. No browser profile, credential or database snapshot
was included in retention. The earlier S1 evidence packet remains untouched.

An initial prepare attempt stopped on the known vendored manifest executable
mode change. A narrowly verified 755/644, zero-content correction fixed that
task-created worktree; preparation then passed without dependency/source
substitution. Other source edits remain blocking.

Validation from the repo root:

- `python3 -m unittest discover -s apps/product-demos/scripts -p test_production_session.py -v`:
  16 focused checks passed, including ownership/ID mismatch, planned-ID
  interruption recovery, PID reuse, port collision, edited source, symlink
  escape, daemon failure, capacity refusal and selective retention.
- `python3 -m py_compile apps/product-demos/scripts/production-session.py`:
  passed.
- Real CLI `create`, `prepare`, `start`, `status`, `retain` and
  `retire --remove-source`: passed as described above.
- Actual S1 browser driver against the newly provisioned source: passed.
- Git whitespace/documentation/commit checks: completed with the scoped commit.

Host capacity remains a real constraint. The runner checks disk and observed
Docker memory before new startup, and uses bounded resource limits. It refuses
pressure or missing local images instead of pruning shared state. Capacity
refusal is tested; it is not permission to resize or stop Air/Preview.

## S3: declarative actions and genuine capture

**Passed after S2 validation.** The [scene instructions](production-scenes.md),
[bounded validator](../scripts/production-scene.mjs) and
[capture adapter](../scripts/capture-scene.mjs) retain the demonstrated external
Vite-controller and rendered Workspace-button mechanism. No frontend export,
product route, command bus, authentication rule or presentation schema changed.

The new session `showcase-088ccb6e7892a658` pinned actual application source to
S2 commit `a7742fa8cb44c14aca9736f8335048f734cda525`, on dynamic loopback ports
50537 / 50538. New startup admission observed 5,209,927,680 host disk bytes free
and 1,702,487,913 of 8,319,696,896 Docker memory bytes in use. It used the same
immutable dependency substrate as S1, fresh database state and ordinary local
authentication. Each take used a separate owned Chromium profile.

The final executed driver and contract hashes are:

| Input | SHA-256 |
| --- | --- |
| Capture adapter | `621862702f51d3816501e6aeefdc5d64730549aeaba3757189343e2c58654009` |
| Scene contract | `628bd81ab7741a3c81b8051f0f1ab371f0678d017c3b71139d3dc298bb826396` |

Those exact bytes are preserved per take and committed with the S3 tooling.
The product source revision and external-tooling byte hashes have distinct
roles; the application worktree never contained uncommitted product changes.

### Selected successful takes

Both are under the session's `artifacts/` directory in the same ignored
production-session root used above.

| Scene / take | Observed result |
| --- | --- |
| `personalization-and-workspace` / `take-2026-12-22T18-29-54-320Z-4ba208` | 13 actions: five A/B/C/D/A appearance updates, real pane open/close and six PNG checkpoints; continuous WebM retained. |
| `workspace-continuous` / `take-2026-12-22T18-30-13-085Z-9a3e2c` | Four pane/checkpoint actions; continuous WebM retained, zero PNGs as authored. |

Receipt hashes respectively:

```text
c2058f8706c292a8ccc622be31cb2dcf2a3af83f22f717778835c0a0ee4d9caf
fe42ace5a6683691acee65679c7d8238c1baaeaaa07947c7de6b223e67f87828
```

Both completed with zero navigation, no frontend page errors and no blocked
external HTTP hosts observed. Controller/document identity remained constant.
The dock and fixture-text geometry had zero measured delta across the five
appearance observations; the permitted tolerance was one CSS pixel. All four
look PNGs were visually inspected. The actual Provider degraded banner was
visible in all six full-scene and both continuous-scene checkpoint observations.
No banner treatment, provider simulation or editorial transform was applied.

The full take's dispatch lateness ranged from 0.024 to 3.584 ms; the continuous
take ranged from 0.025 to 2.622 ms. No action dispatched early. Controller or
pane completion, explicit post-settle holds and checkpoint completion are
recorded separately. These observations are not general real-time guarantees
or intrinsic animation-duration measurements.

Both videos decoded fully without error. They are real VP8, 1920 x 1080 at
25 fps. Full-scene footage is 20.56 seconds / 1,707,345 bytes:

`raw-video/1c5f611c72ee992888bd8e8e8076f903.webm`

Continuous pane footage is 8.08 seconds / 675,292 bytes:

`raw-video/47a1360f7a7a2039c528e15ad4ae5061.webm`

The authored editorial fps is 30, with checkpoint holds/dissolve lengths kept
as unapplied data. `editorialApplied` is false. Native recording lead-in and
scene-zero timing are preserved without inventing an exact video-frame map.
No Remotion composition or seamless loop was implemented or rendered.

### Failures, corrections and limits

The first repeat-take fixture attempt encountered HTTP 400 because project
names are unique. The loader now reuses a project only when its exact synthetic
name and description match inside the verified owned database; other collisions
fail without modifying existing content. It creates a fresh thread per take and
verifies its project association. Both selected takes passed after this fix.
The failed attempt remains failed evidence.

Timing inspection exposed fractional browser-timer rounding that could dispatch
slightly early. The adapter now rechecks its monotonic deadline before dispatch.
Both selected takes passed with nonnegative dispatch lateness after that fix.
Earlier takes remain available as historical evidence, not the selected proof.

An intentionally zero-lateness-budget scene failed before its first pane action
with `Application action missed lateness budget: open-workspace`. Its receipt
(`take-2026-12-22T18-31-04-415Z-7a3bc4`) remains failed, with real failure PNG and
WebM retained. The ignored fault-scene input was removed after its bytes were
preserved in the packet. An initially wrong relative fixture path in that test
was rejected before browser work, then corrected to exercise the intended
timing failure. No failed take was promoted to success.

S3 validation from the repository root:

- `node --test apps/product-demos/scripts/test-production-scene.mjs`: 11 tests
  passed for unsupported fields/actions, fixture/asset references, timing/ID
  ranges, capture modes, editorial separation and path/symlink rejection.
- `python3 -m unittest discover -s apps/product-demos/scripts -p test_production_session.py -v`:
  20 tests passed, adding capture-lock exclusion, incomplete-launch refusal,
  derived command-path checks and browser-profile symlink protection to S2's
  checks. Explicit discarded-media hashes are retained separately from original
  capture observations.
- `node --check` on both new execution modules and Python compilation: passed.
- Real CLI captures of both authored scenes and the expected lateness failure:
  passed the stated acceptance conditions. Actual PNGs were inspected; all
  selected media decoded and asset hashes matched.
- Documentation/link/whitespace checks and commit hooks: passed at closeout.

Retirement removed the S3 session's eight Docker resources, native Vite process,
browser profiles, capture temp state, generated credential files and clean pinned
worktree. Both ports closed. Forty-six allowed diagnostic/capture files remain
outside Git with verified digests, including historical failed takes. Exact
inputs, per-invocation runner versions, immutable image references, lock hashes,
source revision, asset references and retirement records remain in the packet.

Device-local appearance and the development Vite seam are the demonstrated
scope. Hosted Scout admission remains intact. Account sync, production bundles,
inference, sidebar project navigation, cross-platform pixel identity and exact
video-frame/action mapping remain unproven. The sidebar's default General
selection remains visible; project association was checked through the API.

**Stop here for S3 evidence review before S4/S5.** Main integration, deployment,
publication and release qualification remain unauthorized.

ADR impact: none to accepted production contracts. ADR-046, ADR-064, ADR-069
and the constitutional heuristic remain governing. Recommended KB follow-through
is the session-ledger ownership/recovery procedure and the distinction between
retained evidence and product authority.
