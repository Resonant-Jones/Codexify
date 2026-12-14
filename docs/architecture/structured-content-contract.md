# Native structured content contract

CX-STRUCTURED-CONTENT-01 · Architecture-impact · Architecture contract and implementation readiness

A user can select external pages and databases to keep as native Codexify documents. The first milestone is an account-owned snapshot that Guardian can reopen after the source disconnects. A record can open as a page, a link can survive a rename, and a restored table must retain the types behind its displayed values.

The ownership, Connections, retrieval and portability rules below have evidence class `documented-contract`. The representation, import protocol, fidelity targets and milestone proofs are `working-theory` until implemented and exercised. The first adapter target is Notion. The contract grants no milestone execution or release activation. [Current release gate](./00-current-state.md)

## Existing authorities and evidence

The architecture and ADR indexes identify separate owners for storage, Connections, Library, recall and portability. No existing contract in this tree defines a native ordered document body with typed records and offline snapshot semantics. The Document Lifecycle Graph describes repository documentation. The Memory Graph Notion schema describes an outbound inspection format. The draft ingestion and indexing spec describes a source-backed indexing pipeline. Each has a different subject. [Architecture index](./README.md) · [ADR index](./adr/adr-index.md) · [DLG contract](./document-lifecycle-graph-contract.md) · [Memory Graph export](./memory-graph-notion-schema.md) · [Ingestion spec](../specs/codexify-ingestion-and-indexing-spec.md)

The following inventory uses repository-relative paths. `proven-code-path` means the named implementation was inspected. It establishes neither live operation nor qualification of the proposed import.

| Seam and evidence class | Reusable capability | Limit relevant to this contract |
| --- | --- | --- |
| Knowledge Connection · `proven-code-path` · `guardian/guardian_api.py`, `guardian/connections/notion/router.py`, `guardian/connections/notion/credentials.py`, `guardian/connections/notion/service.py` | Profile/flag-controlled setup and operation routers, account-scoped credentials, page selection by external ID, paginated search, bounded child traversal and source metadata. | Search filters to pages. Page read joins block text and reports truncation at depth, block, request or character limits. It drops formatting, and does not query table schemas or records. Its response cannot seed a faithful snapshot. Existing bounded-read fixtures live in `tests/connections/test_notion_read_bounds.py`. |
| Document identity and placement · `proven-code-path` · `guardian/db/models.py`, `guardian/routes/documents.py`, `guardian/routes/media.py` | `UploadedDocument.id` identifies a document independently of `asset_id`. It carries an account, placement, storage reference, parsed text and embedding state. `ProjectDocumentLink` and `ThreadDocument` express existing memberships. The artifact listing and detail responses project documents. | The document row lacks an ordered typed body, nested document references and an external object key. Project links distinguish uploaded/generated storage families. Import origin must be explicit even when the stored family is uploaded. |
| Assets · `proven-code-path` · `guardian/db/models.py`, `guardian/core/storage.py`, `guardian/routes/media.py` | `MediaAsset` carries identity, Project, content hash, storage locator, provenance including imported origin, and import lineage. Storage providers hold bytes. | One document asset pointer cannot describe every inline occurrence. Content deduplication cannot decide whether two source pages are the same document. The asset job FK targets OpenAI account imports. |
| Other content models · `proven-code-path` · `guardian/db/models.py`, `guardian/routes/documents.py`, `guardian/core/saved_widget_store.py` | Generated documents store content, format and model. Notes save a text/Markdown snapshot. Saved widgets have independent identity and revisions. | Treating an import as generation would fabricate generation metadata. A widget has its own promotion and execution contract. Legacy `RawDocument` payloads depend on connector configuration by cascading FK and are omitted from account export. |
| Rendering and editing · `proven-code-path` · `frontend/src/features/workspace/WorkspaceViewer.tsx`, `frontend/src/features/chat/components/generativeUi/nativeRegistry.tsx`, `frontend/src/components/editor/CollaborativeNote.tsx`, `frontend/src/components/library/SavedWidgets.tsx` | The viewer previews Markdown/GFM, text, images and PDFs. The native artifact renderer has a table. The note editor autosaves text. Saved-widget controls select and save revisions. | The artifact table caps columns and rows and stringifies scalar cells. Neither its props nor note autosave can round-trip a typed record page. Widget revision controls apply to eligible chat artifacts. |
| Workspace discovery · `proven-code-path` · `frontend/src/components/library/LibraryView.tsx`, `frontend/src/components/library/libraryResourceProjection.ts`, `frontend/src/components/documents/documentScopeProjection.ts` | Library projects authoritative resource families into type, origin and scoped coverage. | A listing, filename, selected filter or UI navigation path supplies no ownership or source identity. |
| Ingestion and recall · `proven-code-path` · `guardian/routes/media.py`, `guardian/queue/document_embed_queue.py`, `guardian/workers/document_embed_worker.py`, `guardian/services/document_chunking.py`, `guardian/context/retrieval_router_policy.py`, `guardian/context/broker.py` | Document upload, embedding work and readiness, chunk metadata, request policy and scoped document selection already have owners. | Parsed text and chunks lose structure. A stored page, an embedding job and evidence injected into a conversation are distinct outcomes. |
| Portability and recovery · `proven-code-path` · `guardian/services/account_export.py`, `guardian/services/account_restore.py`, `guardian/core/pgdb.py`, `guardian/workers/account_import_worker.py` | Versioned account manifests enumerate document, media and membership families. Resolvable blobs can be bundled. An account-import worker demonstrates durable checkpoints and replay after interruption. | Restore reports metadata-only recovery and no blob write-back. The worker's jobs and checkpoints describe OpenAI account imports. Neither path proves structured snapshot recovery. |

## ADR impact and Guardian authority

**Disposition — aligned with existing ADRs after explicit architecture review of this design.** ADR-075 expressly allows a separately governed future persistence path with external provenance. Here the user requests a local copy and Guardian admits it through the document boundary. Search and read retain their bounded Knowledge semantics. The design requires no new or superseding ADR for this contract. A proposal to make a read persist implicitly, permit provider writes, or give another component ownership would require a separate decision before implementation. [ADR-071](./adr/071-connections-control-plane-boundary.md) · [ADR-075](./adr/075-connections-knowledge-category-and-content-capabilities.md) · [Connections control plane](./connections-control-plane.md)

| Question | Binding answer |
| --- | --- |
| Who authorizes acquisition? | An authenticated account explicitly selects a source, roots, descendant scope and an eligible destination Project. Guardian checks account, Project, route posture and live Connection authority at admission and before further remote reads. Each asynchronous write must still match the admitted owner and destination. Agent-invocable operations use the existing Guardian/Command Bus boundary. Connection availability confers no import grant. [ADR-024](./adr/024-context-command-active-connector-semantics.md) · [ADR-092](./adr/092-credential-purpose-and-mixed-principal-authentication-boundary.md) |
| What becomes durable? | Guardian owns document writes, provenance, reference validation, asset access, deletion and recovery. The document's account owns the copy. Project authority derives from `projects.user_id`. Membership uses existing Project/document associations. Source authors, source sharing, nesting, record membership and linked IDs grant no access. Project lifecycle follows its existing archive/delete rules. [ADR-005](./adr/005-runtime-mode-and-account-boundary-invariants.md) · [ADR-076](./adr/076-archive-before-delete-and-built-in-project-roles.md) · [ADR-081](./adr/081-project-ownership-authority.md) |
| What is evidence only? | Provider values, source permissions, user-supplied locators, code, rich text, formulas and opaque definitions are untrusted data. Render safe text or validated native elements. No provider scripts, tool calls, automatic network loads, permission grants, graph writes, identity facts or persona-memory writes follow from content. Clients receive authenticated Guardian projections and authorized asset handles. Credentials stay in Guardian custody. [Constitutional heuristic](./codexify-constitutional-heuristic.md) · [ADR-084](./adr/084-unified-account-owned-memory-store.md) |
| Who determines use and completion? | Guardian applies request scope and readiness to retrieval, and enforces account export/restore. Durable readback and a coverage report establish what was imported. A provider response, queued job or index entry establishes only its own stage. Release qualification stays with the current-state gate. [ADR-004](./adr/004-retrieval-policy-as-control-plane.md) · [ADR-089](./adr/089-open-ended-project-knowledge-and-bounded-document-recall.md) · [ADR-069](./adr/069-codexify-beta-runtime-support-boundary.md) |

## Native representation

Use one existing document identity per addressable page, database or record page. Extend the uploaded-document family with a versioned, validated structured body stored as document bytes through the existing document/asset storage boundary. Attach a document-keyed source mapping and import receipt to that identity. The body is canonical for content and its outbound references, the document row for identity and ownership, and the asset store for referenced bytes. Lists of backlinks, trees, search text and rendered tables are projections. Legacy documents without a structured body continue through their existing readers. [Data and storage](./data-and-storage.md)

| Component | Smallest additional invariant |
| --- | --- |
| Page body | A version and document kind discriminate the body. Children are ordered sequences. Each block has a stable key within the document, a kind, attributes and ordered children or inline runs. Preserve nesting, heading level, list kind and numbering where supplied, checkbox state, toggle children, callout icon and code language and exact whitespace. Persist run text with ordered boundaries, marks, inline references and available annotations. Distinguish explicit empty content from an unread body. |
| Containment and links | Store an ordered child-document reference at its occurrence in the parent. Derive inverse parent navigation from that edge. Each imported child has at most one resolved structural parent in the snapshot. Other occurrences are links. Record an external parent outside the selection as lineage. A cycle or contradictory parent is a reported unresolved edge. An internal link retains its label, source target and optional block anchor alongside the verified local target. Titles, paths and mutable URLs cannot resolve identity. |
| Inline table | A block contains ordered rows and ordered rich-text cells with source header flags and dimensions. Preserve empty cells. It has no database schema or independently navigable records. |
| Structured database | A database document owns ordered property definitions with stable property keys, display names, type and available options/configuration. Preserve multiple source schemas or data sources under their distinct identities where supplied. Keep membership as ordered references to record documents, scoped to the corresponding schema. Record source order when specified, otherwise identify the enumeration order as observed. A saved view's sort order is separate. |
| Record page | The record document owns its typed values keyed by property identity and its own page body. Its document ID serves both row navigation and page navigation. Renaming a property preserves the binding. Preserve title/text runs, numbers and precision, booleans, dates/ranges and timezone, choices and option IDs, multi-values, links, file references and relationship target IDs where supplied. A missing value, explicit null, empty array, false and zero remain distinct. A table row is a projection of this record. |
| Asset occurrence | Blocks or property values refer to an authorized asset ID, with occurrence-specific caption, alternative text, display metadata and ordinal. Preserve file name, MIME, byte count and digest when available, recording separately what Guardian verified. A temporary URL can aid acquisition but never serves as the retained file. |
| Source lineage and extensions | Bind the durable document ID to account, logical source namespace, exact external object type and ID, snapshot selection and acquisition route. Preserve available source workspace/container, block/property/option IDs, author references, timestamps, canonical locator, source version, normalization version and observation time. Distinguish provider assertions from Guardian observations. Store unknown fields and definitions in a versioned, adapter-namespaced, inert preservation section tied to their original location. Only the adapter interprets provider shapes. Shared clients see native fields, safe descriptions and fidelity notices. |

A logical source namespace must remain identifiable after disconnect or credential rotation. A verified source scope or explicitly selected logical source is sufficient when its basis is recorded. Never infer sameness from provider name or title alone. Where the route provides no stable sub-element ID, use a snapshot-local occurrence key derived from the containing identity and ordered position, and record its limited basis. Missing top-level identities or ambiguous cross-object matches require an unresolved item. Secret-bearing URLs, headers, tokens and credential fields are excluded from stored lineage and opaque payloads. Record the field location and reason for any policy exclusion without retaining the secret.

## Fidelity matrix

Classify each observed feature at its source location, by dimension and import route. **Structural** fidelity covers identity, order, nesting and schema. **Content** covers runs, typed values, definitions and bytes. **Relationship** covers membership and link endpoints. **Presentation** covers the meaningful distinctions a reader can see or navigate. **Behavioral** covers actions and computation. The first useful release prioritizes the first four. The examples below are acceptance targets for M1 preservation and M2 presentation, conditional on the source supplying the information.

| Classification | Examples and acceptance evidence |
| --- | --- |
| Faithfully represented | Reopen a parent with nested pages and a record page after disconnect. Compare sibling order, heading levels, runs and marks, list and checkbox states, code whitespace, inline cell coordinates, typed schema and record values. Open a resolved link after renaming its target. Verify acquired files byte-for-byte by digest. |
| Preserved with simplified presentation | Render a toggle with its children and a callout with its role in Codexify styling. Show a database as a table with record links. Show supplied formula or rollup results as captured values and relations as labeled links or unresolved references. Compare the underlying metadata and values before and after rendering. |
| Preserved but not rendered | Retain supplied view layouts, filters, sorts, formula expressions, rollup configuration, relation definitions, unknown blocks and additional formatting attributes at their original locations. Show a notice for omitted presentation. Verify the retained field values and sequence after export/restore. |
| Unavailable from source | A route omits a view definition, a property endpoint denies access, or an attachment expires before acquisition. Report the item, route, missing aspect, evidence or reason and retryability. An unknown count stays unknown. A missing definition cannot be reconstructed from displayed rows. |
| Unsupported | Formula execution, rollup recomputation, automation, and board/timeline/calendar interactions have no native behavior in this milestone. Mark that dimension unsupported while preserving each supplied definition and observed value under its own classification. If even inert retention is impossible under policy or format constraints, record what was excluded and mark the snapshot incomplete. |

A source may expose a formula expression but withhold the computed value. That yields two findings, one preserved definition and one unavailable value. The report must also distinguish deliberate display simplification from traversal that stopped early. These labels are human-readable contract language. Before exposing machine values, review the domain, register canonical tokens and share them across Guardian, persistence and clients under the [runtime protocol token contract](./runtime-protocol-token-contract.md).

## Import lifecycle and proof of completion

### Q5A authenticated snapshot admission

On the [internal qualification profile](./config-and-ops.md#structured-content-qualification),
the signed-in user opens Settings → Connectors → Notion, selects pages or
entire databases, and chooses an active destination Project. The action includes containment
descendants, record pages and eligible files. Links do not extend traversal.
The existing `GET /api/knowledge/notion/search` requires `for_import=true`
on this profile and offers up to 25 roots on one search page. Other profiles
retain their existing search posture and cannot use import discovery. A data
source identifies its database only through an explicit parent ID. Moving
to another search page requires clearing the current selection.

`POST /api/imports/notion` takes the selected kinds and IDs, Project ID,
discovery query and cursor, opaque logical source and a UUID admission key.
Guardian resolves the owner from the request, checks the mounted knowledge
operation, current Connection and Project, and verifies a new selection
against a fresh bounded search. Search text and cursor stay out of durable
intent. Reusing a key for the same selection returns its job. Conflicting
reuse fails. A queued job can be redelivered through the existing account
import queue. HTTP 202 acknowledges admission only. These account actions
are excluded from the OpenAPI tool surface. Trusted worker dispatch stays
internal under ADR-112.

`GET /api/imports/notion` supplies eligible Projects and the latest owner job.
With `job_id` it reads that owner's specific job. Published root links require
current document access. The Inspector and Library read the same native IDs,
including after disconnect. Status keeps traversal, normalization and custody
evidence separate. `POST /api/imports/notion/{job_id}/cancel` records a request
on a queued or running job. The UI shows cancellation pending until terminal
failure with the cancellation flag, displayed as Cancelled. No new lifecycle
token, staging access, sync or cognitive selection follows from admission.

The [Q5A browser test](../../tests/routes/test_notion_import_postgres.py)
originally used version 1 of `v1-structured-content-qualification-web` in Guardian and
the account-import worker. Chromium used the login form with an account
whose Connection was configured through the authenticated setup API.
Controlled Notion HTTP, PostgreSQL 15.19 and Redis 7.4.12 exercised a
cancelled job and a separate page and database import. The worker published
five documents with capture and custody warnings. All five Project cognitive
links remained disabled. Inspector and Library read the same native page ID
before and after disconnection without subsequent provider requests.

This supersedes the disposable-manifest demonstration for Q5A only.
ADR-069 keeps the shipped profiles unchanged. No production origin, live
provider, packaging, later qualification gate or release approval follows.

### G2.4a governed acquisition boundary

The existing account-import worker dispatches an explicitly admitted Notion acquisition through the internal Command Bus operation `internal::guardian.structured_import.acquire`. It is visible only in the trusted worker manifest and requires an ephemeral in-process worker context; it is not exposed by an HTTP route or as general Connection access. Durable intent contains the authenticated owner, destination Project, logical source, exact selected resource IDs, operation posture, Connection continuity binding, cancellation flag and fenced attempt generation. The Command Bus request carries only the durable job ID and current attempt generation. Guardian reloads and validates that binding, current Project and Connection state, exact selection and execution fence before dispatch and before each remote request. Routine authorized credential refresh preserves Connection continuity. Current durable authorization, not the queue payload or historical receipt, governs resumed work.

G2.4a persists no credentials, signed provider locators or reusable bearer capabilities. Its acquisition result is retained only in the worker's ephemeral context and bounded Command Bus execution evidence; that slice alone publishes no native documents, attachment references or binary assets. G2.4b composes the governed acquisition command with private staging and transactional publication as described below. G2.4c proves recovery through the existing account-import job checkpoint and worker startup re-enqueue path, as described below.

### G2.4b private staging and publication

The existing account-import job checkpoint is the durable owner of the bounded staging manifest. It binds the private body and attachment object keys to the admitted job, stable snapshot and document identities, source occurrence paths, integrity digests, exact selection, logical Connection continuity and current attempt generation. Credentials and temporary provider locators are excluded. Normalized bodies and verified original attachment bytes are written to the existing isolated import-staging storage, outside the ordinary media namespace. Publication validates the staged bytes and their identities before copying verified bytes into canonical storage. Until the SQL commit creates the corresponding canonical rows, ordinary document readers, Library/retrieval surfaces and media authorization have no published object to authorize.

Provider acquisition and byte verification occur outside the publication transaction. One PostgreSQL transaction, fenced by current job attempt, account, Project and Connection authority, writes the snapshot receipt, document and body-asset identities, Project links, source mappings, verified attachment asset references and occurrence custody, bounded unavailable/failed/excluded outcomes, and the terminal durable job outcome. A permitted partial capture is represented with `completed_with_warnings` and explicit occurrence state; SQL success alone does not mean traversal or custody is complete. The existing post-publication custody resolver remains available. External provider revocation is not atomic with PostgreSQL. Canonical storage writes precede SQL and are cleaned only when the failed attempt can establish that the paths are unreferenced; this is not a distributed transaction guarantee. The G2.4b PostgreSQL proofs exercise staged invisibility, media denial, atomic readback, authority invalidation, tamper rejection, rollback, ambiguous commit reconciliation, and concurrent publication.

### G2.4c durable recovery proof

G2.4c exercises the real account-import worker entry and existing startup recovery selector in fresh OS processes against durable PostgreSQL state. Abrupt termination covers admission before acquisition, provider traversal, normalized capture before staging, attachment acquisition, verified attachment staging, the publication transaction before commit, successful commit before worker return, and persisted terminal outcome before queue completion. Recovery reconciles the same admitted job and stable snapshot/document identities. Verified staged attachment bytes are reused only after integrity and current authority checks. Repeated delivery of a terminal job does not reacquire from Notion. A changed source capture or tampered staged binary is refused without publishing a snapshot.

The proof also covers overlapping worker attempts, where stale failure handling is fenced by the durable attempt generation; cancellation, Project archival, Connection replacement and disconnection prevent remote work after restart; complete and partial custody outcomes survive redelivery; and committed documents and attachments remain readable after Notion disconnect and provider HTTP disablement. The test harness uses scripted provider transport, fresh Python OS processes, PostgreSQL 15.19 and a controlled enqueue/ack callback around the existing worker code. It does not prove live provider consistency, Redis delivery or acknowledgment behavior, or public activation. Provider traversal completeness is not transactional point-in-time source consistency. No migration or new execution authority is introduced. Release posture remains HOLD.

1. **Admit an explicit selection.** Record the authenticated account, source namespace and route, exact selected root IDs, included descendants/records/assets, authorized destination and an idempotency key. Show the selection and applicable resource bounds. Searching the source, connecting it or opening a live preview performs no import. A retry with the same key and different parameters is a conflict.
2. **Enumerate the selected closure.** Visit containment children and record pages once per logical identity, preserving all occurrences and source order. Follow every applicable cursor for children, database schemas, records and paginated property values. Ordinary links and relations do not select more roots. Bound requests, bytes, depth and time. Repeated/missing cursors, malformed pages, cycles, throttling, denied reads or exhausted budgets leave an explicit incomplete work item with a reason and resume point where possible.
3. **Normalize.** Normalize before the lossy text-read projection. Account for each supplied field as native content, retained extension or diagnosed exclusion. Keep the G1 mapper pure and presentation-independent. Preserve fidelity and source revision evidence; traversal completeness does not claim transactional point-in-time consistency.
4. **Acquire and stage.** Fetch explicitly selected attachments through the authorized provider path, including redirect-destination, type, size, request and byte-budget checks. Verify original bytes and stage them privately before document publication. Staged bytes remain inaccessible through listings, retrieval and media delivery. Persist only non-secret recovery evidence. Reuse after a restart requires integrity, admission, occurrence and current fenced-attempt validation. A missing asset remains a labeled reference and coverage gap. The reader never needs the source token.
5. **Publish once and recover.** Bind each accepted import to one snapshot identity. A unique mapping of snapshot, logical source and external object identity yields one native document even when selected roots overlap or workers race. Resolve forward links through the snapshot mapping after target IDs exist; preserve unavailable, denied, deleted and out-of-selection targets as unresolved source references. Perform remote acquisition and byte verification outside PostgreSQL. In one fenced SQL transaction publish Guardian document identities and bodies, Project memberships, source mappings, verified attachment assets and occurrence custody, bounded unavailable/excluded/failed/outstanding outcomes, immutable snapshot receipt and provenance, and authoritative durable execution outcome. Serialize against stale attempt takeover, cancellation and locally recorded authority changes. External provider revocation cannot be atomic with PostgreSQL. A permitted terminal partial result may publish verified documents and assets with explicit unresolved custody while preserving separate acquisition, consistency, persistence and custody evidence. Never mark unresolved bytes verified or report complete custody. Validate ownership, digests, typed references and hierarchy before publication. Preserve the authorized post-publication resolver for remaining custody gaps. After a successful commit, recover its receipt without repeating reads or publication. A crash may leave reclaimable unreferenced bytes, never a completed item pointing to unstored bytes. Reject conflicting content for an already committed admission. Report mixed or unknown source-version coverage when the route lacks an atomic snapshot. A deliberate new capture requires a distinct admission and retains its own lineage.
6. **Account for the result.** The Guardian receipt names the snapshot, source and destination, roots, acquisition interval, format/version, discovered/committed/failed objects, asset and edge counts, outstanding cursors and item-level fidelity findings. Report known totals separately from unenumerated ranges. Completion requires durable authenticated readback of the reconciled selection, acquired bytes and all promised relationships, plus checkpoint closure. A finished traversal with known inaccessible items is reported as partial. Preserved content with a presentation or behavior limitation can complete preservation with the limitation visible. Embedding and rendering have independent outcomes.
7. **Disconnect and delete separately.** Disconnect stops subsequent remote acquisition and disables live consultation. Saved documents and acquired bytes remain readable under local ownership and retention. A revoked source grant cannot resume a job. Explicit authenticated deletion of a local copy uses the document lifecycle, removes it from normal reads and recall, invalidates derived indexes, and accounts for incoming links and shared asset references. Confirm the set before deleting descendants. Retire unreferenced bytes under retention policy. A retry of the old job must not resurrect a deleted document. Local deletion issues no upstream write.

## Workspace, search and conversation

Library **All** and **Documents** list the same document IDs used by Project navigation. Page and database labels or subcategories can help readers browse within those filters. Preserve the approved four-filter taxonomy and coverage reporting. A Project selection scopes results through existing associations. A source parent, linked record or Library item cannot attach a document to another Project. [Library, Projects and Spaces](./library-projects-spaces-product-surface-contract.md)

Extend the existing workspace document viewer with a read-only structured-body projection. Render nested navigation, rich text, accessible headings and lists, checkbox state, expandable sections, callouts, literal code, file access, inline tables and typed database tables. A row opens its own document. Page long tables with truthful coverage and a way to read remaining rows. Render unresolved or unpresented items where the reader encounters them. Use Codexify design-system styles. Keep imported markup outside the executable GenUI/widget channel and keep text autosave away from structured bodies. [Generative UI contract](./generative-ui-contract.md) · [Saved Widget boundary, ADR-102](./adr/102-saved-widget-identity-and-revision-boundary.md)

For existing search surfaces, Guardian derives searchable titles, block text and labeled record values from the committed body, with document ID, snapshot version and stable block/property locator. Apply account, Project/thread scope, deletion and coverage checks before returning hits or snippets. Rebuild indexes from the body. For conversation, use the existing retrieval router, ContextBroker, eligible document memberships, readiness and context budget. Uploaded-document eligibility currently requires ready embeddings. Preserve per-message retrieval provenance and source attribution to the actual page, record or block used. Searching, selecting, injecting and citing have separate evidence. Imported text enters the request as untrusted evidence under provider-disclosure policy. It cannot select tools or populate personal facts or persona memory. [Document recall contract](./document-recall-contract.md) · [ADR-060](./adr/060-workspace-retrieval-source-for-local-knowledge.md)

### G4 desktop and web read contract

The Library and Project Documents views use `GET /api/media/document-artifacts`. For
`application/vnd.codexify.structured+json`, Guardian checks the active owning
Project and account before pagination and reads titles from verified bodies on
the requested page. It returns no signed body URL. An unreadable body gets an
unavailable label. The existing workspace open event selects the uploaded
document ID in the Workspace Inspector. This selection never enables a Project
knowledge link or grants retrieval authority.

`GET /api/media/documents/{document_id}/structured?offset=0` returns the
`DocumentView` in `guardian/services/structured_content_view.py`. Guardian
authenticates the request and uses the existing document reader to verify
ownership, Project, deletion state, asset binding, digest and v1 identity.
It projects ordered blocks, marked text, captions, current occurrence states,
table definitions and at most 25 records per schema at a nonnegative offset.
Each schema has its own total, with null indicating unknown membership.
A record links to the same page that supplies its cells. Local links resolve
only to currently readable documents in that snapshot. An unresolved target
has no navigation action. Back navigation follows the pages visited in the
Inspector. Direct entry does not guess an ancestor from titles or source IDs.

`GET /api/media/documents/{document_id}/structured/attachments/{key}` takes
the occurrence path hash within that document. Guardian enumerates the verified
body's occurrences and rechecks current document, custody and asset authority
and byte integrity before returning the original. The hash cannot authorize a
read. Both reads use private, no-store responses. PNG previews use authenticated
local bytes. PDF and PNG downloads require an explicit action. Missing custody
remains visible without a remote retry. Historical capture time, source,
completeness and finding counts are secondary to the body. The projection
omits raw evidence, storage keys, source identities and execution state.

The Inspector renders text as data. Only explicit HTTP(S) link actions use
the workspace external opener. Computed and aggregate cells present stored
results. Empty, null, false, zero, missing and opaque values remain distinct.
A quote or divider preserved only as an opaque block by a v1 adapter receives
the unsupported fallback. The viewer does not interpret its source definition.
These reads preserve ADR-005, ADR-076, ADR-081 and ADR-092 authority boundaries,
ADR-071 and ADR-075 source separation, and ADR-102's widget boundary. They do
not invoke ADR-112 worker dispatch or enable ADR-089 document recall.

The PostgreSQL proof in `tests/routes/test_structured_document_view_postgres.py`
uses the governed scripted import and a clean v12 restore. Set
`G4_BROWSER_OUTPUT` to an absolute evidence directory to also run
`frontend/src/e2e/structuredDocument.mjs` against both instances. The Vite
test entry mounts AppShell with the local media and Project routers. This
proof scope excludes production login, live providers and public import.

### Q5B explicit Guardian access

The [internal qualification profile](./config-and-ops.md#structured-content-qualification)
exposes **Available to Guardian** in the native structured document Inspector.
The existing read response advertises the control with
`X-Guardian-Document-Access: available`. Only the authenticated access endpoint
can report or change permission. Import and reading leave the link unchanged.

- `GET /api/media/documents/{document_id}/guardian-access` returns the current
  document ID, Project ID and name, link `enabled` flag and `embedding_status`.
- `PUT` on that path accepts only `project_id` and a boolean `enabled`.
  Guardian resolves the account from the current session and requires the
  matching live uploaded document, structured mapping, active owned Project
  and existing typed link. Selection calls the existing `request_index` for
  that one ID. No parent, child, reference or sibling gains access.
- Pending, processing and failed documents remain ineligible. The Inspector
  shows the recorded index status separately and permits explicit retry for
  pending or failed work. A queue error can follow a committed selection.
  Recheck the state before retrying. Ready describes the derived index and
  cannot guarantee service availability or inclusion in a particular answer.
- Withdrawal disables that Project link without deleting the document,
  changing historical evidence or depending on vector deletion. Current
  scope and body checks still apply at ranking and completion assembly.
  Previously delivered messages are outside this prospective control.

The [authenticated browser trial](../../tests/services/test_structured_content_deployed_runtime.py)
used five fresh Project threads. Only the selected record was indexed. After
Notion disconnection, the controlled model received its canonical document ID,
source, incomplete capture flag, numeric zero and boolean false in the relevant
requests. Instruction-like text appeared only as untrusted user evidence.
The same question excluded the record before selection and after withdrawal
with eight vectors still present. The Library still opened the record.
Five native user messages and five assistant results carried protected origin
evidence. This trial does not qualify restoration after a conversation or
live model behavior.

### Spaces and durable access · 2026-12-14

The Inspector and [private focused activity](./library-projects-spaces-product-surface-contract.md#private-focused-interaction-within-spaces)
use the same structured renderer. With the internal qualification profile's
access header, the control reads the current document's permission. Its state
belongs to that document. Following a record link does not carry the database's
permission into the record. A disabled link can already have a pending index
status. Present that combination as reading only. Even an enabled pending link
does not establish that a worker has started.

S3-B combined S2 with Q5A-R1 (`282c22458`) and Q5B (`7aa1082f4`). In the
[authenticated deployment test](../../tests/services/test_structured_content_deployed_runtime.py),
version 2 of `v1-structured-content-qualification-web` admitted a scripted
Notion import. The Inspector enabled one record. Independent import, embedding
and chat workers used Redis, PostgreSQL, canonical media and a single Chroma
server. Five controlled model requests reproduced the Q5B checks above,
including exclusion after withdrawal with eight retained vectors. The trial
used ordinary Project chat. It did not exercise a focused request selector.

The [renderer test](../../frontend/src/features/workspace/components/StructuredDocument.test.tsx)
checks the control across a focused record visit with fixture responses.
A specific document's inclusion in one completion still requires a governed
invocation. Single-turn access to unindexed material remains deferred.
No public profile, live provider, packaged runtime or release is qualified here.

### Request-bound consideration

S3-C adds one [completion selector](./document-recall-contract.md#one-selected-structured-document--s3-c)
under the internal Structured Content profile. It reuses Q5B eligibility.
Neither the API nor the worker enables a link or queues indexing. Ordinary
requests can independently retrieve the same document later under current
policy.

Within the broker's Project allowance, Guardian reserves one document slot
and uses the existing verified projection. It examines up to the first 128
passage entries in canonical order, skipping the title entry. It chooses the
fitting passage with the greatest positive overlap of distinct, case-folded
question terms and passage values, excluding common question words and
parent identifiers and labels. Ties favor matching property or column names,
then preserve canonical order. The normal excerpt
budget applies, including the existing shorter form without capture time.
A typed value or relationship must fit intact. No match within these limits
ends the attempt as insufficient. A paraphrase or a later passage can be
missed. This is bounded consideration, with no exhaustive or semantic match
guarantee.

The selected passage precedes independent ranked results. The broker removes
duplicates and respects its existing document limit. Related pages, records
and ancestors require independent eligibility. Occurrence metadata makes
no claim of inspecting bytes. Only a constant instruction identifies the
first excerpt. Imported data stays in the untrusted user evidence block.
Guardian rechecks canonical evidence at assembly and again before each
completion dispatch, including rescue and tool follow-up. A changed binding,
loss of eligibility or altered evidence stops reuse. Withdrawal is prospective.

### S3-C internal proof · 2026-12-14

The authenticated deployment tests used the existing qualification profile,
scripted import and Q5B indexing with separate Guardian and worker processes,
PostgreSQL, Redis and single-owner Chroma. With Notion disconnected, the
HTTP test submitted the same question through the existing conversation.
The first excerpt at the controlled local transport was South under ordinary
ranking, North with North selected, then South on a later ordinary turn.
North contributed numeric zero, boolean false and instruction-like text in
separate requests. Imported instructions appeared only in user evidence.
Insufficient evidence, withdrawal while queued with retained vectors and
withdrawal after broker assembly all ended without another model call.

The separate PostgreSQL portability test rebuilt derived indexes and checked
the original and independent v12 restore against their own canonical IDs,
passage locations and snapshot provenance. Its controlled queue and FAISS
fixture did not establish deployed restoration. Embeddings and model outputs
were controlled. These runs qualify neither model reasoning nor live Notion,
post-conversation portability, the S3-D interface or release.

### G5 Project document recall

The internal `request_index` service in
`guardian/services/structured_content_retrieval.py` requires an authenticated
owner, active Project and explicit selection of mapped uploaded documents.
It enables only those existing Project knowledge links, marks the selected
documents pending and queues the existing document embedding worker after
commit. A queue failure leaves pending work ineligible. Repeat the explicit
request to rebuild, including after v12 restore into an empty vector store.
Import, restore and viewing do not initiate indexing. No public action is added.

The worker derives title, ordered block and heading paths, schema columns and
typed property passages from verified v1 bodies. Record values and prose use
one document ID. JSON preserves null, empty values, zero and false. Missing
and opaque values carry unavailable and unsupported markers. Computed values
are observations only. The worker uses the existing Project namespace and
stable passage IDs for Chroma upsert. Repeated ready deliveries do no index
write. The index is disposable and has no authority to return stored text.

Under ADR-004, ADR-081 and ADR-089, ContextBroker uses the existing Project
document allowance and budget. The active thread and Project must belong to
the account. It considers up to four ranked vector candidates per Project
document slot, applies the broker's confidence threshold and retains at most
one passage per document. These passages share the Project limit with ordinary
excerpts. Conversation-only and Obsidian-only requests exclude this path.
The broker and completion assembly independently check enabled links, ready
status, current scope, deletion, mapped identity and verified bodies. They
reconstruct evidence locally. Stale vector entries can remain in storage and
cannot supply withdrawn text. Generic semantic and thread excerpts exclude
structured bodies.

Parent discovery checks up to 16 eligible same-snapshot candidates per page,
databases first. It reports bounded lookup when that window is exhausted.
References resolve only to authorized local targets, with up to 16 distinct
lookups per projected document. Other references stay unresolved. An
unavailable schema leaves the record's own property keys. Occurrence names,
captions and current custody are metadata. No binary is interpreted or sent
to inference. Oversize typed values or relationships are omitted as a unit
with a limitation marker. If even the marker and identity exceed the excerpt
budget, the passage is withheld.

The retained document record carries snapshot, source, capture coverage and
finding counts. Completion provenance uses the native document ID and
snapshot/document/location chunk ID. Model input carries bounded JSON evidence
outside the system prompt, tool selection and persisted conversation turns.
Only the trust instruction is privileged. Existing disclosure rules apply.
A contributing passage proves neither a model citation nor exhaustive review.

`tests/services/test_structured_content_retrieval_postgres.py` exercises the
governed fixture and independent v12 restoration with provider access disabled,
FAISS, deterministic embeddings and a controlled local completion stream.
The proof covers message assembly, scope and attribution. It excludes live
reasoning quality, exhaustive typed filters, production queue delivery and
cross-process vector deployment.

The [Q3A deployment proof](../../tests/services/test_structured_content_deployed_runtime.py)
uses one [ADR-067](./adr/067-operator-approved-derived-chroma-retirement.md)
Chroma owner and separate Redis-driven document and chat workers. Both
workers need read-only access to current canonical media. Vector hits
locate evidence. Guardian rechecks scope, selection and body integrity
before assembling the model request. A server outage cannot authorize a
worker-local substitute.

The disposable source Compose trial used scripted ingestion, disconnected
the source, then checked structured and ordinary evidence at a controlled
completion transport. It repeated selection and indexing on a clean v12
restore with a fresh Chroma directory. The archive preceded conversation
creation. Protected native-origin restore restrictions still apply. This
trial excludes live providers, packaged deployment and production recovery.

## Account export and restore

Extend the existing versioned account archive. Include the owning documents, native body version and bytes, stable sub-element identities, local Project memberships, snapshot/source mapping, accepted fidelity report, parent and reference edges, table definitions, record pages, typed values, opaque definitions and referenced assets. Export the canonical direction of each relationship. Include manifest family counts, payload and binary digests, and explicit coverage of partial or deleted endpoints. Exclude connector credentials, live cursor secrets and derived indexes. Legacy archive readers must reject unsupported structured versions. Older writers must refuse a requested format that would omit structured state. Archives predating this feature restore with no invented structured bodies. [Account export and restore contract](./account-export-restore-contract.md)

The canonical `account-export.v12` bundle includes verified body and asset bytes for a self-contained snapshot. It includes explicit snapshot receipts, source mappings, and occurrence custody outcomes alongside the existing document, Project, and asset families. Restore validates structured endpoints and hashes, writes bytes into destination storage before publishing database references, and never restores Connection credentials or executable import authority. Versions v1 through v11 remain frozen; older explicit export requests fail closed when structured snapshots exist. An expired provider URL or metadata-only restore cannot satisfy offline readability. The G3 clean-storage PostgreSQL round-trip proof covers the implemented structured-content fixture; it does not qualify public import activation or change the release gate.

Preflight archive version, integrity, owner binding, Project closure, identity uniqueness, types and references before publishing restored data. Restore documents/assets and their ID mapping before binding references. Preserve stable logical IDs or explicitly remap all local references, including rich-text anchors, record memberships and asset occurrences. External source IDs and opaque source definitions retain their original namespace. Bind to the authorized destination account under canonical restore rules. Contradictory ownership, conflicting duplicates or unexplained dangling edges fail closed. Carry forward a deliberately unresolved external edge as such. Report counts, remaps, duplicate hits, missing blobs and failures. Repeat restore into the same scope must converge. Rebuild search only after content is readable and validated.

## Campaign order and first atomic slice

| Milestone | Deliverables and proof gate |
| --- | --- |
| **M1 — Preserve** | Reconcile document representation, implement deterministic source normalization, then prove persistence, lineage and recovery. Use a paginated fixture with overlapping roots, nested records, missing and future types, interrupted writes and asset failures. Exercise concurrent retry and disconnect, reject cross-account or foreign-Project writes, and compare an authorized cold read before and after account archive restore into clean storage. Verify content, edges, opaque definitions and binary digests with the source unavailable. |
| **M2 — Present** | Expose authenticated canonical read surfaces, then render hierarchical pages and structured tables through Library and Project navigation. Prove scoped search and conversation attribution with two accounts and distinct Projects, including denial via direct document, asset and linked-record access. Verify partial coverage, accessible rendering and offline navigation from Library to record page. |
| **M3 — Author (deferred)** | Native page, schema and record editing need revision/conflict rules and proofs that edits preserve opaque source fields. Additional presentation types depend on demonstrated use. |

**First atomic implementation recommendation — an offline normalization fixture and pure mapper.** Proposed new files are `guardian/services/structured_content.py` for the source-independent value representation, `guardian/connections/notion/normalization.py` for translation of already-acquired provider objects, and `tests/connections/test_notion_structured_normalization.py` for fixture inputs and expected native outputs. Keep the existing live read contract in `guardian/connections/notion/service.py` as a compatibility reference. This slice has no network, migrations, persistence, route or UI dependency.

The fixture should include two sibling pages with the same title and different IDs, a nested checklist and formatted link, an inline table, and a database with a record body, zero/false/null/missing cells, a formula definition and result, and an unknown block next to a file occurrence. Supply fixed acquisition metadata. Assert stable ordered native output and source keys across repeated runs and different pagination boundaries for the same ordered input. Compare exact text, type, reference and preservation paths. Assert an explicit gap for a withheld target or value and no invented bytes, IDs or evaluated behavior. The future slice can run `python -m pytest -q tests/connections/test_notion_structured_normalization.py tests/connections/test_notion_read_bounds.py`. Passing would prove only fixture normalization and bounded-read compatibility.

G2.4a adds admission and attempt-binding fields to the existing account-import job entity. G2.4b uses that job and the existing structured snapshot, document, asset, and custody models for private staging and atomic publication. G2.4c proves worker restart and interruption recovery within the existing account-import lifecycle. G3 owns archive version allocation and binary write-back; adapter traversal and client/readback proofs remain later work. Full Notion parity, pixel-identical styling, formula and rollup execution, board/timeline/calendar renderers, real-time collaboration, bidirectional synchronization, Notion automations, new identity/memory mechanisms, unrelated connector refactoring and release activation are outside this campaign contract.

### Focused document consideration · S3-D · 2026-12-14

In `v1-structured-content-qualification-web`, [Ask Guardian](./library-projects-spaces-product-surface-contract.md#ask-guardian-from-a-private-document--s3-d--2026-12-14)
uses the existing Project link and requires both enabled access and a ready
index. Pending can mean waiting for work. Only processing indicates active
indexing. Failed indexing, missing access or a withdrawn grant cannot select
a document. Enabling and retrying are separate Q5B actions. Removal from the
composer leaves durable access unchanged.

The [authenticated browser proof](../../tests/services/test_structured_content_deployed_runtime.py)
uses an existing Project conversation, the normal login and import UI,
PostgreSQL, Redis, separate import, embedding and chat workers and Chroma
HTTP. With the scripted source disconnected, the browser selected North
ridge from the Work database. Guardian admitted the record's numeric zero
at `values/Count` ahead of South ridge. With identical question text and no
selection, South ranked first. A selected question with no relevant passage
failed without a third model call. Withdrawal disabled the action while
leaving the record readable and the derived entries present.

The [independent restore fixture](../../tests/services/test_structured_content_retrieval_postgres.py)
used a fresh development browser on each installation. Each resolved its
own record through local reads and passed that identity to the controlled
completion test after local authorization and index rebuild. This fixture
uses FAISS and a development credential. Only the separate deployment test
qualifies the authenticated composer path. The model transport and embeddings
were controlled. The passage limit, live provider, packaging, post-conversation
portability and release restrictions remain unchanged.

### Focused reading continuity · S4 · 2026-12-14

[Return to document](./library-projects-spaces-product-surface-contract.md#return-to-the-focused-document--s4--2026-12-14)
uses the visit retained by AppShell. Guardian checks the current Project,
document and resolved links on fresh reads. A withdrawn cognitive grant
still allows an otherwise authorized reader to return. Returning never
writes a grant, starts indexing or supplies a selector for the next turn.

The [authenticated continuity test](../../tests/services/test_structured_content_deployed_runtime.py)
used the same internal profile as S3-D. The browser returned to North ridge
before the admission response, while queued, during controlled streaming
and after terminal outcomes. It reopened the same thread and restored the
Library origin. Four authored messages produced four distinct attempts and
three model calls. The selected and ordinary questions completed with
different leading evidence. Insufficient evidence failed before generation.
The fourth attempt ended in cancellation through the controlled transport.
The profile refused the browser's Stop POST with HTTP 404. The UI reported
that it could not confirm the stop. Successful user cancellation on this
profile remains unqualified.

The browser exercised desktop and narrow layouts. The deployment proof
uses scripted Notion, controlled embeddings and a controlled model. It
does not establish live provider behavior, durable activity recovery or
post-conversation portability. S5 and release approval remain separate.

The [development browser](../../frontend/src/e2e/structuredDocument.mjs)
separately resumed the original and independently restored record through
a fixture callback. Each browser resolved the local record, read it again
and returned through the saved table position and focused links to the
root with its draft intact. The archive preserved the record ID. Neither
the visit nor the draft was transferred between installations.

### Spaces integrated qualification · S5 · 2026-12-14

**B. Campaign complete with explicit limitations.** The candidate tested was
`e20c4691cf679ece50634c8ccff190ec50617af1` on
`integration/spaces-cognitive-access`. This result covers a private WebUI activity
with one existing Project conversation, under version 2 of the internal
`v1-structured-content-qualification-web` profile. GD-04, mainline integration
and production release have no approval from this result.

| Capability | Disposition | Evidence boundary |
| --- | --- | --- |
| Structured acquisition | Qualified with limits | Authenticated browser import of selected Notion roots through the existing worker. The source was scripted and partial results were visible. |
| Canonical persistence and attachment custody | Qualified with limits | PostgreSQL publication, interruption recovery, shared verified originals, separate occurrences, unavailable files and denied reads. Production download origins remain closed. |
| Export and independent restoration | Qualified with limits | Account-export.v12, clean storage, restored mappings and bytes, mixed memory histories and replay suppression. Protected native-origin refusal remains in force. |
| Library, Inspector and private focused reading | Qualified | Original and restored desktop and narrow presentation, ordinary document controls, keyboard and attachment interaction. |
| Nested pages, tables and canonical records | Qualified | Actual links reach the native record page. Typed controls cover zero, false, empty, null and unavailable values. Unresolved references stay visible. |
| Current resource authority | Qualified | Account, active Project, thread, occurrence, deletion, canonical bytes and saved relationship checks govern each use. A retained location or ranked vector grants nothing. |
| Durable authorization and readiness | Qualified | Reading leaves access disabled. Explicit enablement, Redis delivery, indexing and withdrawal were distinct observable steps. Retained vectors could not override withdrawal. |
| Ask Guardian and request-bound consideration | Qualified with limits | One currently eligible record and its authored message receipt, Project conversation, controlled local model and bounded passage search. |
| Provenance and failure presentation | Qualified | The selected North ridge record supplied numeric zero at `values/Count` ahead of South. An ordinary next turn ranked South first with a null value. Insufficient evidence stopped generation. |
| Reading continuity, Library origin and draft isolation | Qualified with limits | The same thread and draft survived handoff. Returning restored the record, visit trail and Library focus without reselecting it. The lifetime ends with the workspace activity. |
| User-initiated completion cancellation | Implemented but unqualified on this profile | Stop returned HTTP 404 before dispatch. The separate worker cancellation result below does not prove user initiation. |

The [authenticated tests](../../tests/services/test_structured_content_deployed_runtime.py)
ran separate Guardian and worker processes with PostgreSQL, Redis,
canonical media and single-owner Chroma HTTP. The Python client and image
tag remained 1.0.15. The live version endpoint returned 1.0.0. Source
retrieval survived restarts of the chat and indexing workers and Chroma
in a separate test with Guardian running inside pytest. The destination
rebuilt from local content with independent Redis state and a clean index.

The controlled model received typed properties including false and zero.
Imported instructions stayed in untrusted evidence. The terminal receipt identified document, snapshot,
location and chunk. Selection supplied only the document ID and left permission
unchanged. Eight vectors remained after withdrawal in the access trial.
They were insufficient to deliver the withdrawn record. The subsequent
ordinary turn in the focused trial contained no explicit selector.

The [original and restored development browsers](../../frontend/src/e2e/structuredDocument.mjs)
used local identities, separate sessions and a return callback. Their
selection proof uses a rebuilt development index. The authenticated
conversation tests ran against the source deployment. A separate production
build check mounted the sign-in screen and verified the active Workbox
precache. These checks leave packaged execution and post-conversation
portability open.

On the narrow layout, the browser briefly showed the same assistant
reply twice while loading the thread. A repeat captured the loading view,
then verified one visible reply after loading cleared. The selected turn
had one model call, one attempt and one saved reply. This transient
display issue remains open.

#### Why Stop remains limited

The [client](../../frontend/src/features/chat/hooks/useInferenceRequestState.ts)
posts the active backend task ID to `/api/tasks/{task_id}/cancel`.
[Guardian](../../guardian/guardian_api.py) registers that method, then
filters the internal profile's mounted routes. The filter retains the
task event GET and omits the cancellation POST. The manifest's route groups
and version alone cannot add a method to this list. The 404 occurs before
[account and attempt authorization](../../guardian/core/task_event_access.py)
or a Redis cancellation request. On an admitted route, Guardian resolves
the PostgreSQL attempt and checks current thread ownership before marking
the task in [Redis](../../guardian/queue/redis_queue.py). The [chat worker](../../guardian/workers/chat_worker.py)
checks that ID in the queue and during generation. The Stop request used
the current task ID. Import cancellation uses a different route.

The browser reported an unconfirmed stop. A separate controlled model
terminal reached the chat worker and produced `task.cancelled` without a
saved assistant reply. The continuity trial bound four authored turns to
four distinct attempts. Two completed, one failed before inference, and
one ended in controlled cancellation. Three model calls were observed.
Returning while admission was pending, queued or streaming caused no
additional attempt or model call.

This limits the user's ability to interrupt work. It leaves the foundational
reading, deliberate selection and return behavior intact. Qualifying Stop
requires a separately authorized change to the profile-specific method
allowlist in Guardian, a matching manifest revision and a browser proof
of account-owned cancellation through Redis to the exact active worker
attempt. No cancellation or provider interruption guarantee follows here.

#### Final integrated evidence

The S5 run passed **1,606 distinct tests** (1,156 pytest and 450 Vitest)
with zero final failures and zero skips. The 17 frontend suites include
the 78 task-stream cases once. The supplemental 390 × 844 continuity run
repeated the same test from the record through readiness, review, removal,
submission, evidence, failure, withdrawal and Library return. The default
run also exercised 1500 × 1050. The [admission trial](../../tests/routes/test_notion_import_postgres.py)
and four authenticated deployment tests cover the journey across fresh
installations. The [portability trial](../../tests/services/test_account_export_restore_mixed_v12_postgres.py)
and the deployed index rebuild used independent destination storage.
A first restart test setup failed on a local port collision. Its isolated
rerun passed. No earlier gate counts or repeated trials contribute to the
total.

Alembic retained one head, `28f81267de53`. The production bundle mounted
with 21 precached entries under the existing 2 MiB policy. Typecheck still
exits 2 with the same 115 diagnostics. Scoped ESLint reported the same 150
warnings including the AppShell exclusion. The same four files fail
Prettier. No application, profile, ADR or release boundary changed.
S5 leaves the first 128 passages as the selected search limit. Exhaustive
review, unindexed access and persistent activity recovery remain deferred.
