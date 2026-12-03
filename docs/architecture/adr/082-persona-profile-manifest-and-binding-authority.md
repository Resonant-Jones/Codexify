# ADR-082: Persona Profile Manifest and Binding Authority

**Status:** Accepted

**Date:** 2026-09-04

## Context

Persona Studio has two materially different current seams.

- The frontend maintains a broad browser-local draft for identity, model,
  voice, prompt, tools, skills, permissions, and retrieval configuration.
- Backend Persona Profile persistence currently stores only name, system
  prompt, model provider, model ID, and temperature. Those fields can enter
  the system-profile resolver and can be selected by chat threads.

The first is a client configuration surface; the second is a narrow
runtime-bearing persistence seam. Neither is yet a complete, account-scoped,
versioned Persona Profile manifest system.

Historical C07 artifacts accurately proved a bounded local-preview surface at
the time of their tests. They did not prove backend persistence, broad
configuration enforcement, connector execution, retrieval execution, voice
execution, or durable profile-revision semantics. Later code introduced the
five-field backend seam, so the historical local-only statement must not be
used as current implementation truth.

Without a single contract, a future YAML or JSON profile can accidentally
become a second source of account, Project, connector, or capability
authority. That would conflict with the existing authority boundaries:

- ADR-010 requires capabilities to pass through governed registration and
  runtime binding rather than a parallel permission universe.
- ADR-039 separates product-user access from operator authority.
- ADR-058 assigns authored runtime mask/profile composition to Persona Studio
  and durable identity governance elsewhere.
- ADR-069 keeps implementation evidence, support posture, and release claims
  distinct.
- ADR-071 keeps Connections configuration, authorization, health, and
  server-owned user-scoped credentials separate.
- ADR-081 assigns canonical Project ownership to Project authority, not to
  presentation or imported metadata.

This record establishes the architecture before full manifest persistence,
revision history, environmental binding, or runtime enforcement is added.

## Decision

### Canonical authored object

Codexify defines **PersonaProfileManifest** as the canonical typed
representation of authored Persona Profile configuration intent.

YAML and JSON are serialization formats only. They are not the canonical
object, an authority source, or an executable instruction. Browser
localStorage and a database JSON blob may cache or persist representations,
but neither alone defines the manifest contract or grants authority.

The conceptual attributes below are contract names, not
implementation-language-specific field syntax:

- **apiVersion** — manifest-schema compatibility, for example
  codexify.persona/v1;
- **profile identity** — a stable authored-profile identity that is distinct
  from an account owner, database row, or environment binding;
- **revision** — the immutable identity of one authored configuration
  snapshot;
- **identity and display configuration** — such as display name, description,
  avatar, or presentation choices, without durable-user-identity ownership;
- **prompt configuration**;
- **requested model configuration**;
- **requested voice configuration**;
- **requested capability references** — including tools, skills, and
  permission-shaped requests;
- **requested retrieval policy and source references**; and
- **non-secret connector intents or logical connection aliases** where an
  authored profile needs to name a desired connection.

The manifest records what an author asks a persona to be configured to use.
It does not record what any account, Project, participant, connection, or
runtime is authorized to grant.

### Schema compatibility and authored revision are separate

**apiVersion** and **revision** solve different problems and must never be
overloaded into one version field.

| Concept | Meaning | Required property |
| --- | --- | --- |
| apiVersion | The compatibility version of the manifest schema. | It determines how a manifest is parsed and validated. |
| revision | The identity of one authored Persona Profile configuration snapshot. | It identifies immutable historical configuration. |

A profile may have a stable profile identity across several revisions. A
revision may be represented by a monotonic sequence, an opaque immutable
identifier, or both, but a mutable integer that merely points at current state
is not enough to reproduce historical runtime configuration.

If a future thread binds a profile revision, it must bind an immutable
snapshot identified by that revision. Actual revision-history persistence and
thread-to-revision binding are deferred implementation work.

### Server-owned binding envelope

Codexify defines **PersonaProfileBinding** as the separate, server-owned
profile-to-environment binding envelope for a manifest or manifest revision.

It records server-derived or server-validated mappings and policy decisions
after the owning systems resolve them. It is authoritative for a profile's
binding state, but it does not supersede the canonical authorities for account
identity, Project ownership or access, participant relationships, Connections
authorization or credentials, capability grants, or runtime availability.

A binding may carry:

- a server-derived owning-account reference;
- server-validated permitted Project scope references;
- server-validated participant or contact policy references;
- profile activation state;
- non-secret connection or connector resolution mappings returned by the
  Connections control plane;
- environment-specific reference mappings; and
- the account, Project, and profile scope inputs needed by existing authority
  resolvers.

The binding is not a portable persona identity. It is server-owned state that
is created, validated, changed, and audited through the relevant canonical
control planes; those systems remain authoritative for the underlying values.

An imported YAML or JSON manifest must never self-assign:

- account ownership;
- Project access or Project ownership;
- participant or user access;
- connector credentials or credential scopes; or
- runtime execution permission.

An import may offer non-secret logical references as authored intent. The
server must validate, remap, approve, or reject those references against the
receiving account and environment. An imported profile identity must not
collide with or overwrite a server-owned binding merely because its text uses
the same identifier.

### References are not secrets

PersonaProfileManifest may contain stable logical references, such as a
requested connection alias or a requested retrieval source reference. It must
not contain:

- OAuth tokens;
- API keys;
- passwords;
- raw provider credentials;
- session credentials; or
- connection secrets.

Connections and server-side persistence remain the sole credential authority.
Serialization, import, export, diagnostics, and effective-configuration
inspection must preserve that boundary.

### Requested, available, denied, and effective configuration

Persona Studio and future profile APIs must distinguish four states rather
than treating a saved request as a runtime grant.

| State | Meaning |
| --- | --- |
| requested configuration | Authored intent in PersonaProfileManifest. |
| available configuration | Resources, references, catalogs, or capability inputs present in the receiving environment. Presence is not authorization or health. |
| denied configuration | A requested value rejected because it is invalid, missing, outside scope, unsupported, or disallowed by policy. |
| effective configuration | The subset that may actually reach a runtime after authority and applicable runtime/support policy are resolved. |

For capabilities, Persona Studio must not create a parallel authorization
resolver. It uses the existing effective capability resolver as its
capability-authority input:

    effective capabilities =
      profile requested ceiling
      ∩ resolved capability snapshot(account, project, profile)
      ∩ applicable runtime/support policy

The existing resolver's internal precedence remains:

    profile > project > account

ADR-082 neither duplicates nor silently changes that precedence. The
manifest's requested capability ceiling is an authored limit or request; it is
not a grant. A future effective-configuration view may report requested,
available, denied, and effective values, but it remains observational until a
separately authorized runtime-integration task exists.

### Connections and connector resolution

A manifest may request a logical Connection by alias or non-secret reference.
The Connections subsystem decides whether the corresponding connection:

1. exists;
2. belongs to the current account;
3. is configured;
4. is authorized; and
5. is healthy enough for a particular use.

Persona Studio does not own any of those decisions. Configuration presence
does not imply authorization, and authorization does not imply runtime health.
Logical connector references must be resolved through server-owned
Connection/control-plane authority, never through client-provided credentials
or an imported manifest.

### Project and participant scope

Project IDs, Project access, and participant or user policy are environmental
bindings, not portable persona identity.

Persona Studio may eventually provide an interface for requesting or editing
those bindings. The backend must validate every request against canonical
account, Project, and relationship authority. In particular, imported profile
text must not create a second Project-ownership or participant-authorization
surface. Project ownership remains governed by ADR-081 and its canonical
Project authority.

### Persona and identity sovereignty

This decision preserves the following boundary:

- Persona Studio owns authored runtime mask and profile composition.
- Persona Studio does not own durable user identity.
- Editing, validating, saving, importing, or exporting a profile does not
  write memory or infer durable user traits.
- A persona may consume authorized identity or context at runtime, but it
  does not own that identity or context.
- Profile import and export do not mutate durable identity.

ADR-058 remains Proposed. ADR-082 aligns with its ownership boundary and does
not accept, modify, or supersede it.

### Saving is not execution

Saving or validating a Persona Profile must not itself:

- create chat messages;
- invoke a model;
- execute a tool or capability;
- perform retrieval;
- invoke a connector;
- mutate memory;
- change provider health; or
- grant new authority.

Provider/model selection is requested configuration, not proof of provider
availability. A resolved Connection is not a connector invocation. An
effective-configuration inspection is observation, not a task acceptance or
runtime execution event.

### Compatibility with the current five-field resolver seam

The current runtime-bearing persisted projection is limited to:

1. name;
2. system prompt;
3. model provider;
4. model ID; and
5. temperature.

A future full-manifest persistence implementation may project these values
from PersonaProfileManifest through the existing system-profile resolver.
Broader manifest fields remain non-executing until each has an individually
implemented and proven enforcement seam. This decision does not require a
wholesale resolver rewrite.

## Current-truth boundary

This ADR is architecture doctrine, not a claim that the target model is
implemented.

| Current condition | Evidence posture |
| --- | --- |
| Browser-local Studio drafts carry broad profile configuration. | Code path |
| Backend profiles persist the five runtime-bearing fields and can be resolved for selected chat profiles. | Code path |
| Current backend Persona Profile persistence is not account-scoped. | Code path |
| Effective capability resolution already accepts account, Project, and profile scope with profile > Project > account precedence. | Code path |
| Connections separates configuration, authorization, health, and credential ownership. | Documented accepted contract |
| C07's bounded local-preview proof was test-proven at the historical time of its closeout. | Historical test proof |

The following remain unimplemented or unproven:

- full durable PersonaProfileManifest persistence;
- server-owned PersonaProfileBinding persistence;
- account-scoped Persona Profile APIs;
- immutable profile revision history;
- thread-to-profile-revision binding;
- an effective-configuration endpoint or resolver that reports requested,
  available, denied, and effective values;
- capability, retrieval, connector, or voice execution controlled by broad
  Studio settings; and
- provider inventory or runtime-health validation caused by profile selection.

No supported-profile configuration, release posture, Beta classification, or
claim in 00-current-state.md changes because of this ADR.

## Consequences

### Positive

- Persona profiles can become portable without exporting environmental
  authority or credentials.
- Future persistence has one authored object to validate rather than several
  competing local-storage, YAML, and database representations.
- Capability, Project, connection, participant, and identity authority remain
  in their existing owning systems.
- Historic runtime configuration can be reproducible once immutable revisions
  and thread bindings are implemented.
- The current five-field runtime seam remains a narrow, compatible migration
  path.

### Constraints and deferred implementation

Separate implementation tasks must define and prove, at minimum:

1. typed manifest validation, serialization, import, and export;
2. immutable revision storage and revision-aware thread binding;
3. server-owned binding persistence, account scoping, and environmental
   reference resolution;
4. requested/available/denied/effective configuration inspection;
5. individual enforcement seams for capabilities, retrieval, connectors, and
   voice; and
6. any release-posture change under ADR-069 and 00-current-state.md.

No such implementation, migration, route change, runtime behavior, or
supported-surface change is authorized by this ADR alone.

## Invariants

- No portable manifest may self-grant authority.
- No imported manifest may choose its authoritative owner account.
- Credentials remain server-owned.
- Project ownership remains governed by canonical Project authority.
- Existing capability-resolver precedence is not duplicated or changed.
- Persona configuration remains distinct from durable identity.
- Saving configuration is not runtime execution.
- Provider/model selection is not provider availability.
- Connection configuration is not authorization.
- Authorization is not health.
- Historical C07 evidence remains historical evidence.
- No Beta or release claim is widened.

## Governing and related records

- [ADR-010: Self-Extending Agent Plugin System](./010-self-extending-agent-plugin-system.md)
- [ADR-039: Operator / User Access Boundary](./039-operator-user-access-boundary.md)
- [ADR-058: Imprint UI Deprecation and Identity Ownership](./058-imprint-ui-deprecation-and-identity-ownership.md)
- [ADR-069: Codexify Beta Runtime Support Boundary](./069-codexify-beta-runtime-support-boundary.md)
- [ADR-071: Connections Control Plane Boundary](./071-connections-control-plane-boundary.md)
- [ADR-081: Project Ownership Authority](./081-project-ownership-authority.md)
- [Persona Studio Spec](../persona-studio-spec.md)
- [00 Current State](../00-current-state.md)

## Notes

ADR-082 establishes one ownership model before implementation creates a
second. Persona Studio may author the mask; it may not quietly inherit the
keys to the kingdom.

## Accepted extension — model intent for canonical Lenses

**2026-12-02 · Accepted by the operator for isolated implementation and verification.** This extension
applies to account-owned Persona Profiles selected as Lenses. The accepted
decision above and the release HOLD stand. The proposal at `49490469397f` used
`ed33f01d89d8` as its source baseline.

### What the author chooses

| Model intent | Contribution from the selected immutable revision |
| --- | --- |
| `INHERIT` | Contribute the authored character prompt. Supply no provider, model, temperature, or other inference override. Independently selected conversation and turn settings follow ordinary runtime precedence. |
| `EXPLICIT` | Contribute the character prompt and the authored model configuration through the existing per-field resolution path. Existing provider authorization, inventory, availability, and fallback rules govern dispatch. |

Both modes preserve Guardian's role and the existing treatment of all other
manifest fields. Model intent grants no provider, tool, memory, or retrieval
authority. A new character-only Lens created in My Guardian starts in
`INHERIT`. Lens Editor exposes the choice explicitly. Editing a character
prompt in either surface preserves the selected revision's model intent and
unrelated configuration, including when the authored values match defaults.

### Manifest, API, and database compatibility

The v1 validator requires a nonempty provider and model plus a temperature in
range. Before this extension, the current-row SQL projection and API response also
required these values. The browser substituted zero for a missing temperature
and restore read the tuple directly from the manifest. All readers therefore
need the versioned contract before a deployment enables v2 writes.

| Manifest version | Write and read contract |
| --- | --- |
| `codexify.persona/v1` | Continue reading and round-tripping the original schema. Every existing revision has its historical explicit-model behavior by definition of v1. Preserve its serialized manifest, identity, revision, and ownership. |
| `codexify.persona/v2` with `model.intent = INHERIT` | The complete model object is `{"intent":"INHERIT"}`. Reject additional model properties, including nulls. In particular there is no dormant provider, model, temperature, topK, topP, or maxTokens. |
| `codexify.persona/v2` with `model.intent = EXPLICIT` | Require the discriminator and the existing provider, model, and temperature fields with their v1 validation. Preserve the existing optional sampling fields and their current execution semantics. |

Dispatch validation by `apiVersion` and, for v2, by the required discriminator.
Reject unknown versions, missing or unknown v2 intent, mixed shapes, and
client-assigned revision numbers before writing. Never infer intent from a
model name, default value, missing field, SQL null, or environment.

Keep one account-bound save transaction. Append an immutable revision, update
the current pointer, and project from that revision. Use one forward migration
to make `persona_profiles.model_provider`, `model_id`, and `temperature`
nullable with an all-null-or-all-present check and the existing temperature
range check. Project three SQL nulls for INHERIT and the authored tuple for
explicit v1/v2. Preserve existing rows in place. The projection is rebuildable
from the manifest. List and detail responses may omit the three legacy summary
fields for INHERIT under the existing response serializer. The canonical
manifest always identifies the mode, including on reload.

An intent change requires a deliberate v2 manifest write and a new,
server-assigned revision. Bind a v2 update to the editor's last acknowledged
base revision with an `expected_revision` precondition on the update envelope.
Check under the same profile lock and return conflict on a stale base. Treat
an unchanged save at the current base as a no-op. After an uncertain response,
read back before retrying. Keep v1 creation and edits usable on v1 profiles,
including legacy five-field clients. A character-only edit to v1 keeps v1.
Reject legacy updates or v1 replacement manifests against a v2 current
revision before writing. A character editor or draft import must never turn
field edits, template defaults, or a stale local copy into a mode change.

### Conversation selection and execution

Saving a revision leaves every conversation pin and accepted task intact.
Only the existing governed, ownership-checked selection action pins a new
revision. Its durable receipt and owned-thread readback identify the selection.
The switch writes the profile ID and revision and leaves `thread_config`
alone. Resolve the account-owned revision identified by the accepted task's
existing selection snapshot, including after a later edit or switch. Preserve
the existing semantics for legacy tasks without a snapshot and for revisionless
catalog or flow selections. An unavailable canonical pin fails closed.

For INHERIT, build the Lens contribution fresh from that revision with absent
inference overrides. Never merge the previous Lens's overrides, copy them into
a turn or thread configuration, or erase independently selected settings that
happen to have the same values. Apply this rule at acceptance, execution,
retry, and reload. The test oracle is the ordinary routing and sampling result
for identical independent inputs with no Lens inference contribution. Today a
nonempty `thread_config` takes precedence over conflicting request settings.
Without it, the requested model and ordinary runtime defaults take their
existing paths. Keep that precedence in both modes.

Catalog, selection readback, and the chat UI must represent an inherited Lens
as supplying no model override. In particular the current local/cloud display
default cannot label an inherited Lens as a cloud selection. A provider name in
an outbound request describes execution. It does not establish which input
selected it.

### Account export, restore, and rollback

Keep the `account-export.v3` envelope and existing ownership and integrity
checks. Export each immutable revision with its original manifest version and
content. Restore validates every embedded manifest, owner binding, current
pointer, and historical thread pin before writing, then rebuilds the current
SQL tuple from the revision named by the archive. Share the projection rule
with ordinary saves. Preserve mixed v1/v2 history, including an explicit pin
to an older revision. An unsupported version, malformed mode, foreign binding,
or conflicting immutable revision must fail without partial restoration.

Upgrade readers before enabling v2 writes, including restore tooling, the API,
every completion worker, and both editors. Verify the actual database head and
reader versions on the candidate. Older readers may reject a list or archive
containing v2. Before the first v2 write, verify a paired application/schema
rollback in isolation. Once **any** v2 revision exists, even if it is only in
history, refuse downgrade to the v1-only schema/readers. Recovery keeps the
expanded schema and a v2-capable reader/worker set, with new v2 writes
suspended. Rehearse reading, executing pinned work, and exporting after that
rollback. Keep history intact throughout.

### Authorized implementation scope

Paths are repository-relative. Inside each row, filenames are relative to
the directory in the first column. The operator approved this write boundary on
2026-12-02. Historical migrations and evidence stay intact.

| Directory | Files | Purpose |
| --- | --- | --- |
| `guardian/cognition/system_profiles/` | `manifest.py`, `store.py`, `resolver.py` | Validate v1/v2, share the projection rule, persist revisions, and resolve owned catalog entries and pins. |
| `guardian/db/` | `models.py`, **new** `migrations/versions/4f89a1c72e6d_allow_inherited_lens_model_projection.py` | Match ORM and SQL nullability and constraints. Attach one migration to the verified integration head and guard downgrade. |
| `guardian/routes/` | `persona_profiles.py`, `chat.py` | Support versioned writes, the base-revision check, and truthful response metadata. Keep the existing selection and completion entry points. |
| `guardian/core/` | `chat_completion_service.py` | Limit changes to consuming optional Lens contributions at the existing worker boundary if required by the execution tests. |
| `guardian/services/` | `account_export.py`, `account_restore.py` | Validate and round-trip mixed versions and rebuild the current projection. |
| `frontend/src/features/personaStudio/` | `personaStudioApi.ts`, `personaStudioStore.ts`, `PersonaStudioPage.tsx`, `PersonaPreviewPanel.tsx`, `lib/personaStudioConfigurator.ts` | Update the shared decoder, draft, save, import, controls, and previews. Require a deliberate mode selection before editing inference overrides. |
| `frontend/src/features/` | `settings/components/MyGuardianPanel.tsx`, `chat/GuardianChat.tsx` | Create character-only Lenses through the shared store and represent inherited selections accurately. |
| `docs/architecture/` | `persona-studio.md`, `identity-precedence-contract.md`, `user-facing-settings-catalog.md`, `00-current-state.md` | Document implemented behavior after proof. Limit the current-state edit to the mechanically checked migration head and count. |
| `docs/qualification/` | `registry.json` | Regenerate only if the canonical generator reports drift. Preserve evidence and verdicts. |

| Test directory | Files in the authorized test-edit boundary |
| --- | --- |
| `tests/migration/` | **new** `test_inherited_lens_model_projection.py` |
| `guardian/tests/` | `test_persona_profiles.py`, `test_persona_profile_runtime.py` |
| `tests/cognition/` | `test_system_profile_resolver.py` |
| `tests/routes/` | `test_chat_profile_state.py`, `test_chat_complete_thread_config_precedence.py` |
| `tests/core/` | `test_chat_completion_service_model_selection_trace.py`, `test_chat_completion_service_identity_wiring.py` |
| `tests/tasks/` | `test_chat_completion_profile_snapshot.py` |
| `tests/services/` | `test_account_export_persona_profiles.py` |
| `frontend/src/features/personaStudio/__tests__/` | `personaStudioApi.test.ts`, `personaStudioApiMock.ts`, `personaStudioStore.persistence.test.tsx`, `PersonaStudioPage.persistence.test.tsx`, `personaStudioConfigurator.test.ts` |
| `frontend/src/features/settings/components/__tests__/` | `MyGuardianPanel.test.tsx` |
| `frontend/src/features/chat/__tests__/` | `GuardianChat.test.tsx`, `GuardianChat.thread-config.test.tsx` |

Exercise the existing PostgreSQL command receipts, task enqueue, migration
head, and archive round-trip suites as additional read-only regression checks.
Keep the queue wire contract, provider adapters, Guardian prompt renderer,
command authority, and account defaults outside the write boundary.

### Verification matrix and qualification gates

| Case | Required observation |
| --- | --- |
| INHERIT with an explicit turn model | With no competing thread config, an authorized turn selection reaches the provider with the exact canonical character prompt and Guardian role. With a conflicting saved thread config, reproduce ordinary thread precedence. Check the source of the model and temperature as well as their values. |
| INHERIT without an explicit turn model | Run with an independently saved conversation model, with partial thread config, and with no thread config. Compare each dispatch and sampling choice with its ordinary control. The Lens contributes no inference fields. |
| EXPLICIT followed by INHERIT | Use distinguishable model and temperature values. Confirm A's existing behavior, then select B through the governed action. Verify receipt, pin, unchanged independent thread settings, cleared Lens overrides, and B's prompt at dispatch. Repeat after reload/worker restart and retry the same selection attempt. Include an independent value equal to A's to catch destructive clearing. |
| Character-only edits and deliberate mode changes | Save edits to v1, v2 EXPLICIT, and v2 INHERIT from both editors. Read back the exact prompt, acknowledged revision, mode, and unrelated authored fields. A deliberate mode change produces one new revision. Exercise no-op, stale concurrent writer, incompatible legacy writer, and unauthorized account cases. |
| Historical revisions and accepted tasks | Pin A, accept work, then edit or switch before execution. Exercise both mode directions and an original v1 revision. The worker executes the accepted ID/revision and its character/model behavior. The thread changes only on explicit selection. Unavailable pins and denied providers follow existing policy. |
| Export and restore | Restore an owned mixed-version archive on PostgreSQL, including an INHERIT current revision and a thread pinned to an older EXPLICIT revision, then reverse the modes. Compare revisions, manifests, SQL tuples, bindings, pins, and re-export. Repeating restore preserves history. Tampered, incompatible, and foreign records fail before writes. |
| Upgrade and recovery | Upgrade a populated v1 database, compare pre/post historical records, reject partial SQL tuples, and exercise both rollback points. Verify an old reader fails closed on a v2 archive. |

The operator authorized implementation and isolated verification. AIR qualification requires
separate deployment approval, normal authentication as the standard AIR bot
account, and a fresh bot-owned conversation. Use authorized DeepSeek and the
existing opt-in provider capture. Record the requested settings, canonical
revision, receipt and thread pin, accepted task, actual provider/model and
sampling, and verification of both the Guardian role and exact synthetic prompt.
Correlate one provider turn to exactly one persisted assistant reply and reload
the thread. Keep raw private content out of diagnostics. AIR deployment is
blocked and release qualification remains HOLD.

### Isolated verification on 2026-12-02

The authenticated API, queue, completion worker, PostgreSQL database and browser
used disposable account state. The opt-in capture recorded the request delivered
to local Whoosh'd/MLX Gemma `gemma-4-12B-it-qat-4bit`. Each comparison below
used the same independent inputs in an ordinary conversation and in a second
conversation pinned to `inherit-02cadbe1c` revision 1. Both sides dispatched to
the same local model with provider-default temperature 0.7. The worker had no
Lens provider, model or temperature override on the INHERIT side.

| Independent configuration | Effective provider source | Effective model source | Control / INHERIT thread | Persisted assistant IDs |
| --- | --- | --- | --- | --- |
| Empty thread, explicit local turn model | Turn | Turn | 25 / 26 | 57 / 58 |
| Empty thread, no requested model | Ordinary accepted provider | Runtime default | 27 / 28 | 59 / 60 |
| Saved conversation provider and model | Thread | Thread | 29 / 30 | 61 / 62 |
| Partial thread, reasoning mode only | Runtime default | Runtime default | 31 / 32 | 63 / 64 |
| Saved local configuration, conflicting turn provider | Thread | Thread | 33 / 34 | 65 / 66 |

New conversations already carried model settings. Empty and partial configurations
were seeded on fresh synthetic threads to cover those historical states. A trial
with an unavailable turn model was rejected on both sides. Only one local model
was advertised. The conflicting provider case therefore used the same advertised
model ID.

For thread 26, the owned selection receipt was `run_548020703d6a4f8c`.
Accepted task `16be2e49-c049-42b2-96e4-ad485c026dec` retained revision 1.
The complete outbound system message contained the revised Guardian role and
the canonical multiline character text, including its blank line, indentation,
internal trailing spaces and Cyrillic. The canonical character SHA-256 was
`ace6bb9cc5b2d49d162e6fa4ab72531c4bdd109e3b24929f3d9ba2588fa01255`.
The captured request SHA-256 was
`e4a883e0d4e101ca24f962795265e5f9be2362d1486b74dd6e40cdf4acdf6b40`.
A second message read returned exactly one assistant reply, ID 58.

Two additional turns were accepted before reselection and dispatched while new
v2 revision writes were suspended. Thread 35 executed EXPLICIT revision 1 at
0.23, and thread 36 executed INHERIT revision 1 at 0.7. The independently saved
model equaled the first Lens's model and survived both switches. Authoring
EXPLICIT revision 2 at 0.81 after acceptance left both queued snapshots intact.
Each turn produced one assistant reply, IDs 67 and 68 respectively.

My Guardian and Lens Editor each saved and reloaded a character edit on an
original v1 Lens, a v2 EXPLICIT Lens, and a v2 INHERIT Lens in Chrome. Each of
the six acknowledgements matched an independent canonical GET, including the
unchanged model object and unrelated fields. Creating through My Guardian
produced only `{"intent":"INHERIT"}` in the canonical model.

PostgreSQL upgraded from `d7a4e912c6b0` to the single head `4f89a1c72e6d`
(157 revision files). Before the first v2 write, the previous application
reader recovered the identical v1 manifest on the expanded and rolled-back
schemas. PostgreSQL rejected partial tuples and refused a downgrade with v2
history behind a fully concrete current projection. With v2 writes suspended,
the matched readers recovered an older pin, completed accepted work and
exported the account. Mixed-history restores in both mode orders preserved
ownership, revisions and pins on re-export. The v1-only restore binary rejected
a mixed archive that the v2 archive reader validated.

A separate rehearsal used one conversation (38), three successive workers and a
v1 Lens with an authored model ID different from the thread's selected Gemma ID.
Each deliberate selection produced a completed, owner-bound receipt. Retrying
the same attempt returned that receipt. The worker executed the accepted pin
even when selection advanced before dispatch. Independent thread configuration
and the effective provider/model were identical across all three turns.
Only the two explicit revisions contributed sampling. Readback after each
completion found exactly one additional assistant message.

| Accepted Lens and revision | Selection receipt | Accepted task | Outbound temperature | Persisted assistant |
| --- | --- | --- | --- | --- |
| `v1-prior-4101eb99` r1 | `run_385da457497d4bdb` | `e8a7dc09-a36d-4e78-af09-0b7c297bbb7f` | 0.23 | 73 |
| `v2-character-4101eb99` r1 | `run_1c6a7e47ef8445a3` | `fccddd83-d017-482e-bfb7-735f1a615b02` | 0.7 | 75 |
| `v2-character-4101eb99` r2 | `run_eddddcfb03db447b` | `f3d39cd5-9824-48d1-9289-4b4105c0d448` | 0.81 | 77 |

The revision-1 INHERIT request SHA-256 was
`5ea764d4045dcf0db05ad0cb43c9e4dd749728a361e2cdf5cdd836e2e9d6320c`. Its complete system
message contained the revised Guardian role and the exact canonical multiline
character. The earlier v1 revision contributed its historical prompt and
sampling even though the thread had already selected the later Lens. A
PostgreSQL race between two writers at the same base also produced exactly one
new revision and one stale-write conflict.

The focused frontend run passed 88 tests. The full frontend rerun passed
2,692 application tests and 84 extension tests, with one application test
skipped. An earlier full run during concurrent provider work reported five
failures. The requested backend groups returned 6 passed / 1 failed and
123 passed / 1 failed. Both failures reproduced on the proposal baseline:
the legacy completion fake lacks `_sa_session`, and the historical adapter
test queries `openai_import_source_id` before that column exists. The separate
PostgreSQL receipt, enqueue and archive regression run passed all 66 tests.
Frontend typecheck reproduced the same 115 baseline diagnostics, matching
file, diagnostic code and message after ignoring line and column offsets.

**Implementation status.** The seven cases above have isolated implementation
evidence. The local capture establishes payload delivery and assistant
persistence. Live AIR qualification still requires separate operator approval
and an authenticated standard-bot DeepSeek turn. Release qualification is HOLD.
