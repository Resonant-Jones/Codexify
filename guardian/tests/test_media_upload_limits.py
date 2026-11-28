from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from guardian.routes import media as media_routes


@pytest.mark.parametrize(
    ("route", "filename", "content_type", "data", "limit_name"),
    [
        (
            "/api/media/upload/image",
            "large.png",
            "image/png",
            {"thread_id": 1},
            "_MAX_IMAGE_UPLOAD_BYTES",
        ),
        (
            "/api/media/upload/document",
            "large.txt",
            "text/plain",
            {},
            "_MAX_DOCUMENT_UPLOAD_BYTES",
        ),
    ],
)
def test_media_uploads_reject_oversize_before_storage(
    route, filename, content_type, data, limit_name
):
    app = FastAPI()
    app.include_router(media_routes.router, prefix="/api/media")

    with patch.object(media_routes, limit_name, 8), patch.object(
        media_routes, "storage"
    ) as mock_storage:
        response = TestClient(app).post(
            route,
            files={"file": (filename, b"A" * 9, content_type)},
            data=data,
        )

    assert response.status_code == 413
    assert response.json()["detail"]["error"] == "upload_too_large"
    mock_storage.upload_file.assert_not_called()


def test_document_parser_limit_rejects_before_storage():
    app = FastAPI()
    app.include_router(media_routes.router, prefix="/api/media")
    mock_db = MagicMock()
    identity = SimpleNamespace(
        storage_prefix="media/documents/", system_name="bounded.pdf"
    )

    with patch.object(media_routes, "storage") as mock_storage, patch.object(
        media_routes, "_get_db", return_value=mock_db
    ), patch.object(
        media_routes, "_resolve_upload_context", return_value=(1, None)
    ), patch.object(
        media_routes,
        "_compute_identity_with_existing_asset",
        return_value=(identity, None),
    ), patch.object(
        media_routes,
        "extract_pdf_text",
        side_effect=media_routes.PdfResourceLimitError("expanded limit"),
    ):
        response = TestClient(app).post(
            "/api/media/upload/document",
            files={"file": ("bomb.pdf", b"%PDF-1.4", "application/pdf")},
        )

    assert response.status_code == 413
    assert (
        response.json()["detail"]["error"]
        == "document_resource_limit_exceeded"
    )
    mock_storage.upload_file.assert_not_called()
