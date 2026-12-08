"""Server-owned storage for Notion integration credentials."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from guardian.connections import knowledge_oauth, oauth_store
from guardian.connectors.oauth_crypto import decrypt_token, encrypt_token
from guardian.db import models as db_models

VALIDATION_UNVALIDATED = "unvalidated"
VALIDATION_VALID = "valid"
VALIDATION_AUTHORIZATION_ERROR = "authorization_error"
VALIDATION_TRANSPORT_ERROR = "transport_error"
VALIDATION_PROVIDER_ERROR = "provider_error"


def _record(db: Any, user_id: str) -> db_models.NotionConnectionCredential | None:
    with db.get_session() as session:
        return (
            session.query(db_models.NotionConnectionCredential)
            .filter_by(user_id=user_id)
            .one_or_none()
        )


def configured_token(db: Any, user_id: str) -> str | None:
    """Resolve a credential only inside the provider execution boundary."""
    if knowledge_oauth.enabled() and oauth_store.status(db, user_id, "notion").get(
        "generation"
    ):
        try:
            snapshot = knowledge_oauth.credential(db, user_id, "notion")
        except knowledge_oauth.KnowledgeOAuthError:
            return None
        return snapshot.access_token if snapshot is not None else None
    record = _record(db, user_id)
    if record is None:
        return None
    return decrypt_token(record.encrypted_integration_token)


def configure_token(db: Any, user_id: str, token: str) -> None:
    """Replace the current user's token and invalidate prior validation."""
    encrypted = encrypt_token(token)
    with db.get_session() as session:
        record = (
            session.query(db_models.NotionConnectionCredential)
            .filter_by(user_id=user_id)
            .with_for_update()
            .one_or_none()
        )
        if record is None:
            session.add(
                db_models.NotionConnectionCredential(
                    user_id=user_id,
                    encrypted_integration_token=encrypted,
                    validation_status=VALIDATION_UNVALIDATED,
                )
            )
        else:
            record.encrypted_integration_token = encrypted
            record.validation_status = VALIDATION_UNVALIDATED
            record.last_validated_at = None
        session.commit()


def mark_validation(
    db: Any, user_id: str, status: str, *, expected_token: str | None = None
) -> None:
    """Persist only a bounded validation classification, never error text."""
    if knowledge_oauth.enabled() and oauth_store.status(db, user_id, "notion").get(
        "generation"
    ):
        expected = expected_token
        if status == VALIDATION_AUTHORIZATION_ERROR and expected:
            oauth_store.invalidate_credential(db, user_id, "notion", expected)
        return
    with db.get_session() as session:
        record = (
            session.query(db_models.NotionConnectionCredential)
            .filter_by(user_id=user_id)
            .with_for_update()
            .one_or_none()
        )
        if record is None:
            return
        if (
            expected_token is not None
            and decrypt_token(record.encrypted_integration_token) != expected_token
        ):
            return
        record.validation_status = status
        record.last_validated_at = datetime.now(timezone.utc)
        session.commit()


def disconnect(db: Any, user_id: str) -> bool:
    """Remove the user's credential record; no provider mutation is made."""
    oauth_removed = (
        oauth_store.disconnect(db, user_id, "notion")
        if knowledge_oauth.enabled()
        else False
    )
    with db.get_session() as session:
        record = (
            session.query(db_models.NotionConnectionCredential)
            .filter_by(user_id=user_id)
            .one_or_none()
        )
        if record is None:
            return oauth_removed
        session.delete(record)
        session.commit()
        return True


def status_projection(db: Any, user_id: str) -> dict[str, Any]:
    """Return safe status metadata for routes and Connections projection."""
    if knowledge_oauth.enabled():
        status = oauth_store.status(db, user_id, "notion")
        if status.get("generation"):
            return {
                **status,
                "state": "valid" if status["configured"] else status["state"],
                "last_validated_at": None,
            }
    record = _record(db, user_id)
    if record is None:
        return {
            "configured": False,
            "state": "unconfigured",
            "last_validated_at": None,
        }
    return {
        "configured": True,
        "state": str(record.validation_status),
        "last_validated_at": (
            record.last_validated_at.isoformat()
            if record.last_validated_at is not None
            else None
        ),
    }


class AcquisitionRefreshPending(RuntimeError):
    """The existing lifecycle owns an outstanding token rotation."""


class AcquisitionConnection:
    """Request-local custody fence. No credential or flow marker is exported."""

    def __init__(self, db: Any, user_id: str):
        self._db = db
        self._user_id = user_id
        self._binding: tuple | None = None
        self.workspace_id: str | None = None

    def _flow_count(self) -> int:
        # begin_flow inserts one row atomically with invalidating the previous
        # authorization. Refresh only updates the credential. Flow rows are
        # retained by oauth_store. This distinguishes reconnecting even the
        # same workspace/bot while a provider request is in flight.
        with self._db.get_session() as session:
            return (
                session.query(db_models.KnowledgeOAuthFlow)
                .filter_by(user_id=self._user_id, provider="notion")
                .count()
            )

    def token(self) -> str:
        db, owner = self._db, self._user_id
        if (
            knowledge_oauth.enabled()
            and oauth_store.status(db, owner, "notion")["generation"]
        ):
            flow_count = self._flow_count()
            snapshot = knowledge_oauth.credential(db, owner, "notion")
            if snapshot is None:
                with db.get_session() as session:
                    pending = (
                        session.query(db_models.KnowledgeOAuthCredential.user_id)
                        .filter_by(user_id=owner, provider="notion", status="connected")
                        .filter(
                            db_models.KnowledgeOAuthCredential.refresh_claim.is_not(
                                None
                            )
                        )
                        .first()
                    )
                if pending:
                    raise AcquisitionRefreshPending(
                        "Notion credential refresh is outstanding"
                    )
                raise PermissionError("Notion connection is unavailable")
            if self._flow_count() != flow_count:
                raise PermissionError("Notion connection is unavailable")
            workspace = snapshot.metadata.get("workspace_id")
            bot = snapshot.metadata.get("bot_id")
            if (
                not isinstance(workspace, str)
                or not workspace
                or not isinstance(bot, str)
                or not bot
            ):
                raise PermissionError("Notion source identity is unavailable")
            binding = ("oauth", owner, workspace, bot, flow_count)
            token = snapshot.access_token
        else:
            row = _record(db, owner)
            if row is None or row.validation_status == VALIDATION_AUTHORIZATION_ERROR:
                raise PermissionError("Notion connection is unavailable")
            # configure_token writes fresh randomized ciphertext even when a
            # user configures the same key again. Validation never rewrites it.
            workspace = None
            binding = ("integration", owner, row.id, row.encrypted_integration_token)
            token = decrypt_token(row.encrypted_integration_token)
        if not token or (self._binding is not None and self._binding != binding):
            raise PermissionError("Notion connection changed during acquisition")
        self._binding = binding
        self.workspace_id = workspace
        return token

    def continuity_fingerprint(self) -> str:
        """Return a stable, secret-free identity for the current grant.

        OAuth refresh changes tokens but not the grant identity. A new OAuth
        flow changes the retained flow count; a replacement integration token
        changes its encrypted record binding. The fingerprint is only a
        comparison witness and cannot be used to resolve a credential.
        """
        if self._binding is None:
            self.token()
        if self._binding is None:
            raise PermissionError("Notion connection is unavailable")
        material = json.dumps(
            list(self._binding), ensure_ascii=True, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(material).hexdigest()

    def require_current(self, session) -> None:
        """Fence publication against replacement; never refresh over HTTP here."""
        owner = self._user_id
        oauth = None
        if knowledge_oauth.enabled():
            oauth = (
                session.query(db_models.KnowledgeOAuthCredential)
                .filter_by(user_id=owner, provider="notion")
                .with_for_update(read=True)
                .one_or_none()
            )
        if oauth is not None:
            from guardian.core.preview_access import (
                is_private_preview,
                role_for_preview_email,
            )

            user = (
                session.query(db_models.User)
                .filter_by(id=owner)
                .with_for_update(read=True)
                .one_or_none()
            )
            if user is None or (
                is_private_preview()
                and not role_for_preview_email(user.email or user.id)
            ):
                raise PermissionError("Notion account unavailable")
            if oauth.status != "connected" or not oauth.encrypted_access_token:
                raise PermissionError("Notion connection unavailable")
            if oauth.refresh_claim:
                raise AcquisitionRefreshPending("Notion credential refresh outstanding")
            flows = (
                session.query(db_models.KnowledgeOAuthFlow)
                .filter_by(user_id=owner, provider="notion")
                .count()
            )
            metadata = oauth.provider_metadata
            binding = (
                "oauth",
                owner,
                metadata.get("workspace_id"),
                metadata.get("bot_id"),
                flows,
            )
        else:
            row = (
                session.query(db_models.NotionConnectionCredential)
                .filter_by(user_id=owner)
                .with_for_update(read=True)
                .one_or_none()
            )
            if row is None or row.validation_status == VALIDATION_AUTHORIZATION_ERROR:
                raise PermissionError("Notion connection unavailable")
            binding = ("integration", owner, row.id, row.encrypted_integration_token)
        if self._binding != binding:
            raise PermissionError("Notion connection changed during acquisition")
