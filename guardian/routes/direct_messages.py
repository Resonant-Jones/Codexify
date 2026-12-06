"""Node-addressed profile-to-profile direct messaging routes.

Social identity and same-node private-messaging API.  Every operation
resolves authority from the authenticated user's owned canonical profile;
caller-supplied identity is never trusted, email is never exposed, and no
Guardian/model/retrieval/memory work is performed by any path here.

Route posture: registered under the ``direct_messages`` label and enabled
only on the private-preview profile (``v1-whooshd-deepseek-web``) and the
hosted/private test profile (``v1-friends-family-web``). All other supported
profiles leave the label unlisted, which route governance treats as
quarantined.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import defer

from guardian.core.db import load_guardian_db_from_env
from guardian.core.dependencies import RequestUserScope
from guardian.core.dependencies import get_account_user_scope as get_request_user_scope
from guardian.core.dependencies import require_api_key
from guardian.core.document_delivery import deliver_document, document_media_path
from guardian.core.storage import ensure_storage_base_path
from guardian.db.models import (
    DirectMessage,
    DirectMessageDocumentShare,
    UploadedDocument,
    User,
    UserProfile,
)
from guardian.messaging import requests as message_requests
from guardian.messaging import service
from guardian.messaging.tokens import MessageRequestState

logger = logging.getLogger(__name__)

router = APIRouter(
    tags=["Direct Messages"],
    dependencies=[Depends(require_api_key)],
)


def _db():
    db = load_guardian_db_from_env()
    if db is None:
        raise HTTPException(
            status_code=503,
            detail="Direct messaging database unavailable",
        )
    return db


def _require_owner_id(request_user_scope: RequestUserScope, session) -> str:
    owner_id = str(request_user_scope.user_id or "").strip()
    if not owner_id:
        raise HTTPException(status_code=401, detail="Missing authenticated user")
    if session.get(User, owner_id) is None:
        raise HTTPException(status_code=404, detail="user not found")
    return owner_id


def _profile_address(profile) -> tuple[str, str]:
    """Return the profile's resolved (node_id, profile_id) protocol address."""
    assert profile.node_id is not None  # ensured by service
    assert profile.profile_id is not None  # ensured by service
    return profile.node_id, profile.profile_id


# ── Request models ────────────────────────────────────────────────────────


class SocialIdentityRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)

    model_config = ConfigDict(extra="forbid")


class ResolveRelationshipRequest(BaseModel):
    destination_node_id: str = Field(min_length=1, max_length=64)
    destination_profile_id: str = Field(min_length=1, max_length=64)

    model_config = ConfigDict(extra="forbid")


class CreateConversationRequest(BaseModel):
    origin_project_id: int | None = None
    origin_thread_id: int | None = None
    project_id: int | None = None

    model_config = ConfigDict(extra="forbid")


class CreateMessageRequest(ResolveRelationshipRequest):
    note: str = Field(min_length=1, max_length=32000)
    client_request_key: str = Field(min_length=1, max_length=128)


class MessageRequestHistoryPreferences(BaseModel):
    auto_hide_terminal: bool

    model_config = ConfigDict(extra="forbid")


class ConversationPlacementRequest(BaseModel):
    project_id: int | None = None

    model_config = ConfigDict(extra="forbid")


class SendMessageRequest(BaseModel):
    body: str | None = None
    document_id: str | None = Field(default=None, min_length=1, max_length=36)
    client_message_key: str | None = Field(default=None, max_length=128)

    model_config = ConfigDict(extra="forbid")


class MarkConversationReadRequest(BaseModel):
    """The caller's read watermark: the last message they actually saw."""

    last_read_message_id: str | None = Field(default=None, max_length=36)

    model_config = ConfigDict(extra="forbid")


# ── Social identity ───────────────────────────────────────────────────────


@router.put("/api/profile/social-identity")
def put_social_identity(
    body: SocialIdentityRequest = Body(...),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Deliberately claim (or rename) the caller's social username.

    The username is validated against the conservative V1 grammar, rejected
    when reserved or already claimed on this node, and never derived from
    the account email.
    """
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        profile = service.claim_username(session, profile, body.username)
        return {
            "ok": True,
            "profile": service.social_profile_payload(profile),
        }


@router.get("/api/profile/social-identity")
def get_social_identity(
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Read the caller's own social identity (Node_ID + Profile_ID)."""
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        return {
            "ok": True,
            "profile": service.social_profile_payload(profile),
        }


# ── Discovery ─────────────────────────────────────────────────────────────


@router.get("/api/direct-messages/profiles")
def search_profiles(
    q: str = Query(default="", max_length=64),
    limit: int = Query(default=20, ge=1, le=20),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Username-oriented social discovery.

    Authenticated and bounded.  Responses contain only deliberately social
    fields (node_id, profile_id, username, display_name, avatar) — email,
    owning_user_id, credentials, and private account state are never
    included.

    The query accepts the conventional ``@`` sigil and is matched as a
    same-node username prefix; the canonicalization lives in
    ``service.normalize_search_query`` so every client resolves the same
    handles the People UI displays.  Discovery is deliberately same-node: a
    profile on another node is not merely unmatched by prefix, it is outside
    this endpoint's scope entirely.
    """
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        message_requests.require_username(profile)
        profiles = service.search_profiles(session, q, limit=limit)
        return {"ok": True, "profiles": profiles}


# MessageRequest is separate from the neutral Relationship primitive.
@router.post("/api/direct-messages/requests")
def send_message_request(
    body: CreateMessageRequest,
    scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    with _db().get_session() as session:
        profile = service.get_or_create_owned_profile(
            session, _require_owner_id(scope, session)
        )
        request, replayed = message_requests.create_request(
            session,
            profile,
            body.destination_node_id,
            body.destination_profile_id,
            body.note,
            body.client_request_key,
        )
        return {
            "ok": True,
            "replayed": replayed,
            "request": message_requests.request_payload(session, request, profile),
        }


@router.get("/api/direct-messages/requests")
def get_message_requests(
    history: bool = False,
    limit: int = Query(default=100, ge=1, le=200),
    scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    with _db().get_session() as session:
        profile = service.get_or_create_owned_profile(
            session, _require_owner_id(scope, session)
        )
        return {
            "ok": True,
            "requests": message_requests.list_requests(
                session, profile, history=history, limit=limit
            ),
        }


def _transition_message_request(request_id, target, scope):
    with _db().get_session() as session:
        profile = service.get_or_create_owned_profile(
            session, _require_owner_id(scope, session)
        )
        request, replayed = message_requests.transition_request(
            session, profile, request_id, target
        )
        return {
            "ok": True,
            "replayed": replayed,
            "request": message_requests.request_payload(session, request, profile),
        }


@router.post("/api/direct-messages/requests/{request_id}/accept")
def accept_message_request(
    request_id: str, scope: RequestUserScope = Depends(get_request_user_scope)
):
    return _transition_message_request(request_id, MessageRequestState.ACCEPTED, scope)


@router.post("/api/direct-messages/requests/{request_id}/decline")
def decline_message_request(
    request_id: str, scope: RequestUserScope = Depends(get_request_user_scope)
):
    return _transition_message_request(request_id, MessageRequestState.DECLINED, scope)


@router.post("/api/direct-messages/requests/{request_id}/withdraw")
def withdraw_message_request(
    request_id: str, scope: RequestUserScope = Depends(get_request_user_scope)
):
    return _transition_message_request(request_id, MessageRequestState.WITHDRAWN, scope)


@router.post("/api/direct-messages/requests/{request_id}/archive")
def archive_message_request(
    request_id: str, scope: RequestUserScope = Depends(get_request_user_scope)
):
    with _db().get_session() as session:
        profile = service.get_or_create_owned_profile(
            session, _require_owner_id(scope, session)
        )
        message_requests.archive_request(session, profile, request_id)
        return {"ok": True}


@router.get("/api/direct-messages/request-history-preferences")
def get_request_history_preferences(
    scope: RequestUserScope = Depends(get_request_user_scope),
):
    with _db().get_session() as session:
        profile = service.get_or_create_owned_profile(
            session, _require_owner_id(scope, session)
        )
        return {"ok": True, **message_requests.history_preferences(session, profile)}


@router.put("/api/direct-messages/request-history-preferences")
def put_request_history_preferences(
    body: MessageRequestHistoryPreferences,
    scope: RequestUserScope = Depends(get_request_user_scope),
):
    with _db().get_session() as session:
        profile = service.get_or_create_owned_profile(
            session, _require_owner_id(scope, session)
        )
        return {
            "ok": True,
            **message_requests.history_preferences(
                session, profile, body.auto_hide_terminal
            ),
        }


# ── Relationships ──────────────────────────────────────────────────────────


@router.post("/api/direct-messages/relationships")
def resolve_relationship(
    body: ResolveRelationshipRequest = Body(...),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Resolve/create the canonical relationship for an addressed peer pair."""
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        relationship = service.resolve_or_create_relationship(
            session,
            profile,
            body.destination_node_id,
            body.destination_profile_id,
        )
        caller_node_id, caller_profile_id = _profile_address(profile)
        return {
            "ok": True,
            "relationship": service.relationship_payload(
                session, relationship, caller_node_id, caller_profile_id
            ),
        }


@router.get("/api/direct-messages/relationships")
def list_relationships(
    limit: int = Query(default=100, ge=1, le=200),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Return only direct relationships containing the caller's profile."""
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        relationships = service.list_relationships_for_profile(
            session, profile, limit=limit
        )
        return {"ok": True, "relationships": relationships}


@router.post("/api/direct-messages/relationships/{relationship_id}/conversations")
def create_relationship_conversation(
    relationship_id: str,
    body: CreateConversationRequest = Body(...),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Create one new Conversation inside a caller-participating Relationship."""
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        relationship = session.get(service.DirectMessageRelationship, relationship_id)
        if relationship is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "relationship_not_found",
                    "message": "relationship not found",
                },
            )
        conversation = service.create_conversation(
            session,
            relationship,
            profile,
            origin_project_id=body.origin_project_id,
            origin_thread_id=body.origin_thread_id,
            project_id=body.project_id,
            placement_override_provided="project_id" in body.model_fields_set,
        )
        caller_node_id, caller_profile_id = _profile_address(profile)
        return {
            "ok": True,
            "conversation": service.conversation_payload(
                session, conversation, caller_node_id, caller_profile_id
            ),
        }


@router.get("/api/direct-messages/relationships/{relationship_id}/conversations")
def list_relationship_conversations(
    relationship_id: str,
    limit: int = Query(default=100, ge=1, le=200),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """List every caller-visible Conversation in one Relationship."""
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        relationship = session.get(service.DirectMessageRelationship, relationship_id)
        if relationship is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "relationship_not_found",
                    "message": "relationship not found",
                },
            )
        conversations = service.list_conversations_for_relationship(
            session, relationship, profile, limit=limit
        )
        return {"ok": True, "conversations": conversations}


@router.patch("/api/direct-messages/conversations/{conversation_id}/placement")
def move_conversation_placement(
    conversation_id: str,
    body: ConversationPlacementRequest = Body(...),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Move only the caller's participant-local Project placement."""
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        conversation = session.get(service.DirectMessageConversation, conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "conversation_not_found",
                    "message": "conversation not found",
                },
            )
        service.set_conversation_placement(
            session, conversation, profile, body.project_id
        )
        caller_node_id, caller_profile_id = _profile_address(profile)
        return {
            "ok": True,
            "conversation": service.conversation_payload(
                session, conversation, caller_node_id, caller_profile_id
            ),
        }


# ── Conversations ─────────────────────────────────────────────────────────


@router.get("/api/direct-messages/conversations")
def list_conversations(
    limit: int = Query(default=100, ge=1, le=200),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Participant-scoped conversation list ordered by durable activity."""
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        conversations = service.list_conversations_for_profile(
            session, profile, limit=limit
        )
        return {"ok": True, "conversations": conversations}


@router.get("/api/direct-messages/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Read one conversation (authenticated participants only).  **Read-only.**

    Retrieval never advances read state.  A retry or a prefetch of a transcript
    must not mark a conversation read without the recipient choosing to open
    it, so the read cursor is advanced only by the explicit
    ``POST /api/direct-messages/conversations/{conversation_id}/read`` action.
    """
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        conversation = session.get(service.DirectMessageConversation, conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "conversation_not_found",
                    "message": "conversation not found",
                },
            )
        return {
            "ok": True,
            "conversation": service.read_conversation_for_participant(
                session, conversation, profile
            ),
        }


@router.post("/api/direct-messages/conversations/{conversation_id}/read")
def mark_conversation_read(
    conversation_id: str,
    body: MarkConversationReadRequest = Body(...),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Explicitly mark one conversation read for the authenticated participant.

    This is the only operation that advances a recipient-local read cursor
    (ADR-103).  It advances **only the caller's own** cursor, behind canonical
    Relationship-membership authorization, and it is idempotent: repeating it
    never moves the cursor backward.  The cursor is not a read receipt — the
    other participant can neither observe nor advance it.

    ``last_read_message_id`` is the caller's **read watermark**: the id of the
    last message they actually saw.  The cursor advances to exactly that
    message and never past it, so a message that arrived after their
    transcript was fetched is not marked read without ever having been shown.
    Omitting it (or sending null) asserts "nothing was shown" and advances
    nothing.
    """
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        conversation = session.get(service.DirectMessageConversation, conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "conversation_not_found",
                    "message": "conversation not found",
                },
            )
        return {
            "ok": True,
            "conversation": service.mark_conversation_read(
                session,
                conversation,
                profile,
                body.last_read_message_id,
            ),
        }


def _project_document_shares(
    session, messages: list[dict[str, Any]], caller: UserProfile
) -> None:
    if not messages:
        return
    by_id = {message["message_id"]: message for message in messages}
    shares = session.execute(
        select(
            DirectMessageDocumentShare,
            UploadedDocument.filename,
            UploadedDocument.deleted_at,
            UploadedDocument.user_id,
        )
        .join(
            UploadedDocument,
            UploadedDocument.id == DirectMessageDocumentShare.document_id,
        )
        .join(DirectMessage, DirectMessage.id == DirectMessageDocumentShare.message_id)
        .join(UserProfile, UserProfile.profile_id == DirectMessage.sender_profile_id)
        .where(DirectMessageDocumentShare.message_id.in_(by_id))
        .where(UploadedDocument.user_id == UserProfile.user_id)
    )
    for share, filename, deleted_at, owner_id in shares:
        message = by_id[share.message_id]
        is_sender = (
            owner_id == caller.user_id
            and message["source"]["profile_id"] == caller.profile_id
        )
        available = (
            share.revoked_at is None
            and deleted_at is None
            and (is_sender or caller.user_id == share.recipient_account_id)
        )
        message["document_attachment"] = {
            "filename": filename if available else None,
            "available": available,
            "can_revoke": available and is_sender,
        }


@router.get("/api/direct-messages/conversations/{conversation_id}/messages")
def read_messages(
    conversation_id: str,
    limit: int = Query(default=100, ge=1, le=200),
    before_id: str | None = Query(default=None, max_length=64),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Participant-scoped, deterministic, bounded message readback."""
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        conversation = session.get(service.DirectMessageConversation, conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "conversation_not_found",
                    "message": "conversation not found",
                },
            )
        caller_node_id, caller_profile_id = _profile_address(profile)
        messages = service.list_messages(
            session,
            conversation,
            caller_node_id,
            caller_profile_id,
            limit=limit,
            before_id=before_id,
        )
        if request_user_scope.subject_id:
            _project_document_shares(session, messages, profile)
        return {"ok": True, "messages": messages}


@router.post("/api/direct-messages/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: str,
    body: SendMessageRequest = Body(...),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> dict[str, Any]:
    """Persist a private message with an optional recipient document grant.

    Sender authority is derived from the authenticated user's owned profile
    only.  Persistence is synchronous Postgres truth — an HTTP success means
    the message is durably stored.  Idempotent replays return the original
    message unchanged.  No Guardian execution, retrieval, memory mutation,
    embedding, or ordinary chat-thread work occurs.
    """
    db = _db()
    with db.get_session() as session:
        owner_id = _require_owner_id(request_user_scope, session)
        profile = service.get_or_create_owned_profile(session, owner_id)
        conversation = session.get(service.DirectMessageConversation, conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "conversation_not_found",
                    "message": "conversation not found",
                },
            )
        sender_address = _profile_address(profile)
        service.require_participant(session, conversation, *sender_address)
        addresses = service.participant_addresses(session, conversation)
        recipient = next(
            (address for address in addresses if address != sender_address), None
        )
        if recipient is None:  # pragma: no cover - defensive
            raise HTTPException(
                status_code=500,
                detail={
                    "error": "message_unavailable",
                    "message": "Message unavailable",
                },
            )
        destination_node_id, destination_profile_id = recipient
        document_share = None
        text = body.body or ""
        if body.document_id is not None:
            _require_document_account(request_user_scope)
            if text.strip() or not body.client_message_key:
                raise HTTPException(
                    status_code=422,
                    detail="Document shares require a message key and no message body",
                )
            document = session.get(
                UploadedDocument,
                body.document_id,
                options=[defer(UploadedDocument.parsed_text)],
            )
            if (
                document is None
                or document.deleted_at is not None
                or document.user_id != owner_id
                or not document_media_path(document.src_url)
            ):
                raise HTTPException(status_code=404, detail="Document not found")
            peer = session.scalar(
                select(UserProfile).where(
                    UserProfile.node_id == destination_node_id,
                    UserProfile.profile_id == destination_profile_id,
                )
            )
            if (
                peer is None
                or destination_node_id != profile.node_id
                or peer.user_id == owner_id
            ):
                raise HTTPException(status_code=404, detail="Recipient not found")
            document_share = (document.id, peer.user_id)
            text = "Shared a document."

        message, replayed = service.create_message(
            session,
            conversation,
            profile,
            text,
            body.client_message_key,
            document_share=document_share,
        )
        payload = service.message_payload(
            message,
            message.sender_node_id,
            message.sender_profile_id,
            destination_node_id,
            destination_profile_id,
        )
        if document_share is not None:
            _project_document_shares(session, [payload], profile)
        return {"ok": True, "replayed": replayed, "message": payload}


def _require_document_account(scope: RequestUserScope) -> None:
    if not scope.multi_user_enabled or not scope.subject_id:
        raise HTTPException(status_code=401, detail="Account session required")


def _document_share(session, conversation_id: str, message_id: str):
    row = session.execute(
        select(DirectMessageDocumentShare, UploadedDocument, UserProfile.user_id)
        .join(DirectMessage, DirectMessage.id == DirectMessageDocumentShare.message_id)
        .join(
            UploadedDocument,
            UploadedDocument.id == DirectMessageDocumentShare.document_id,
        )
        .join(
            UserProfile,
            (UserProfile.profile_id == DirectMessage.sender_profile_id)
            & (UserProfile.node_id == DirectMessage.sender_node_id),
        )
        .where(
            DirectMessage.id == message_id,
            DirectMessage.conversation_id == conversation_id,
        )
        .options(defer(UploadedDocument.parsed_text))
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Shared document unavailable")
    return row


@router.get(
    "/api/direct-messages/conversations/{conversation_id}/messages/{message_id}/document"
)
def open_shared_document(
    conversation_id: str,
    message_id: str,
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    _require_document_account(request_user_scope)
    with _db().get_session() as session:
        account_id = _require_owner_id(request_user_scope, session)
        share, document, sender_id = _document_share(
            session, conversation_id, message_id
        )
        if (
            document.deleted_at is not None
            or document.user_id != sender_id
            or (
                account_id != sender_id
                and (
                    account_id != share.recipient_account_id
                    or share.revoked_at is not None
                )
            )
        ):
            raise HTTPException(status_code=404, detail="Shared document unavailable")
        return deliver_document(document, ensure_storage_base_path().resolve())


@router.delete(
    "/api/direct-messages/conversations/{conversation_id}/messages/{message_id}/document"
)
def revoke_shared_document(
    conversation_id: str,
    message_id: str,
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    _require_document_account(request_user_scope)
    with _db().get_session() as session:
        account_id = _require_owner_id(request_user_scope, session)
        share, document, sender_id = _document_share(
            session, conversation_id, message_id
        )
        if account_id != sender_id or account_id != document.user_id:
            raise HTTPException(status_code=404, detail="Shared document unavailable")
        if share.revoked_at is None:
            share.revoked_at = datetime.now(timezone.utc)
            session.commit()
        return {"ok": True}


__all__ = ["router"]
