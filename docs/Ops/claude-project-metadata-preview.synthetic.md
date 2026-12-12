# Claude Project Metadata Preview — Synthetic Rehearsal

**Status:** metadata-only adapter preview; synthetic records only. This is not
evidence from a Claude account export and does not create or modify Codexify
Projects, threads, documents, or instructions.

## Preview contract

The importer opens only the root `conversations.json` and exact
`projects/<source-id>.json` records. User records, account-memory payloads, and
other export files are excluded before content reads.

The preview recognizes project records only at `projects/<uuid>.json`, where
the payload `uuid` equals the filename stem. A conversation is linked only
when its string `project_uuid` exactly matches one unique recognized project
UUID. Project/chat names are excluded from preview output and never establish
membership. Missing, dangling, or ambiguous project IDs remain unresolved and
increment the warning count.

For the observed project instruction field `prompt_template`, the preview
reports only field name, presence, and character count. It never returns the
instruction text. This does not activate or import instructions.

## Synthetic input and output

Synthetic project IDs:

- `project-source-001`: `prompt_template` present, 30 characters
- `project-source-002`: `prompt_template` empty

Synthetic chat memberships:

- `chat-linked` → exact `project-source-001` match
- `chat-no-membership` → no `project_uuid`
- `chat-dangling-membership` → `project-not-in-export`

Preview result:

```json
{
  "projects": [
    {
      "source_project_id": "project-source-001",
      "source_path": "projects/project-source-001.json",
      "instruction_field": "prompt_template",
      "instruction_present": true,
      "instruction_characters": 30,
      "instruction_text_included": false,
      "record_status": "identified"
    },
    {
      "source_project_id": "project-source-002",
      "source_path": "projects/project-source-002.json",
      "instruction_field": "prompt_template",
      "instruction_present": false,
      "instruction_characters": 0,
      "instruction_text_included": false,
      "record_status": "identified"
    }
  ],
  "chat_memberships": [
    {
      "source_chat_id": "chat-linked",
      "source_path": "conversations.json",
      "source_record_index": 0,
      "source_project_id": "project-source-001",
      "status": "verified_explicit_source_id"
    },
    {
      "source_chat_id": "chat-no-membership",
      "source_record_index": 1,
      "source_project_id": null,
      "status": "unresolved_missing_project_uuid"
    },
    {
      "source_chat_id": "chat-dangling-membership",
      "source_record_index": 2,
      "source_project_id": "project-not-in-export",
      "status": "unresolved_unknown_or_ambiguous_project_uuid"
    }
  ],
  "unresolved_chat_count": 2,
  "warning_count": 2
}
```

## Source-shape limitation

The checked-in adapter fixtures establish a project record with `uuid` and
`prompt_template`, but do not establish conversation membership. Public
third-party observations conflict: a September 2026 report says exported
conversations lack `project_uuid`, while a December 2026 report shows it.
Neither is an Anthropic-published schema contract. Therefore the preview's
exact-ID behavior is tested synthetically, but actual-export availability of
`project_uuid` remains unverified. A real import must keep chats unresolved
when the explicit ID is absent; it must never infer membership from names.

- [September report of missing Claude project membership](https://github.com/Superkikim/nexus-ai-chat-importer/issues/22)
- [December 2026 report showing `project_uuid`](https://dev.to/ashimanski/reading-claudes-conversationsjson-branches-artifacts-and-a-node-script-to-markdown-5a8d)

The ADR-081 Project-ownership runtime and legacy-reconciliation prerequisite is
proven in the repository's disposable PostgreSQL qualification. The active
Goal now has a bounded owner-approved UMS-08 carve-out for Claude chats,
Projects, documents, and reviewable Project Instructions. Memory import and
Project memory promotion remain outside this candidate. This artifact remains
metadata-only synthetic preview evidence; it does not qualify or authorize a
live Air or Private Preview import, repair, deployment, or release.
