# G01B completed chat Persona corroboration

**Automated worker and PostgreSQL proof. Real-provider gate open. Release HOLD.**

The dedicated checkout began clean at integrated main
`183c6af9ad0535c0079e50eec848092380291c39`. Its tree
`d13ac784b18e66e0167d826795b16908141ad6ff` equals the green G01A synthetic
merge tree. Alembic extends `f2a6b1c9d704` with `d8f127a9ce60`, the only
source-tree head across 159 revision files.

## What the worker and reader establish

The worker uses the original bounded attempt read. Its model and prompt
resolutions independently match the accepted selection. Before each inference,
the worker checks that the assembled system message survived preparation.
The private observation carries the successful provider attempt ID through the
terminal check. A nullable assistant text column contains only the witness
version and exact request ID. The ordinary account and thread govern access.
A fresh reader recovers the accepted pair and any subject and binding IDs
from that same attempt. The existing atomic writer owns acknowledgement
retries, insert, link and duplicate detection.

On a disposable PostgreSQL 15.19 database, the normal worker used a synthetic
inference port after revision 2 became current. The port received revision
1's instructions, provider, model and sampling. It received one call. The
worker committed an assistant, and a new PgDB instance recovered revision 1
through that result. Replay added zero calls. A mismatched delivery recorded
a durable failure and added zero calls. A separate failing-link trigger
rolled back the inserted assistant. Generic metadata, an unwitnessed success,
a historical NULL and a different or ambiguous request link produced no
corroborated read. PostgreSQL rejected a witness rewrite and a lossy
downgrade. Thread and account deletion keep their existing cascade rules.

Worker controls cover missing or malformed custody, unsupported versions,
mismatched actors, foreign or missing revisions, default, revisionless,
explicit and inherited projections and an altered system message. The rescue
and continuation paths call the same guarded dispatch port. Their provider
transports were not individually qualified by this proof.

Eight existing test fixtures required alignment with the exercised contracts.
The streaming, blank-output, Hosted Room, terminal-integrity and turn-integrity
fixtures now represent historical SQL NULL explicitly. The RAG queue fixture
projects the selection actually captured by its admission stub. The provider-resolution fixture supplies its synthetic
empty tool checkpoint. The native-origin acknowledgement fixture uses the
real shared message builder over a synthetic authored turn and deterministic
inference. Production still refuses an incomplete attempt record.

## Real inference

The environment had no available local inference runtime with a pretrained
model. Model distribution endpoints returned HTTP 403. There is no real
positive request count, negative request count, capture digest or response
for this candidate. The deterministic controls above provide no real inference
qualification.

On a disposable authenticated local install with its API running, its queue
consumer paused, a synthetic account and isolated provider access log, run
the following from the repository root. The environment supplies the normal
service configuration plus the synthetic session in `G01B_ACCOUNT_TOKEN`.
Choose the exact inference POST pattern for the installed provider.

```sh
python -m scripts.proofs.chat_result_persona_corroboration \
  --api "$GUARDIAN_COMMAND_BUS_LOOPBACK_BASE" --model "$LOCAL_LLM_MODEL" \
  --installation "$G01B_INSTALLATION" --provider-log "$G01B_PROVIDER_LOG" \
  --inference-line "$G01B_INFERENCE_POST_REGEX"
```

The driver requests capture consent for each task, reads provider access-log
deltas through synchronous worker completion or refusal, and emits sanitized
request, dispatch and message identities, model, sampling and digests. Only the
driver's CLI and deterministic worker/database controls ran here. Publication
and live-provider qualification remain open.

## Automated precommit validation

From this checkout in the Codexify Python 3.12 environment, the packet's
focused worker, account, identity, selection and Hosted Room group passed
279 tests. The four-file migrated PostgreSQL group passed 18 tests on the
dedicated loopback service. The two historical migration suites passed seven
tests on their dedicated socket. These three groups had zero skips. The
blank-output and Hosted Room compatibility suites passed another 24 tests.
The migration-head claim and qualification-registry unit suites passed
42 tests. The Alembic head, staged whitespace check and new-file lint checks
passed. The final committed registry and complete backend command are checked
separately against the final source candidate.

The first full backend run on the initial merge candidate exposed an incomplete
synthetic attempt in the terminal-integrity suite. After the fixture corrections
above, the terminal-integrity, turn-integrity and deterministic RAG suites
passed all 33 tests. A supplemental preflight of the separate Guardian
completion-semantics suite stopped at its metadata-persistence test because
that fixture supplies a null repository to the durable attempt reader. The
integrated baseline also calls `_sa_session()` on that repository. The fixture
is outside the backend CI command and the requested focused suites.

The PostgreSQL-backed native-origin suite passed all 39 tests, including the
eight producer/worker acknowledgement outcomes. The other CI worker-facing
files that invoke the worker directly passed 221 tests with 39 integration
cases deselected. The separate Guardian-only metadata-persistence failure
also reproduced on the unchanged integrated source tree.

## G01B-Q1 reconciliation on AxisNode, 2026-12-05

The real-provider gate passed on integration candidate
`27e8eaa49a97fcd2a4b6bcb2b2f49c77b3d2607d` (tree
`01fdaf4b8870446ac510a8bbe3b07c35183dce79`). Its first parent is the preserved
implementation `01ccd467c77fab6de5e645f14e27b09b74753b96`, descended from
`183c6af9ad0535c0079e50eec848092380291c39`. Its second parent is fetched
`main` at `4e55f397dd47c0c403ecb6ad747ee3284ba75acc`. AxisNode verified the
bundle with SHA-256
`3eba358e66e2dec433bb49ac1306fa750b186f4106716ff13dbb71f46d0c8115`
and checked both parents in an isolated worktree.

Main added Scout notification and upload parser changes. The generated
qualification registry was the only overlapping file and merge conflict.
Canonical regeneration updated the stale path counts from 98 to 100 for
supported Compose and from 341 to 349 for stock Compose. Existing verdicts,
tested commits, receipts and freshness labels were preserved. The sole
Alembic head is `d8f127a9ce60` extending `f2a6b1c9d704` across 159 revisions.

### Real-provider controls

The disposable `axisnode-g01b-q1` profile used llama.cpp `llama-server`
build 9620 (`57fe1f07c`) on macOS arm64, serving the installed Qwen 2.5 0.5B
Instruct Q4_K_M GGUF as `local-chat`. Model SHA-256
`74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`.
The engine listened on `127.0.0.1:18167` with one slot, a 4096-token
context and its Jinja chat template. Guardian used the OpenAI-compatible
boundary `http://127.0.0.1:18171/v1`, local-only routing and a 64-token
output cap. The gateway's sole upstream was the isolated engine. The
one-process API ran on port 18168. PostgreSQL 17.6 ran on port 18169 and
was upgraded with Alembic. Redis 8.6.1 ran on port 18170 with no background
queue consumer. The proof used a synthetic account, prompts and Lens markers.

| Control | Inference POSTs | Durable outcome |
| --- | ---: | --- |
| Accepted revision 1, then authored and selected revision 2 | 1 | llama.cpp returned HTTP 200 and Guardian linked one assistant (ID 7, 34 response characters) |
| Accepted revision 2, delivered a revision 1 snapshot | 0 | `task.failed`, with no result or execution witness |
| Redelivered the original completed revision 1 task | 0 additional | The assistant ID set stayed `[7]` |

The positive request was `req_3b91a1bb6f0840f180e4effd5646c927`,
task `b1cb9e64-6cd8-4a35-b1a3-fad8cb78da1b`, turn
`ecaf4d60-290f-44e1-a2f2-e8d7616202ee`, dispatch
`attempt_efaee991c0ca49b4a5a09f673ff879b3` (capture index 1). Before the
worker ran, thread 4 pointed to revision 2 of
`g01b-5b53bc4eb9f7420cafdf30193ca7ce31`. Both the consented capture and
the independent gateway observed model `local-chat`, temperature 0.2 and
the revision 1 marker, with SHA-256
`42f33e5bb721baf21748ce72f993c8b39a47c7309209adf2b2738b67d1c1cc8a`.
The revision 2 marker was absent. Revision 2 was authored with temperature
0.8. The captured and arriving JSON had the same canonical SHA-256,
`a04923488f338891fdca9b49b94b47d32ab11e4074ec3cf020545a62d22f9e1f`.
The consent observer and deadline transport serialize JSON separately.
The raw captured SHA-256 was
`947d2154c97bc4838dc9cba404d296566274eda646bfbb0b54131c162e02ec8f`.
The arriving SHA-256 was
`da87f09da5f4e1811c5b81373e1224686061a14d8bce845b5f30997a607b0dcc`.
The gateway forwarded the arriving bytes and logged llama.cpp's 2,950-byte
HTTP 200 response.

The negative request was `req_51d0c63629ba4826bb6778835953bde8`, task
`0bdb2ea2-5be4-46c1-bcf0-3633f049180d`, turn
`e64b433c-3ddd-4c05-a29e-e397c73bd2ac`. The driver checked the independent
request counter through worker return for both mismatch and replay. After
the API, gateway, inference engine and Redis had stopped, a separate
Python process ran the canonical attempt and completed-result readers.
They returned revision 1 and assistant 7, with subject
`effc979d-6722-4fcb-ad32-dd56a335656a` and binding
`ed776ac7-e7f2-48e0-a299-c50758ff84b7`. PostgreSQL still held thread pin 2
and only one assistant.

### Commands and limits

The stock driver's thread creation omits a Project. On this installation,
the thread fell into the installation account's General Project and the
existing capture guard refused completion with HTTP 403. The scratch
adapter invoked the checked-in driver with an explicit Project created by
the synthetic account, authored a revision 2 temperature contrast, and
saved the original queue delivery for replay. It delegated worker calls to
the original worker. The gateway counted inference requests independently
of Guardian's diagnostic capture. Preflight also distinguished the engine's
model file from the `local-chat` API alias.

```sh
q1=/tmp/codexify-g01b-q1.QYxwcGE4
LC_ALL=C initdb -D "$q1/pg" --auth=trust --no-locale --encoding=UTF8
LC_ALL=C pg_ctl -D "$q1/pg" -l "$q1/postgres.log" \
  -o "-h 127.0.0.1 -p 18169 -k $q1/pgsocket" -w start
createdb -h 127.0.0.1 -p 18169 g01b_q1
redis-server --bind 127.0.0.1 --port 18170 --dir "$q1/redis" --daemonize yes \
  --pidfile "$q1/redis.pid" --logfile "$q1/redis.log" --save '' --appendonly no
python -m alembic -c backend/alembic.ini upgrade head
python -m alembic -c backend/alembic.ini current
llama-server -m "$q1_model" --alias local-chat --host 127.0.0.1 --port 18167 \
  --ctx-size 4096 --parallel 1 --jinja
python "$q1/provider_boundary.py"
python -m uvicorn guardian.guardian_api:app --host 127.0.0.1 --port 18168 --workers 1
python "$q1/register.py"
PYTHONPATH="$PWD" LOCAL_BASE_URL=http://127.0.0.1:18171/v1 LOCAL_LLM_MODEL=local-chat \
  python "$q1/qualify.py" --api http://127.0.0.1:18168 --model local-chat \
  --installation axisnode-g01b-q1 --provider-log "$q1/provider-boundary-final.log" \
  --inference-line '^ARRIVAL POST /v1/chat/completions '
redis-cli -h 127.0.0.1 -p 18170 shutdown nosave
PYTHONPATH="$PWD" python "$q1/readback.py"
```

The scratch script SHA-256 digests are
`f3edbdcb842855112b6c68e0cbcffb9b73be061d2c73987c4937f8685146b6eb`
for `qualify.py`, `2117b9a292e77d72ff2c64ef4b9600d1e80cf80fbe992d1412c6f35c313dd394`
for `provider_boundary.py` and
`232bb2b522bd4e2634a6e36fcdf7de449a3687eb4866fb8b8b8743dfce570c1b`
for `readback.py`. The dedicated services were stopped and temporary
secrets removed. The gateway buffered the upstream response, so live
streaming timing is outside this proof. The optional post-completion
embedding issued a nonfatal warning under the offline configuration.
Other providers, rescue and continuation transports, Preview, delegation
and release qualification remain outside this receipt.
ADR-082, ADR-084, ADR-091 and ADR-112 retain
their existing authority. Release remains HOLD.

### Q1 automated regression evidence

The revised packet's focused command passed 279 tests with zero skips on
the reconciled candidate. On AxisNode the four-file migrated PostgreSQL
command passed 18 tests and the two historical migration files passed seven
tests on the dedicated socket. Both PostgreSQL groups had zero skips.
Alembic head and count, the published migration head and registry tests
(42 tests with zero skips), canonical generator check and registry schema
validation all passed on the committed integration candidate.

The full Linux backend command initially found an unhydrated Git LFS
fixture during collection. After hydrating the tracked fixtures, the
suite reached 59% before the operations checkpoint fixture hit a sandbox
read-only error at its required `/var/tmp` path. That test file passed
with scoped write access to `/var/tmp` (21 passed, one skipped).
The backend rerun used this same per-command access and the workflow's
dummy-provider settings. Host permissions and test sources were preserved.

The rerun reached 100% on `27e8eaa49a97fcd2a4b6bcb2b2f49c77b3d2607d`
in the Linux Python 3.12 environment with disposable PostgreSQL and Redis.
The pytest log recorded 11,717 passes, 214 skips, 25 expected failures
and three non-strict unexpected passes, with zero failure or error markers.
Pytest's last-failed cache was empty. The outer command returned status 1.
A shell-only probe showed that this command harness maps both
`set -e; exit 0` and `set -e; exit 7` to 1. A short pytest rerun printed its
inner exit 0 and returned 0 after disabling `errexit` before propagating it.
The full run's inner numeric status was not logged separately. These
counts describe the local test results. Hosted CI has not evaluated this
unpublished branch.

```sh
python -m alembic -c backend/alembic.ini heads
python scripts/qualification/generate_registry.py --check
python scripts/qualification/validate_registry.py
python -m pytest -o addopts='' -v tests/architecture/test_published_migration_head_claim.py \
  tests/qualification/test_qualification_registry.py
python -m pytest -o addopts='' -v \
  tests/workers/test_chat_worker_persona_corroboration.py tests/core/test_chat_persona_attribution.py \
  tests/core/test_chat_account_custody.py tests/core/test_chat_accepted_intent_revision.py \
  tests/identity/test_mixed_principal_boundary.py \
  guardian/tests/routes/test_hosted_room_guest.py::test_sqlite_schema_omits_only_the_postgres_only_check \
  guardian/tests/workers/test_chat_worker_provider_resolution.py \
  tests/workers/test_chat_worker_terminal_authority.py tests/workers/test_chat_worker_queue_deadline.py \
  tests/tasks/test_chat_completion_profile_snapshot.py
python -m pytest -o addopts='' -v \
  tests/db/test_chat_result_persona_corroboration.py tests/db/test_chat_persona_attribution_migration.py \
  tests/db/test_chat_worker_terminal_authority.py \
  tests/db/test_chat_completion_attempt_migration.py::test_assistant_and_attempt_success_link_commit_atomically
python -m pytest -o addopts='' -v tests/migration/test_accepted_chat_source_custody_postgres.py \
  tests/migration/test_accepted_chat_intent_revision_postgres.py
python -m pytest -q --maxfail=1 --disable-warnings tests -m "not integration" -k "not cli"
git diff --check
```
