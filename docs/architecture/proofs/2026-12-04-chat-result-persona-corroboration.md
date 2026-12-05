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
