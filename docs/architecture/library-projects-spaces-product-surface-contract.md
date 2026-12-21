# Library, Projects, Spaces, and Product Surface Contract

> Classification: architecture contract / product-surface ontology  
> Status: user-approved product direction; runtime implementation remains unproven  
> Last updated: 2026-12-14 — Focused structured reading and explicit Guardian access

## Purpose

This contract defines how Codexify should distinguish personal resources, private work, shared experiences, and social/network context without turning presentation containers into new authority boundaries.

It refines existing architecture rather than introducing a parallel Space model:

- [Product Lanes and Boundaries](./product-lanes-and-boundaries.md) owns the stable product-program vocabulary.
- [ThreadSpace Integration Blueprint](./threadspace-integration-blueprint.md) defines a canonical Space as an interactive application or community container on the ThreadSpace network plane.
- [ADR-045: Space Participant Resolution Model](./adr/045-space-participant-resolution-model.md) governs future Space roster, participant, role, capability, trust, and presence semantics.
- [Hosted Room and Sovereign Node Participation Contract](./hosted-room-sovereign-node-contract.md) preserves the distinction between a shared meeting surface and participant-owned intelligence.
- [Data and Storage](./data-and-storage.md) remains the storage-authority map.

This document does not widen current Beta support, create schema, add routes, rename existing runtime objects, or claim that Library or Spaces are implemented.

## Product surface model

Codexify should present four primary user-facing product concerns:

| Surface | User question | Architectural role |
|---|---|---|
| **Guardian** | What can I ask, understand, or do? | Conversation, reasoning, and governed action within authorized scope. |
| **Library** | What resources can I find and organize? | Discovery and organization of resources the user owns or may access. |
| **Projects** | What am I working on? | Existing organizational and authority scope for work, knowledge, and retrieval. |
| **Spaces** | Where can I focus on a resource or enter a shared environment? | Product destination for focused interaction with content, artifacts, and governed interactive environments. |

The [Workspace Inspector](./codexify_workspace_surface_spec_v_1.md) provides a contextual preview of the current selection. Opening the item in Spaces for sustained interaction should be a separate user choice.

**ThreadSpace is the network substrate, not a required primary navigation label.** It is the network plane that lets HomeBases, Spaces, people, nodes, invitations, presence, and capability endpoints resolve across authorized boundaries. A client may expose ThreadSpace diagnostics or topology views without forcing the word `ThreadSpace` into ordinary product navigation.

People and Contacts remain first-class relationship concepts, but they may be reached through the Spaces/HomeBase surface instead of requiring a permanent global navigation button.

These surfaces may link to the same underlying resource while preserving different authority and disclosure rules.

## Library contract

### Library is a projection, not a new storage authority

**Library** is the canonical user-facing resource surface for Codexify.

It may aggregate or project:

- documents;
- images;
- video;
- audio;
- uploaded files;
- generated artifacts;
- exported or imported resources;
- other future resource classes that have an authoritative backing record.

Library does not replace the canonical storage or ownership model. Postgres, object/file storage, and other governed persistence systems remain authoritative for their respective records and bytes.

A Library entry is therefore a view/reference over an authoritative resource, not a second copy and not a second ownership system.

### Documents and Gallery become Library modes

The current **Documents** and **Gallery** application surfaces should converge into Library presentation modes rather than remain permanent peer application destinations.

The **approved Library taxonomy is four filters**:

| Filter | Contents |
|---|---|
| **All** | The combined authorized resource projection across every supported resource type. |
| **Images** | Uploaded or generated image resources. |
| **Documents** | Uploaded, imported, or generated documents, when supported by authoritative metadata. |
| **Widgets** | Saved interactive resources that have durable, authoritative backing records. |

This four-filter taxonomy supersedes the earlier aspirational list of `Video`, `Audio`, `Generated / Artifacts`, `Collections`, and `Imports` as *filters*. That earlier vocabulary remains useful product direction, but it is not the approved taxonomy and several of those entries were not resource types at all.

Two consequences follow directly from the approved taxonomy:

- **`Generated / Artifacts` is not a filter.** Origin is provenance, not a resource type. A generated image is an **Image**; a generated document is a **Document**. See [Resource type and origin](#resource-type-and-origin).
- **Widgets is a real filter with an honest empty state.** It is approved as product direction, but no authoritative Widget backing record or listing mechanism exists yet. It must render as *unavailable*, not as a fabricated or synthesized list. See [Widgets remain unavailable](#widgets-remain-unavailable).

Future expansion toward video and audio is deferred until those classes have authoritative source records; it is not authorized by this taxonomy.

A visual Gallery remains useful as a Library view. Document-oriented list/editor experiences remain useful as Library views. The contract removes the need for each media class to become its own top-level application.

### Resource type and origin

**Resource type** and **origin** are independent axes. Conflating them is the specific failure this taxonomy prevents.

- **Resource type** answers *what kind of resource is this* and is the only thing a Library filter may select on. The approved types are `image`, `document`, and (once authoritative records exist) `widget`.
- **Provenance** answers *how this record entered the system* and is preserved independently of the resource type. The proven values are `uploaded`, `generated`, `imported`, and `unknown`.

Rules:

1. A filter may select on resource type. A filter must not select on provenance.
2. Classification must follow authoritative source metadata, never presentation heuristics, file extensions, or URLs.
3. A record whose authoritative metadata cannot establish its resource type is **not** silently coerced into a type. It is surfaced as incomplete rather than misfiled.
4. Provenance must survive every projection and presentation path unchanged.

**Provenance must be proven, never inferred from storage location.** A row living in an
"uploaded" source table proves which table it came from; it does not prove a user uploaded it.

5. Provenance is read only from authoritative provenance metadata. Anything absent, blank, or unrecognised stays **`unknown`**.
6. `imported` is assigned only when authoritative metadata explicitly says so.
7. Provenance is **never** inferred from a filename, URL, MIME type, or which filter returned the record.
8. Source family and provenance are separate fields. Family identity is never collapsed into a provenance claim.

### Resource identity across source families

Canonical resource IDs originate from **separate source tables** and are only unique within their own source family. The same raw ID can legitimately exist in an uploaded table and a generated table simultaneously, and the backend already carries legacy records in that state.

Therefore:

1. A presentation key must be **source-family qualified**. A raw ID alone is never a presentation identity.
2. The **canonical source ID must be preserved separately and unchanged** from its authoritative source. Qualification is a presentation concern and must not rewrite, renumber, or replace canonical identity.
3. **Cross-source deduplication by raw ID alone is prohibited.** Two records that share a raw ID from different families are two distinct resources.
4. Deduplication is permitted only within one source family, and only against an identical qualified key.

### Authorized scope

Library is a read-only projection over authorized sources.

1. Every source request must carry the **same** selected Project/thread scope. A projection that silently mixes scopes is not an authorized projection.
2. Account scope comes from the **existing authenticated transport**. Library must not accept, derive, or forward a client-supplied user identity.
3. Library must reuse existing authenticated transports and must not introduce a parallel or unauthenticated request path.
4. Project/thread scope continues to be exactly one of: a project, a thread, or unscoped — matching the existing Documents scope contract. The Documents endpoint rejects simultaneous `project_id` and `thread_id`, and Library must not work around that contract.
5. A filter must request **only** the sources that can contribute to it. Borrowing unrelated sources to populate a filter is both wasteful and a disclosure risk.
6. Library performs **no mutation**. Upload, delete, preview, and Workspace behavior remain owned by their existing surfaces.

### Completeness

Library must never present an incomplete result as a complete one.

Each contributing source reports one of five outcomes:

| Outcome | Meaning |
|---|---|
| **complete** | Proven exhausted, non-empty. |
| **empty** | Proven exhausted, zero records — an authenticated, authoritative zero. |
| **bounded** | Reached the request limit, so the source may be truncated. |
| **uncertain** | Response metadata was malformed, missing, or self-inconsistent, **or** authoritative records were rejected. |
| **failed** | The request itself failed. |

Rules:

1. Only `complete` and `empty` assert coverage. Every other outcome states what could not be established.
2. A **malformed response is not an empty response.** A missing or non-array result field, a missing/invalid count, or a count that disagrees with the returned list must never be read as a genuine zero.
3. A **missing count is not a zero count.** Without consistent count metadata a source cannot prove what it returned, so it is `uncertain`.
4. **Rejected authoritative records make coverage incomplete.** If records cannot be projected, the source is not fully represented even when the response was otherwise well-formed.
5. A combined filter (`All`) is complete only when every contributing source reports `complete` or `empty`.
6. The projection must state **which** sources were incomplete and why.
7. A source failure must degrade that source only. It must not discard the results of other sources, and it must not be absorbed into an apparently complete result.

### Unsupported versus empty

"We could not look" and "we looked and there is nothing" are different claims and must not
share a representation.

1. A filter with **no authoritative source at all** reports coverage as **unavailable**, and never as complete.
2. An **authoritative empty** result is a `complete` claim backed by a source that actually answered.
3. Unavailability must not be expressed as a complete empty result, because a consumer would reasonably read that as "checked, nothing there."
4. An unavailable filter issues **no** source requests; it must not borrow unrelated sources to produce a list.

### Widgets remain unavailable

**Widgets** is an approved filter, but its capability is **unproven**. No authoritative Widget backing record, persistence mechanism, or versioned listing endpoint exists.

Until one does:

1. Library must not invent a Widget persistence or listing mechanism.
2. The Widgets filter must report discovery as **explicitly unavailable**, with a stated reason.
3. Widgets must never be synthesized, inferred, or derived from unrelated records — including GenUI or chat-message artifacts — to fill the filter.
4. Persisting, versioning, and listing saved Widgets requires a separate approved architecture-impact task.

That separate task has now produced a **proposed** architecture:
[ADR-102](./adr/102-saved-widget-identity-and-revision-boundary.md) and the
[Saved Widget Contract](./saved-widget-contract.md) define what a **Saved
Widget** is, how it is classified, how it is owned, how it is revised, and how
it is invoked.

A proposal does not change availability. The rules above continue to govern
until an implementation lands **and** is proven:

- The Widgets filter remains **unavailable**, with a stated reason.
- No synthetic listing is permitted, and no chat-message scraping is permitted
  to populate the filter.
- `All` must not claim complete coverage of an unavailable source.
- An unavailable filter is never represented as a complete empty result.

The Saved Widget contract also settles the naming collision this contract
carries: a **Saved Widget** is a durable account-owned revisioned program
promoted out of Guardian Chat, whereas a **Widget / Space Module** below is a
declarative composition primitive placed inside a Space. The approved Widgets
**filter** selects Saved Widgets. Space installation of a Saved Widget is not
authorized and is out of scope.

### Library invariants

- Library view state must not redefine resource ownership.
- Library grouping or collections must not silently move, duplicate, or re-scope canonical resources.
- Search/index state remains derived and must not become canonical content authority.
- Linking one resource into multiple Projects or Spaces must preserve one authoritative identity where the underlying resource model supports it.
- Presentation type does not imply disclosure. An image being visible in the owner's Library does not make it visible in a Space.
- Provenance must survive transitions between Library, Project, and Space surfaces.
- Presentation identity must be source-family qualified; canonical source IDs are preserved unchanged.
- Cross-source deduplication by raw ID alone is prohibited.
- Every source request carries the same selected Project/thread scope and the same authenticated account scope.
- An incomplete projection must never be presented as complete; see [Completeness](#completeness).
- Library performs no mutation. Upload, delete, preview, and Workspace behavior remain owned by their existing surfaces.

## Project contract

A **Project** is primarily inward-facing.

Projects organize work, retrieval scope, context, tasks, documents, and conversations around something the user is doing.

A Project may consume or reference Library resources. It may later contribute explicit resources to a Space. Neither operation makes the Project itself a social or network authority.

Project membership, retrieval scope, and workspace context must not be inferred from Space membership.

## Private focused interaction within Spaces

**Spaces** names the product destination. A user may work privately with an existing authorized resource there without creating or entering a canonical **Space**. The resource retains its canonical identity, provenance, and ownership. Existing account and Project boundaries still apply. The client may use existing presentation and navigation state to track the current view and return path. That state confers no authority and requires no new persistence model.

Opening a resource privately creates no Space record, Room, participant relationship, publication, resource copy, Project membership, capability grant, or cognitive-access grant.

Guardian may appear alongside the resource through existing governed interaction mechanisms. Viewing the resource does not authorize indexing, retrieval, or inclusion in model context. Cognitive use requires separate, explicit selection and Guardian authorization. Guardian retains authority over the conversation, retrieval, and execution. Spaces adds no separate conversation runtime, assistant state, retrieval policy, or execution authority.

Native document and database presentation is the initial design target. Displaying a database does not create Space Data. Other content and interaction types remain future possibilities without implementation commitments. This contract makes no claim of runtime or release support.

### WebUI evidence · 2026-12-14

S1 (`80fc4bbe7`) opens an eligible structured Library document in a private
focused activity. The Library stays mounted. Returning restores the originating
filter and keyboard focus. A change of account, endpoint or discovery scope
invalidates the activity. Browser history carries a presentation marker only.

S2 (`708e81327`) keeps page, database and record visits in that activity.
Back restores the activating link and its position. A record opens its existing
native page. Guardian resolves relationships within the verified snapshot.
The client rechecks the scoped Library origin and, for a thread, requires the
current page and attachment owner to remain listed there. An unavailable
occurrence stays unavailable. Retired reads cannot replace the active view or
start a late download.

The [shared renderer](../../frontend/src/features/workspace/components/StructuredDocument.tsx)
can display the [explicit Project control](./structured-content-contract.md#q5b-explicit-guardian-access)
when Guardian advertises it. Reading, opening links, downloading and returning
leave permission unchanged. Only deliberate selection changes durable access.
Neither a visit nor that permission selects a source for a particular completion.
S3-C adds the [request-bound backend selection](./document-recall-contract.md#one-selected-structured-document--s3-c)
for an eligible, ready document in the internal qualification profile.
At the S3-C boundary there was no focused control.

### Ask Guardian from a private document · S3-D · 2026-12-14

In the internal Structured Content profile, the focused reader offers
**Ask Guardian** for the page, database or record currently displayed.
Opening a link changes the displayed target. It does not select any evidence.
A visit never includes the navigation stack, snapshot, attachments or related
records by implication.

First open a conversation in the document's Project in Guardian. With no
compatible conversation, the reader stays open and explains the prerequisite.
The action checks the Library scope, thread and document access again. It
returns to the existing session tab and its draft without creating a thread,
changing provider or starting a completion.

The composer shows one title and Project for this question. **Remove** clears
only this choice. Other authorized context can still contribute. The
[recall contract](./document-recall-contract.md#focused-handoff--s3-d)
governs submission and attribution. Return-to-reader refinements and
cross-session continuity remain outside this interaction.

### Return to the focused document · S4 · 2026-12-14

AppShell retains the Library origin and the focused visit trail during an
explicit **Ask Guardian** handoff. The reader supplies canonical IDs, table
offsets, scroll positions and the links actually followed. The destination
comes from that visit, never a model response, ranked result or attachment.
The active account, runtime configuration, Project, thread and session tab
bound the handoff. A changed owner or a newer activity retires the old return.

**Return to document** opens the existing reader over the owning conversation.
It clears an unsent selection and keeps the draft. A send already in progress
continues through its existing receipt and attempt lifecycle. The same mounted
Guardian chat observes that attempt. No completion event changes the view.
**Back to Guardian** resumes that conversation. Only a fresh **Ask Guardian**
can select a document again. **Back to Library** restores the originating
scope and category, then returns keyboard focus and scroll to the originating
tile when still available.

Restoration checks the current Library query, Project membership and the
resolved relationships on the saved pages before showing the destination.
A failed read steps back to a surviving ancestor. If the root is unavailable
the reader explains the failure and offers Library return. The return retains
no document body, permission, draft copy or new persisted session data. It
ends with the workspace activity. Reload, crash and cross-device recovery
remain outside this contract.

## Space contract

A **Space** is primarily outward-facing: a user-controlled shared environment that selected people can enter and experience.

The existing ThreadSpace definition remains canonical: a Space is an interactive application or community container with a declarative manifest, admission policy, capability set, and Room directory.

Private presentation cannot bypass the rules for participant-bearing, shared, published, or federated Spaces. All applicable HomeBase, Room, admission, participant resolution, publication, capability, revocation, and federation requirements remain in force, including the participant boundaries in proposed [ADR-045](./adr/045-space-participant-resolution-model.md).

This contract makes the intended experience breadth explicit. A Space may present as:

- a site or rich publication;
- a blog or journal;
- a forum or community;
- a mini application;
- a live-event or streaming surface;
- a collaborative workshop;
- a company, team, or family portal;
- an interactive exhibition;
- an immersive or VR environment;
- a front door to explicitly exposed tools or services on a user's node.

These are presentation/application forms of a Space, not separate identity or authority classes.

### Space composition model

A Space is a user-composable environment, not only a folder or chat container.

A Space may contain or reference:

- **Pages** — authored presentation surfaces;
- **Widgets / Space Modules** — reusable drag-and-drop interface modules;
- **Space Data** — structured logical tables and records scoped to the Space;
- **Rooms** — optional bounded collaboration and authorization subcontexts;
- **Chats / Conversations** — conversational surfaces, commonly bound to a Room;
- published Library resources;
- participant and presence surfaces;
- capability endpoints and tool bindings.

A simple Space does not need to expose every layer. Product UI should reveal structure when it becomes useful rather than forcing ceremonial nesting on every user.

A conceptual shape is:

```text
ThreadSpace                         network substrate
  HomeBase                          personal network root
    -> linked / owned / joined Spaces

Space
  Pages
    Widgets / Space Modules
  Rooms (optional visible structure)
    Chats / Conversations
    room-scoped widgets
  Space Data
  Library references
  Capability bindings
```

The backend remains graph-shaped. This hierarchy is a useful presentation model, not permission inheritance.

### Pages and website presentation

A **Page** is an authored presentation surface inside a Space.

A Page may combine:

- scoped HTML content;
- scoped CSS;
- Codexify design tokens;
- Widget placements;
- bindings to Space Data;
- published Library resources;
- Room or Chat surfaces;
- explicitly granted capability endpoints.

This permits a Space to present like a conventional website without turning website presentation into a separate product or authority system.

Owner-authored or explicitly installed HTML/CSS is **Space content**, not ambient executable authority. Page rendering must preserve a governed boundary:

- HTML must pass the applicable sanitization/content policy;
- CSS must be scoped so it cannot restyle the Codexify shell or unrelated Spaces;
- external assets and origins must follow explicit CSP / allowlist policy;
- a remote projection or manifest must not become trusted merely because it contains HTML/CSS;
- JavaScript or equivalent executable code is not granted by Page authorship and requires a separately governed install/sandbox/capability contract.

### Widgets / Space Modules

A **Widget** is the user-facing composition primitive for reusable Space functionality. Architecture may describe the same primitive as a **Space Module** when a distinction from operating-system widgets is useful.

> **Naming boundary.** A Space **Widget / Space Module** is a *composition* primitive declared inside a Space. It is
> not the same thing as a **Saved Widget**, which is a durable, account-owned, revisioned program promoted out of
> Guardian Chat under [ADR-102](./adr/102-saved-widget-identity-and-revision-boundary.md) and the
> [Saved Widget Contract](./saved-widget-contract.md). The approved Library **Widgets** filter selects Saved Widgets.
> A Saved Widget has no Space placement semantics in the current architecture, and installing one into a Space is not
> authorized.

A Widget should be declarative and may name:

- an approved renderer or module type;
- layout metadata;
- Space Data bindings;
- Library/resource bindings;
- Room or Chat bindings;
- required capabilities;
- participant or visibility constraints;
- presentation configuration within bounded tokens.

Candidate Widgets include Chat, Forum, Feed, Gallery, Documents, Table, Cards, Calendar, Form, Poll, Whiteboard, Presence, Stream, Guardian, Mini App, and governed Tool surfaces.

Users should be able to place and arrange approved Widgets through drag-and-drop composition.

Widget placement is not authorization. A Widget that declares a capability requirement cannot grant that capability to itself.

### Rooms and Chats

A **Room** is a bounded collaboration, authorization, and disclosure context inside a Space.

A **Chat** is a conversational surface or Widget backed by one or more canonical Conversations.

Rooms and Chats are therefore related but not synonymous:

- a Room may contain one or more Chats;
- a Room may contain non-chat Widgets such as files, whiteboards, streams, or tools;
- a simple Space may present a default Chat without forcing the user to manage a visible Room hierarchy;
- implementation may bind that default Chat to a root/default Room when the authorization model requires a Room boundary;
- introducing additional Rooms should be driven by the need for different membership, capability, disclosure, or organization boundaries.

The normal user should not need to traverse `Space -> Room -> Chat` merely to speak. Room structure may remain implicit until it has product value.

### Space Data and composable tables

A Space may own **Space Data**: structured application data presented to the user as composable logical tables.

Space Data should be backed by canonical Postgres state but should **not** initially create arbitrary user-controlled SQL tables or permit raw DDL.

The logical model should support at least:

- table / collection identity;
- schema version;
- typed field definitions;
- constraints and validation metadata;
- records / rows;
- indexes or query hints where safely supported;
- provenance and creator/updater identity;
- Space, Room, participant, and capability scope;
- versioned schema mutation.

The exact physical storage strategy remains an implementation/ADR decision. A metadata-defined schema with governed relational and/or JSONB row storage is a candidate; this contract does not freeze that choice.

One logical table may drive multiple Widgets without duplicating the data:

```text
Events
  -> Table
  -> Calendar
  -> Cards
  -> Form
  -> Map (when a governed location field exists)
```

Space Data must not become a route to arbitrary SQL execution, cross-Space reads, schema escape, or ambient database authority.

### Site is a Space presentation

A **Site** should be treated as one possible published presentation of a Space rather than a competing top-level authority model.

A Site may publish selected Space Pages, navigation, Widgets, Space Data views, and resources under an explicit publication policy. The same Space may contain private or member-only Pages that are not part of the Site.

A Space may have no site presentation, one site presentation, or multiple bounded presentation modes over the same authorized Space resources.

Publishing a Site must not imply that the entire Space, its Rooms, its participants, its private Library references, its private Space Data, or its mounted capabilities are public.

### Spaces are not Projects

A Project and a Space may be linked, but they answer different questions:

- **Project:** what am I working on?
- **Space:** what am I intentionally exposing or sharing with others?

A user may publish selected Project outputs into a Space without exposing the Project's complete retrieval corpus, task state, memory, private conversations, or working files.

### Spaces are not ambient network access

A Space may expose tools or services hosted on the owner's home network or another authorized node, but membership must never become generic LAN, filesystem, process, microphone, camera, or device access.

The governing model is capability exposure:

```text
Node capability
  -> explicitly advertised
  -> explicitly granted to Space / participant scope
  -> invoked through governed adapter or command boundary
  -> receipt / provenance returned
```

Capability advertisement is not authorization.

Space membership is not authorization to every advertised capability.

A capability grant is not permission to enumerate unrelated network services.

Infrastructure or vendor integration must not silently become the owner of Space identity, participant identity, content, or capability policy.

## Relationship to ThreadSpace

ThreadSpace is the network plane through which HomeBases, Spaces, people, participants, invitations, presence, and remote nodes may be discovered or reached under explicit policy.

ThreadSpace is **not** a required product-navigation destination. **Spaces** is the ordinary user-facing doorway into this networked experience.

The diagram covers the shared environment reached through Spaces. Private focused interaction does not require this hierarchy.

```text
People / Contacts / Nodes
          |
      ThreadSpace                  network substrate
          |
       HomeBase                    personal root / network namespace
          |
        Spaces
      /    |      \
   Pages  Rooms   Capability endpoints
     |      |
  Widgets  Chats
     |
 Space Data / Library bindings
```

HomeBase may link to Spaces hosted by other Vaults; visual nesting must not imply local ownership or hosting.

The authoritative model remains graph-shaped. Visual containment must never imply ownership, hosting, trust, authority, or permission.

## Resource movement and publication

Codexify should prefer explicit references and publication records over hidden copying.

Examples:

### Use a Library item in a Project

```text
Library resource
  -> Project reference / work context
```

The resource remains owned by its authoritative source. The Project gains only the scoped relationship needed for work.

### Publish a Library or Project output into a Space

```text
Library resource or Project output
  -> explicit publish/share action
  -> Space-visible resource reference
  -> participant capability / disclosure policy
```

Publication must record what was exposed, to which Space or Room, under which visibility/capability posture, and how revocation is represented.

### Expose a node-hosted tool to a Space

```text
Node service/tool
  -> governed capability endpoint
  -> Space-scoped grant
  -> participant invocation
  -> execution receipt / artifact
```

No step grants ambient access to the node.

## Mobile and application navigation consequences

This contract supports a simpler primary product information architecture.

When the relevant surfaces exist, a compact client may converge toward:

```text
Guardian | Library | Spaces | Me
```

This is a product-direction target, not a claim about current routes. A later usability study may justify another permanent destination, but ThreadSpace itself should not be added merely because it is an architectural term.

The Spaces surface may organize:

```text
HomeBase
Your Spaces
Joined Spaces
Recent Rooms
Recent Chats
People / Contacts
Explore / Discover
```

Consequences:

- Documents and Gallery can converge under Library.
- ThreadSpace remains substrate/protocol vocabulary rather than consuming a scarce navigation slot.
- People and Contacts can remain readily reachable inside Spaces/HomeBase without requiring a permanent global button.
- Server status, diagnostics, settings, and account administration do not need permanent peer navigation slots in ordinary user mode.
- Projects remain available as work context and may be entered from Guardian, Library, workspace navigation, or other Project-aware surfaces rather than requiring the same global-navigation posture as Spaces.
- Spaces, Rooms, Chats, People, and discovery should not appear implemented or release-supported until their own runtime, authorization, privacy, and proof gates are satisfied.

## Authority invariants

1. Library is not a new persistence authority.
2. Project containment is not social membership.
3. Space membership is not access to every Room, Project, Library item, conversation, or capability.
4. A Site is a presentation of explicitly published Space state, not automatic publication of the Space.
5. Capability advertisement is not capability authorization.
6. Capability authorization is scoped; it is not ambient node or network access.
7. Contact, Participant, Account, Node, Space, Room, Project, and resource identity remain distinct.
8. Host authority is not identity authority.
9. Vendor integration does not gain implicit ownership, observation, recording, or disclosure rights merely because a capability is used.
10. Publication, invitation, acceptance, execution, and completion remain distinct events.
11. Revocation must fail closed for future access; it must not be represented as retroactive erasure of information already disclosed.
12. Page HTML/CSS is presentation content, not authority, and must remain scoped to its governed rendering boundary.
13. Widget placement or visibility does not grant the Widget new data, Room, participant, or capability authority.
14. Space Data must not expose raw SQL/DDL authority, cross-Space reads, or schema escape merely because a user can compose tables.
15. Room structure may be hidden in simple product flows, but hiding it must not erase the authorization/disclosure boundary it represents.
16. ThreadSpace is network substrate; using **Spaces** as the product label must not collapse or centralize ThreadSpace authority.
17. Current release truth remains governed by [00 Current State](./00-current-state.md).

## Implementation sequence

This contract is actionable, but implementation should remain staged.

### Stage 1: Library presentation convergence

- Establish the approved four-filter taxonomy: **All, Images, Documents, Widgets**.
- Introduce a Library product surface over existing document/media/artifact sources.
- Classify resource type independently from provenance, using authoritative source metadata only.
- Assign provenance only when authoritative metadata proves it; unknown stays unknown.
- Use source-family-qualified presentation keys; preserve canonical source IDs unchanged.
- Request only the sources a filter can consume; an unsupported filter issues no requests.
- Apply one identical Project/thread scope and one authenticated account scope to every source request.
- Report per-source completeness so a partial, malformed, or bounded result is never presented as complete.
- Distinguish an authoritative empty result from an unavailable one.
- Preserve existing canonical resource IDs and storage authority.
- Make Gallery and Documents Library modes before deleting legacy routes.
- Add migration-safe navigation aliases and explicit compatibility tests.
- Keep search/index state derived.

**Gate:** existing Documents and Gallery workflows remain reachable and resource identity/provenance is unchanged.

**Evidence boundary:** frontend projection tests prove request shaping, reuse of the
authenticated GET transport, and classification behavior against controlled responses. They do
**not** prove server-side authorization, real data completeness, Widget persistence, or UI
rendering. Those require backend and integration tests.

### Stage 2: Shared product navigation convergence

- Align mobile web and Scout around the same semantic application destinations.
- Treat platform-specific navigation as a renderer of one shared information architecture.
- Keep workspace/Project/thread context separate from app-level navigation.

**Gate:** navigation changes do not alter authority, selected Project/thread state, or resource scope.

### Stage 3: Space composition contract implementation

- Reuse the existing ThreadSpace, invitation, participant, Room, Conversation, and capability architecture.
- Define first supported Space, Page, Widget-instance, Room, and manifest persistence through a separately approved architecture-impact task.
- Define the mapping between user-visible Chat Widgets and canonical Conversation/Room authority.
- Define governed HTML/CSS rendering, sanitization, style scoping, and CSP.
- Define publication records and explicit Library/Project-to-Space references.
- Keep unknown renderers and capabilities fail-closed.

**Gate:** Space composition has explicit owner, admission, roster, Page/Widget binding, publication, revocation, Room/Chat mapping, and capability-authority proofs.

### Stage 4: Space Data and Site publication

- Define the logical Space Data table/schema/record model.
- Keep physical Postgres representation governed and migration-safe; do not grant raw DDL or arbitrary SQL.
- Support multiple approved Widgets over one logical data source.
- Define selected-Page Site publication and private/member/public visibility boundaries.
- Prove schema versioning, validation, backup/export, authorization, and revocation.

**Gate:** Space Data cannot escape its Space/Room/participant scope and Site publication discloses only explicitly selected Pages/data/resources.

### Stage 5: Space applications and node capability exposure

- Add governed renderer/application profiles.
- Add explicitly installable or locally approved mini-app/tool adapters.
- Treat arbitrary JavaScript or equivalent executable extensions as a separate sandboxed install class, not ordinary Page content.
- Permit node-hosted capability exposure only through scoped grants and receipts.
- Qualify live-event and immersive/VR surfaces independently rather than treating them as automatic consequences of Space membership.

**Gate:** no Space path creates ambient node/network/database authority or hidden vendor observation.

## ADR impact

This contract refines product-surface ontology and aligns with existing proposed Space architecture. It does **not** supersede ADR-045, ADR-044, the ThreadSpace blueprint, or Hosted Room contracts.

No new ADR is required merely to record this product-surface distinction.

A new or amended ADR is required before runtime work that introduces or changes:

- canonical Library persistence or ownership semantics;
- first-class Space schema or durable Space identity;
- publication/revocation storage;
- capability grant/token registries;
- node-hosted capability execution;
- cross-node Space synchronization;
- public discovery;
- immersive/VR transport or presence semantics;
- Page HTML/CSS sanitization, CSP, style scoping, or executable-extension boundaries;
- Space Widget install, renderer, and capability-binding semantics;
- canonical Space Data persistence, schema mutation, indexing, or query authority;
- raw/custom JavaScript or equivalent executable Space extensions;
- any release-support claim.

## Non-goals

This document does not:

- implement Library;
- delete or rename current Documents/Gallery routes;
- implement Spaces, Pages, Widgets, Sites, Forums, mini apps, Space Data, streaming, or VR;
- permit arbitrary remote HTML/CSS/JavaScript to execute as trusted client code;
- permit arbitrary per-Space SQL/DDL or raw database access;
- create broad home-network access;
- introduce a vendor plugin marketplace;
- make ThreadSpace a central service;
- grant Guardian ambient access to user resources;
- change current Beta support.

## Bottom line

Codexify's product model should remain simple even as its capability ceiling expands:

- **Guardian** is how the user interacts with intelligence and action.
- **Library** is where the user's resources are presented.
- **Projects** are inward-facing work contexts.
- **Spaces** is the destination for private focused interaction with authorized resources and the entry point to HomeBase and governed shared experiences.
- **ThreadSpace** is the network substrate that connects those authorized boundaries; it does not need to be a primary navigation button.
- **Rooms** are optional visible collaboration/authorization subcontexts.
- **Chats** are conversational modules rather than the container around the entire product.

Projects consume or reference Library resources.

Canonical Spaces compose Pages, Widgets, Space Data, Rooms, Chats, selected resources, and selected capabilities.

People enter shared Spaces through explicit relationship, invitation, participant, and authorization boundaries.

The user decides what crosses each boundary.
