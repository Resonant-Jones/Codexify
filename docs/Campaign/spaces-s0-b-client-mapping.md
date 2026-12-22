# Spaces S0-B · Cross-client resource mapping

**BLOCKED on the accepted Q4 Structured Content integration handoff**

CX-CAMP-SPACES-MATURATION · Architecture-impact · 2026-12-12 · Source inspection only

WebUI and Scout iOS can discover and preview the same Guardian document families. They do not carry the same scope into a preview. WebUI can start from a Project or thread. Scout Library requests the authorized account collection. Its resource model omits Project and thread fields. A shared document ID alone cannot establish equivalent access.

**S1/S2 HOLD** pending S0 acceptance and an accessible, accepted Q4 presentation baseline. **S3 HOLD** independently pending cognitive-access evidence. **GD-04 and production release HOLD.** This mapping records existing paths and a proposed sequence. It grants no implementation, route, Dock, or release approval.

## Evidence boundary

| Reference | Verified scope |
|---|---|
| Mainline `757d7a4d0e39662cc78f13565e2f50b5b1d03ddb` | Guardian and WebUI source. Matched the advertised `origin/main` during inspection. |
| S0-A `265f28e5e1699ef890bb8d76b00c7e795bbf3117` | Direct child of mainline, preserved on `codex/spaces-s0-a-private-focus`. Its only change is the [accepted private-focus amendment](../architecture/library-projects-spaces-product-surface-contract.md#private-focused-interaction-within-spaces). |
| Scout `15e3732dd17ed7009744575249e0cc386a6132f7` | Inspected Git objects on the Scout lineage. `docs/Campaign/scout-visual-direction-freeze.md` records the visual decision. The `mobile/scout-ios` tree matches frozen application source `e243c7c1ec22d51f40c8b733fac532c4ba02ab34`. Scout and mainline share ancestor `d2be33d032dd026b9383bceadd7aa9ebaab0d55e`. This is a comparison across revisions, with no combined build proof. |
| Original campaign `7b9b91bb7f1ffe3b760ed1c63cddd874535d40a4` | Object unavailable here. No accessible `g24/structured-import-recovery`, reported `/workspace/Codexify-g24` checkout, or accepted Q4 revision and receipt identified. Campaign completion alone cannot establish integration or production qualification. |

Read the [architecture index](../architecture/README.md) and [ADR index](../architecture/adr/adr-index.md) alongside the [Workspace Surface Spec](../architecture/codexify_workspace_surface_spec_v_1.md). [Current state](../architecture/00-current-state.md) governs release claims. S0-A governs private focus. Proposed [ADR-045](../architecture/adr/045-space-participant-resolution-model.md) and the [Hosted Room contract](../architecture/hosted-room-sovereign-node-contract.md) retain their participant and disclosure boundaries. No ADR change is proposed.

## Capability matrix

**Implemented** means a concrete source path for the named operation. **Partial** means a narrower path or missing control. **Unavailable** means no path found in the inspected surface or an explicit restriction. **Unverified** means the deciding integration or proof is missing. All observations below are source-level. Test references are inspection evidence only. Route registration remains subject to the configured profile and flags.

The matrix covers the resources exposed by these clients’ Library and document flows, plus adjacent authorities that must stay separate. Guardian sources are relative to `guardian/`, WebUI to `frontend/src/`, and Scout to `mobile/scout-ios/Scout/` at the revisions above. [Router registration](../../guardian/guardian_api.py) mounts the relevant families. [Database models](../../guardian/db/models.py) establish record identity. Routes below are GET unless marked otherwise.

| Capability | Guardian source, identity and scope | WebUI today | Scout iOS today | Missing boundary and sequence |
|---|---|---|---|---|
| Private focus and return | **Unavailable** as a dedicated Spaces API in inspected routes. No resource write is needed. Existing chat UI state at `/api/ui/session` in `routes/ui_session.py` covers chat continuity. | **Partial** · `AppShell` owns history, selection and the drawer. No Spaces view or path. | **Partial** · Sidebar route `.spaces` mounts `SpacesView` with unavailable copy. No selection input or content. | S1 needs an explicit, reversible Library action bound to the current resource and session. S4 hardens continuity. No automatic Dock entry. |
| Project and thread orientation | **Implemented** · `routes/projects.py` and `routes/chat.py` expose `/api/projects` and `/api/chat/threads`. Preserve `projects.user_id`, thread owner and links under [ADR-081](../architecture/adr/081-project-ownership-authority.md). | **Implemented** · `documentScopeProjection.ts` seeds local Documents scope once from Guardian. Queries select a thread, a Project, or neither. | **Partial** · `ScoutProjectsService` and `ScoutGuardianThreadsProbe` read account context. Library never infers that scope from chat. | S1 must distinguish an account-wide origin from a scoped origin. Revalidate applicable links before a scoped open. Never move the resource or switch the active Project. |
| Uploaded and generated document discovery, including saved notes | **Implemented** · `routes/media.py` lists `/api/media/document-artifacts` with optional `project_id` or `thread_id`, never both. Uses active uploaded/generated rows, enabled Project links and thread links. Keys include artifact type and ID. | **Implemented** · `LibraryView` projects All and Documents via `libraryResourceProjection.ts` and `DocumentsView`. Preserves source family, ID, origin and scope metadata. | **Implemented** for account-wide reads on admitted profiles · `ScoutLibraryService` validates family, source ID, count and paging. `ArtifactsView` presents partial results separately from errors. | S1 must carry the typed source reference and preserve provenance. Bounded or failed lists cannot prove absence. No new copy, upload or note promotion. |
| Root document read | **Implemented** · `routes/media.py:get_document_artifact` at `/api/media/document-artifacts/{artifact_id}?artifact_type=uploaded` or `generated`. Filters deleted rows and multi-user owner. No originating Project/thread argument. Untyped lookup tries generated first. | **Partial** · `WorkspaceInspectorPanel` uses available text or fetches missing detail. Prefers `content`, then `parsed_text`. A supplied mismatched ID is rejected. | **Partial** · `documentText` checks returned ID and type, then selects the same text fields. `ScoutLibraryPreview` displays selectable plain text. | S1 needs a fresh authorized typed read, including scope proof where relevant, and the accepted renderer. Neither cached text nor a matching owner proves scoped access. |
| Thread-linked and uploaded-only reads | **Implemented** · `routes/documents.py` exposes `/api/threads/{thread_id}/documents` with thread checks and `/api/documents/{document_id}?preview=true` for scoped uploaded detail. `routes/media.py` also exposes `/api/media/documents/{document_id}` for uploads. | **Implemented** · Shelf uses the artifact list. `lib/documentContext.ts` uses uploaded-only detail for uploaded tiles and typed detail for generated tiles. | **Partial** · `ScoutThreadDocumentsProbe` reads links. `ScoutDocumentDetailProbe` reads uploaded preview and full text. Its cache belongs to this flow. | A thread summary can refer to generated content. Do not feed an untyped summary ID into an uploaded-only reader. Use the typed Library path for S1. |
| Structured pages, databases and record pages | **Unverified** · Q4 schema, authoritative child identifiers, detail routes, ownership and relationship checks unavailable. No Space Data authority follows from opening a table. | **Unavailable** at mainline · No `StructuredDocument.tsx` or `structuredDocument.ts` at the reported workspace paths. | **Unavailable** at freeze · `ScoutDocumentReader.swift` supplies text pages and a cache. It has no structured page or record renderer. | Verify Q4 root projection for S1. S2 requires authorized child and record traversal, parent return and read-only wide tables. Never derive IDs from row order or labels. |
| Uploaded originals, PDFs and structured attachments | **Implemented** for existing originals · `guardian_api.py:serve_signed_media` handles `/media/{file_path:path}`. `core/media_signing.py` checks path and expiry. Document paths additionally require a live uploaded row and multi-user owner check. **Unverified** for Q4 attachments. | **Partial** · Inspector can open a safe original URL or embed a PDF when text is absent. Generated originals are suppressed. | **Partial** · Library reads document text. Hosted Scout's Library allowlist admits image byte paths, with no equivalent general document-byte grant. | S2 needs evidence for every attachment reference, owner, scope, deletion, expiry and revocation path. No arbitrary URL fallback or credential forwarding. |
| Uploaded and generated images | **Implemented** · `routes/media.py:list_images` uses `/api/media/images` and `?tag=generated`, filtering by scope and deletion. Keep family plus image ID. Signed non-document delivery has no equivalent document-row account recheck in the handler. | **Implemented** · Library requests both families and opens the image viewer. Shelf selection supports Inspector zoom and expansion. | **Implemented** on admitted profiles · Gallery fetches both families, checks HTTPS origin and downsamples bytes for preview. | Preserve existing viewers. A signed URL is neither durable identity nor proof of current Project access. No independent image destination in S1. |
| Saved Widgets | **Implemented** · `routes/saved_widgets.py` requires an account session for `/api/saved-widgets`, `/{widget_id}/revisions` and `/{widget_id}/revisions/{revision}` under that prefix. Owner, widget ID and immutable revision govern reads. | **Implemented** · `SavedWidgets.tsx` lists, selects and checks the returned revision before launch. | **Implemented** on admitted profiles · `ArtifactsView` mounts `ScoutSavedWidgetsView` separately for All and Widgets. `ScoutSavedWidgets` verifies the revision and sandbox envelope. | Preserve existing flows under [ADR-102](../architecture/adr/102-saved-widget-identity-and-revision-boundary.md). Neither promotion nor execution nor Space placement follows from private open. Outside S1–S2. |
| Guardian context and completion | **Partial** · `routes/chat.py` exposes POST `/api/chat/{thread_id}/messages` and POST `/api/chat/{thread_id}/complete`. `context/broker.py` and `core/chat_completion_service.py` govern ordinary retrieval and assembly. **Unverified** for G5. | **Partial** · Open in Thread stages a tile. `GuardianChat` loads and serializes document text on send. This can disclose content. | **Partial** · Existing Guardian message and completion services use the thread runtime. No verified structured selection from Spaces. | S3 only after proof of explicit selection, readiness, authorized retrieval, assembly, execution and provenance. Never invoke the tile or send path on open. |
| Resource mutations | **Implemented** separately · POST `/api/media/upload/document`, POST `/api/media/upload/file`, DELETE `/api/media/documents/{document_id}` in `routes/media.py`. POST `/api/documents/notes` in `routes/documents.py` creates a linked generated document after thread and Project checks. | **Implemented** separately · `DocumentTile` excludes generated documents from download and delete actions and `WorkspaceScratchpadPanel` promotes a note explicitly. | **Unavailable** in the Library document preview. Hosted Library read admission does not permit media mutations. | Exclude all writes, association changes and authoring from the reader. Existing authorized actions stay with their owners. |
| Hosted Rooms and shared Spaces | **Implemented** for distinct Rooms · `routes/hosted_rooms.py`, `/api/hosted-rooms/{room_id}`, `hosted_rooms` and participant records use Room-specific access. No private Spaces persistence is established by this route. | **Implemented** separately · `/rooms/{roomId}` enters `RoomMode`. | **Unavailable** through `SpacesView`. | Outside campaign. No join, participant, publication, capability or federation action on focus. |

## Scope and continuity findings

- **Guardian.** [Media routes](../../guardian/routes/media.py) apply a router credential check and resolve [request scope](../../guardian/core/dependencies.py). Multi-user list checks bind the authenticated account and validate explicit Project or thread scope. The detail handler accepts type and ID but no scope argument, so a client breadcrumb cannot prove continued Project membership. A linked artifact may have a different direct Project. The separate alias lookup at `GET /api/media/resolve` checks Project and asset visibility. Its `media_assets` ID cannot replace the typed document ID. Require authoritative relationship evidence instead of comparing one metadata field. Single-user compatibility is a separate posture under [ADR-005](../architecture/adr/005-runtime-mode-and-account-boundary-invariants.md).
- **WebUI.** [AppShell](../../frontend/src/components/persona/layout/AppShell.tsx) owns the session-scoped [selection](../../frontend/src/features/workspace/workspaceSelection.ts). [LibraryView](../../frontend/src/components/library/LibraryView.tsx) and Documents invoke [useWorkspaceState](../../frontend/src/features/workspace/state/useWorkspaceState.ts) through `cfy:workspace:open`. Its targets are Documents and Guardian. That path can populate `cfy.documents` and navigate away from Library. [WorkspaceDrawer](../../frontend/src/features/workspace/components/WorkspaceDrawer.tsx) also accepts Shelf selection. [Inspector](../../frontend/src/features/workspace/components/WorkspaceInspectorPanel.tsx) cancels superseded fetches but may skip loading when text exists. Preserve preview. Keep focused navigation separate from the drawer preference, document cache and chat [SessionSpine](../../frontend/src/state/session/SessionSpine.ts).
- **Scout.** At the freeze, `Models/ScoutAppRoute.swift` defines `ScoutNavigationState.activate`. `Views/GuardianChatView.swift` owns it and retains visited route layers. Sidebar selection can clear the navigation stack. The Dock only offers Guardian, Projects and Library. Projects opens the sidebar. [ArtifactsView](../../mobile/scout-ios/Scout/Views/ArtifactsView.swift) dismisses preview when inactive and reloads on reactivation. Return needs explicit proof even with retained layers. Preserve the borderless canvas, reading width, transient chrome, composer and Dock geometry.
- **Scout reads.** [ScoutLibraryService](../../mobile/scout-ios/Scout/Services/ScoutLibraryService.swift) checks cancellation, account generation and response bounds. [ScoutDocumentReader](../../mobile/scout-ios/Scout/Services/ScoutDocumentReader.swift) splits text into at most 8 KiB per page. These are display chunks, not canonical child pages. The separate thread-detail cache keys connection, generation, credential selection and URL. Cache hits cannot establish fresh authorization. [ScoutRequestAuthentication](../../mobile/scout-ios/Scout/Services/ScoutRequestAuthentication.swift) selects connection-bound local key or account credentials and hosted ingress where required. [Hosted transport](../../guardian/core/scout_account_transport.py) admits specific requests. The frozen client and [Air account policy](../../guardian/core/scout_air.py) limit Air reads to Projects, threads and messages. Library media and widget reads are **unavailable on that Air path**. Do not widen the allowlist for Spaces.
- **Cognitive boundary.** Under [ADR-089](../architecture/adr/089-open-ended-project-knowledge-and-bounded-document-recall.md), uploaded broker eligibility requires ready embeddings among other checks. Visibility, index readiness, selection, retrieval, injection and citation are separate. Existing [document tile serialization](../../frontend/src/lib/documentContext.ts) proves none of the Q4 selection semantics. G5 compatibility remains open.

## Smallest candidate after the gate

1. **Resolve the dependency.** Obtain the accessible accepted Q4 SHA, branch or checkout, acceptance receipt, outstanding defects and revision-bound G4 and G5 evidence. Compare its ancestry and changed paths with the mainline above. Inspect `docs/architecture/structured-content-contract.md`, the renderer and adapter, Guardian view/store and cognitive selection paths at that revision. Verify typed root reads and account, Project and revocation checks before admitting presentation. Missing G5 evidence alone need not block independently accepted G4 work.
2. **S1, one authorized root.** Offer a separate **Open in Spaces** action from Library. Carry the existing source family and canonical ID with the originating connection, account and applicable scope in transient client state. Reauthorize, match type and ID, and display one supported document with provenance. WebUI should host the accepted canonical renderer. Scout should consume the same authorized projection through a verified native presentation path. Swift text pagination alone cannot establish structured rendering parity. If Q4 supplies no compatible native path, keep that capability blocked. Preserve normal preview and allow return to the originating selection, filter, scroll and focus without losing the thread or draft.
3. **Prove interruption safety in S1.** Reject older loads after a second open, back navigation, account or endpoint change. Clear stale content on denial, deletion, revoked links or scope change. Distinguish unavailable content from empty results. Verify that open and return issue no content mutation, copy, ownership change, Space or Room creation, publication, grant, indexing, cognitive selection or chat submission. No new persistence or assistant state.
4. **S2–S5.** Prove child, database record and attachment navigation individually in S2. Gate contextual Guardian interaction separately in S3. Extend return and session recovery in S4. Revalidate the complete journey on each admitted client and profile in S5. Keep shared Space governance and release qualification independent.

## Evidence to revisit

Inspected test sources, without executing them:

- Guardian · [artifact linkage](../../guardian/tests/test_document_artifact_listing.py), [media scope](../../tests/routes/test_media_account_scope.py), [signed expiry](../../tests/core/test_media_signing.py), [Scout route admission](../../tests/identity/test_scout_account_transport.py).
- WebUI · [Library](../../frontend/src/components/library/LibraryView.test.tsx), [Inspector](../../frontend/src/features/workspace/__tests__/WorkspaceInspectorPanel.test.tsx), [invocation](../../frontend/src/features/workspace/__tests__/WorkspaceInvocation.test.tsx), [shell](../../frontend/src/components/persona/layout/__tests__/AppShell.test.tsx).
- Scout · [Library](../../mobile/scout-ios/Tests/ScoutTests/ScoutLibraryTests.swift), [reader](../../mobile/scout-ios/Tests/ScoutTests/ScoutDocumentReaderTests.swift) and freeze-only `mobile/scout-ios/Tests/ScoutTests/ScoutDockNavigationTests.swift`. Inspect freeze-only paths with `git show 15e3732dd17ed7009744575249e0cc386a6132f7:<path>`.

These tests cover existing components and policies only. The proposed focused journey, integrated renderer, active-session continuity and absence of cognitive side effects still need proof.

## WebUI convergence evidence · 2026-12-14

The HOLD statements above record the original S0 inspection. The Spaces
and Structured Content branches share Q4 (`375fb151e`). S3-B reconciles
the S2 tip (`708e81327`) with the Q5B tip (`7aa1082f4`).

- **S1 and S2.** The [browser regression](../../frontend/src/e2e/structuredDocument.mjs)
  exercised the Library, Inspector and private focused activity with original
  and independently restored v12 content. Desktop and narrow visits preserved
  canonical nested and record identities, keyboard return and the Library
  filter. The registered session retained its unsent draft. Retired reads
  and downloads did not take over subsequent visits. The browser verified
  the PDF bytes and occurrence name and kept an excluded file unavailable.
- **Proof scope.** This development fixture used real Guardian media and
  Project routes with a development credential and an in-memory SessionSpine.
  The focused interaction issued only reads. It did not exercise authenticated
  chat or durable draft recovery.
- **Q5A and Q5B.** A separate [authenticated trial](../../tests/services/test_structured_content_deployed_runtime.py)
  used the internal qualification profile, controlled Notion and model
  transports, real workers, PostgreSQL, Redis and Chroma. The Inspector
  changed one document's durable Project permission. Ordinary Project chat
  included bounded evidence after indexing and source disconnection, then
  excluded it after withdrawal. The focused renderer shares that control.
  Its record-specific selection is covered by a component test.

A focused visit does not bind a document to a completion. Request-bound
invocation is still missing. Access to unindexed content for a single turn
is deferred. No Scout, GD-04, public deployment or release approval follows.

## WebUI follow-through · S3-D · 2026-12-14

The S3-B finding above records the earlier boundary. S3-C added governed
[request-bound consideration](../architecture/document-recall-contract.md#one-selected-structured-document--s3-c).
S3-D exposes it from the current focused document through the existing
Guardian session and composer. A reader can review and remove the target
before submitting one plain Project question. Opening a document, enabling
durable access and selecting evidence remain three separate actions.

The [internal browser proof](../architecture/structured-content-contract.md#focused-document-consideration--s3-d--2026-12-14)
covers a nested record, draft preservation, readiness, removal, reselection,
selected and ordinary turns, insufficient evidence and withdrawal. The
Inspector retains its reading and durable access controls. S4 continuity
and S5 integrated qualification remain gated. No Scout, GD-04 or release
approval follows.

## WebUI follow-through · S4 · 2026-12-14

[Return to document](../architecture/library-projects-spaces-product-surface-contract.md#return-to-the-focused-document--s4--2026-12-14)
resumes the focused visit from its owning Guardian conversation. AppShell
holds the return destination in memory. The focused reader checks current
access before restoring position. SessionSpine still owns the active tab and
draft. Returning never enables indexing or requests another completion.

S5 remains the integrated qualification gate. Persistent Spaces, cross-device
resumption, an alongside chat panel, unindexed access and document authoring
remain deferred. GD-04 and production release remain on hold.

## WebUI closure · S5 · 2026-12-14

The [integrated qualification](../architecture/structured-content-contract.md#spaces-integrated-qualification--s5--2026-12-14)
closes the private WebUI foundation with explicit limitations. Earlier gate
statuses above describe their respective revisions. The qualifying profile
did not admit the browser Stop request. A controlled cancellation terminal
verified observation only.

The foundation remains one existing document, one in-memory reading activity
and one compatible Guardian conversation. Authoring, an alongside panel,
unindexed or multi-document selection, retrieval improvements beyond the
first 128 passages, exhaustive long-document review, persistent resumption
and cross-device continuity remain deferred. Obsidian, Scout, hosted Rooms
and federation remain separate. Live Notion, live model behavior, production
attachment origins and import interruption recovery, packaging and protected
post-conversation portability remain unqualified. GD-04 and production
release remain on hold.
