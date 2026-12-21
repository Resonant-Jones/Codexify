from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from guardian.context.broker import ContextBroker


class _FakeExists:
    def __init__(self, query, *, negated=False) -> None:
        self._query = query
        self._negated = negated

    def __invert__(self):
        return _FakeExists(self._query, negated=not self._negated)

    def evaluate(self, context: dict[str, object]) -> bool:
        matched = self._query._any(context)
        return not matched if self._negated else matched


def _operand_value(operand, context: dict[str, object]):
    name = getattr(operand, "name", None)
    table = getattr(getattr(operand, "table", None), "name", None)
    if name is not None and table is not None:
        row = context.get(table)
        return getattr(row, name, None) if row is not None else None
    if type(operand).__name__ == "True_":
        return True
    if type(operand).__name__ == "False_":
        return False
    if type(operand).__name__ == "Null":
        return None
    return getattr(operand, "value", operand)


class _FakeQuery:
    def __init__(self, rows, *, table_name: str | None = None) -> None:
        self._rows = list(rows)
        self._table_name = table_name
        self._criteria = []
        self._limit = None

    def filter(self, *criteria, **_kwargs):
        self._criteria.extend(criteria)
        return self

    def filter_by(self, **values):
        self._criteria.append(("filter_by", values))
        return self

    def order_by(self, *_args, **_kwargs):
        return self

    def limit(self, count):
        self._limit = count
        return self

    def exists(self):
        return _FakeExists(self)

    def _matches(self, row, outer_context: dict[str, object]) -> bool:
        context = dict(outer_context)
        if self._table_name is not None:
            context[self._table_name] = row
        for criterion in self._criteria:
            if isinstance(criterion, _FakeExists):
                if not criterion.evaluate(context):
                    return False
                continue
            if isinstance(criterion, tuple) and criterion[0] == "filter_by":
                if any(
                    getattr(row, key, None) != value
                    for key, value in criterion[1].items()
                ):
                    return False
                continue
            left = getattr(criterion, "left", None)
            right = getattr(criterion, "right", None)
            if left is None or right is None:
                continue
            operator = getattr(getattr(criterion, "operator", None), "__name__", "")
            left_value = _operand_value(left, context)
            right_value = _operand_value(right, context)
            if operator == "in_op":
                if left_value not in right_value:
                    return False
            elif operator in {"ne", "is_not"}:
                if left_value == right_value:
                    return False
            elif left_value != right_value:
                return False
        return True

    def _any(self, outer_context: dict[str, object]) -> bool:
        return any(self._matches(row, outer_context) for row in self._rows)

    def all(self):
        rows = [row for row in self._rows if self._matches(row, {})]
        if self._limit is not None:
            rows = rows[: self._limit]
        return rows

    def first(self):
        rows = self.all()
        return rows[0] if rows else None

    def one_or_none(self):
        rows = self.all()
        if len(rows) > 1:
            raise ValueError("Multiple rows were found")
        return rows[0] if rows else None


class _FakeSession:
    def __init__(self, rows_by_model: dict[str, list[object]]) -> None:
        self._rows_by_model = rows_by_model

    def query(self, model):
        table_name = getattr(getattr(model, "table", None), "name", None)
        if table_name is None:
            table = getattr(model, "__table__", None)
            table_name = getattr(table, "name", None)
        key = getattr(model, "__name__", None)
        rows = self._rows_by_model.get(key, [])
        return _FakeQuery(rows, table_name=table_name)

    def close(self):
        return None


def _hit(*, user_id: str, text: str, thread_id: int, project_id: int):
    return {
        "text": text,
        "metadata": {
            "user_id": user_id,
            "thread_id": thread_id,
            "project_id": project_id,
        },
        "score": 0.99,
    }


def _doc_row(**kwargs):
    return SimpleNamespace(**kwargs)


def _make_broker(
    *,
    thread_user_id: str,
    document_user_id: str,
    structured_project_link: bool = False,
):
    from guardian.services.structured_content_store import MIME as STRUCTURED_MIME

    uploaded_documents = [
        _doc_row(
            id="up-thread-doc",
            project_id=1,
            thread_id=1,
            user_id=document_user_id,
            filename="thread-evidence.txt",
            filesize=1,
            mime_type="text/plain",
            src_url="/tmp/thread-evidence.txt",
            source_tag="uploaded",
            parsed_text="thread-scoped evidence",
            embedding_status="ready",
            deleted_at=None,
        )
    ]
    project_links = [
        _doc_row(
            project_id=1,
            document_id="gen-project-doc",
            document_type="generated",
            is_enabled=True,
            attached_at=None,
            attached_by=document_user_id,
        )
    ]
    if structured_project_link:
        uploaded_documents.append(
            _doc_row(
                id="up-structured-doc",
                project_id=1,
                thread_id=None,
                user_id=document_user_id,
                filename="structured-evidence.json",
                filesize=1,
                mime_type=STRUCTURED_MIME,
                src_url="/tmp/structured-evidence.json",
                source_tag="imported",
                parsed_text="structured evidence",
                embedding_status="ready",
                deleted_at=None,
            )
        )
        project_links.append(
            _doc_row(
                project_id=1,
                document_id="up-structured-doc",
                document_type="uploaded",
                is_enabled=True,
                attached_at=None,
                attached_by=document_user_id,
            )
        )
    rows_by_model = {
        "GeneratedDocument": [
            _doc_row(
                id="gen-project-doc",
                project_id=1,
                thread_id=1,
                user_id=document_user_id,
                title="Project evidence",
                content="project-scoped evidence",
                format="md",
                model="test-model",
                deleted_at=None,
            )
        ],
        "UploadedDocument": uploaded_documents,
        "ProjectDocumentLink": project_links,
        "ThreadDocument": [
            _doc_row(
                thread_id=1,
                document_id="up-thread-doc",
                relation="attached",
                created_at=None,
            )
        ],
    }

    chatlog_db = SimpleNamespace()
    chatlog_db.get_chat_thread = MagicMock(
        return_value={
            "id": 1,
            "user_id": thread_user_id,
            "project_id": 1,
        }
    )
    chatlog_db.last_messages = MagicMock(
        return_value=[
            {
                "id": 101,
                "role": "user",
                "content": "Where is the evidence?",
                "user_id": thread_user_id,
            }
        ]
    )
    chatlog_db.list_messages = MagicMock(
        return_value=[
            {
                "id": 101,
                "role": "user",
                "content": "Where is the evidence?",
                "user_id": thread_user_id,
            }
        ]
    )
    chatlog_db.list_chat_threads = MagicMock(return_value=[])
    chatlog_db.get_connector_config = MagicMock(return_value=None)
    chatlog_db.get_session = MagicMock(side_effect=lambda: _FakeSession(rows_by_model))

    vector_store = MagicMock()
    vector_store.search = MagicMock(
        return_value=[
            _hit(
                user_id="user-a",
                text="foreign semantic hit",
                thread_id=1,
                project_id=1,
            ),
            _hit(
                user_id="user-b",
                text="local semantic hit",
                thread_id=1,
                project_id=1,
            ),
        ]
    )

    broker = ContextBroker(
        chatlog_db=chatlog_db,
        vector_store=vector_store,
        memory_store=None,
        sensors=None,
        settings=SimpleNamespace(GUARDIAN_ENABLE_GRAPH_CONTEXT=False),
    )

    return broker, chatlog_db, vector_store


@pytest.mark.asyncio
async def test_retrieval_isolation_blocks_cross_user_data():
    broker, chatlog_db, vector_store = _make_broker(
        thread_user_id="user-b",
        document_user_id="user-a",
    )

    context, trace = await broker.assemble(
        thread_id=1,
        query="identity boundary",
        depth_mode="deep",
        user_id="user-b",
        project_id=1,
        source_mode="project",
        k_semantic=1,
        k_memory=1,
        k_project_docs=4,
        k_thread_docs=4,
    )

    assert context["docs"]["project"] == []
    assert context["docs"]["thread"] == []
    assert all(
        item["metadata"]["user_id"] == "user-b" for item in context.get("semantic", [])
    )
    assert all(
        item["metadata"]["user_id"] == "user-b" for item in context.get("memory", [])
    )
    assert chatlog_db.last_messages.call_args.kwargs["user_id"] == "user-b"
    assert all(
        call.kwargs.get("user_id") == "user-b"
        for call in vector_store.search.call_args_list
    )
    assert trace["source_mode"] == "project"


@pytest.mark.asyncio
async def test_retrieval_isolation_same_user_retrieval_works():
    broker, chatlog_db, vector_store = _make_broker(
        thread_user_id="user-a",
        document_user_id="user-a",
    )

    context, trace = await broker.assemble(
        thread_id=1,
        query="identity boundary",
        depth_mode="deep",
        user_id="user-a",
        project_id=1,
        source_mode="project",
        k_semantic=1,
        k_memory=1,
        k_project_docs=4,
        k_thread_docs=4,
    )

    assert any(doc["title"] == "Project evidence" for doc in context["docs"]["project"])
    assert any(
        doc["title"] == "thread-evidence.txt" for doc in context["docs"]["thread"]
    )
    assert all(
        item["metadata"]["user_id"] == "user-a" for item in context.get("semantic", [])
    )
    assert all(
        item["metadata"]["user_id"] == "user-a" for item in context.get("memory", [])
    )
    assert chatlog_db.last_messages.call_args.kwargs["user_id"] == "user-a"
    assert all(
        call.kwargs.get("user_id") == "user-a"
        for call in vector_store.search.call_args_list
    )
    assert trace["source_mode"] == "project"


@pytest.mark.asyncio
async def test_retrieval_isolation_ordinary_project_docs_exclude_structured_bodies():
    broker, chatlog_db, vector_store = _make_broker(
        thread_user_id="user-a",
        document_user_id="user-a",
        structured_project_link=True,
    )

    context, trace = await broker.assemble(
        thread_id=1,
        query="identity boundary",
        depth_mode="deep",
        user_id="user-a",
        project_id=1,
        source_mode="project",
        k_semantic=1,
        k_memory=1,
        k_project_docs=4,
        k_thread_docs=4,
    )

    assert [doc["title"] for doc in context["docs"]["project"]] == ["Project evidence"]
    assert all(doc["id"] != "up-structured-doc" for doc in context["docs"]["project"])
    assert any(
        doc["title"] == "thread-evidence.txt" for doc in context["docs"]["thread"]
    )
    assert all(
        item["metadata"]["user_id"] == "user-a" for item in context.get("semantic", [])
    )
    assert all(
        call.kwargs.get("user_id") == "user-a"
        for call in vector_store.search.call_args_list
    )
    assert trace["source_mode"] == "project"


@pytest.mark.asyncio
async def test_retrieval_isolation_missing_user_id_fails():
    broker, _chatlog_db, _vector_store = _make_broker(
        thread_user_id="user-a",
        document_user_id="user-a",
    )

    with pytest.raises(ValueError, match="ContextBroker requires user_id"):
        await broker.assemble(
            thread_id=1,
            query="identity boundary",
            depth_mode="normal",
            user_id="",
            project_id=1,
            source_mode="project",
        )
