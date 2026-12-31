"""Read-only 04B measurement on the pre-correction product checkout."""
from unittest.mock import patch

from cx_det_isolation import run


def measure(f):
    from fastapi import HTTPException
    from guardian.routes import projects

    a = f.audit
    originals = f.projects(), f.threads()
    p, t = "/api/projects", "/chat/threads"

    def observe(label, path, key="A", expected=None):
        a.phase = label
        res = f.request(key, path)
        try:
            data = res.json()
        except ValueError:
            data = None
        records = data.get("threads", [data["thread"]] if "thread" in data else None) if (
            isinstance(data, dict)
        ) else data
        ids = [row.get("id") if isinstance(row, dict) else None for row in records] if (
            isinstance(records, list)
        ) else None
        project = path.startswith(p)
        canonical = f.projects() if project else f.threads()
        owner = {"A": "a", "A2": "a", "B": "b", "empty": "empty"}.get(key)
        actual = [r["id"] for r in canonical if r["user_id"] == owner]
        if expected == "deny":
            correct = res.status_code in (401, 403, 404) and not ids
        elif expected == "unavailable":
            correct = res.status_code >= 500 and ids is None
        else:
            reference = actual if expected is None else expected
            correct = (res.status_code == 200 and ids is not None and
                       (sorted(ids) == sorted(reference) if project else ids == reference))
        # An empty response under known schema failure is not evidence of exhaustion.
        if not project and (expected is None or expected == []):
            correct = correct and "metadata" in f.columns["chat_threads"]
        a.check(label, correct, status=res.status_code, ids=ids, canonical=actual,
                has_more=data.get("has_more") if isinstance(data, dict) else None,
                expected=expected, evidence="HTTP vs independent committed SQL")
        return ids

    def lookup(label, key, expected):
        a.phase = label
        scope = a.scopes["a"]
        assert scope.account_id == "a" and scope.multi_user_enabled
        try:
            row = projects._require_project_account_scope(key, scope)
            status = 200
        except HTTPException as exc:
            row = {}
            status = exc.status_code
        canonical = next((r for r in f.projects() if r["id"] == key), None)
        a.check(label, status == expected and (status != 200 or row["name"] == canonical["name"]),
                internal=True, status=status, expected=expected, canonical=canonical)

    prior = observe("project-current", p)
    lookup("project-lookup", 101, 200)
    lookup("project-denied", 102, 403)
    lookup("project-missing", 109, 404)
    observe("project-foreign-list", p, "B")
    observe("project-empty", p, "empty")
    observe("thread-current", t)
    observe("thread-page-full", t + "?limit=2&offset=0", expected=[203, 202])
    observe("thread-page-final", t + "?limit=2&offset=2", expected=[201])
    observe("thread-page-empty", t + "?limit=2&offset=3", expected=[])
    observe("thread-exact", t + "/201", expected=[201])
    observe("thread-foreign", t + "/204", expected="deny")
    observe("thread-empty", t, "empty")
    for resource, path in (("project", p), ("thread", t)):
        for key in ("wrong", "unstored", "revoked", None):
            observe(f"{resource}-denial-{key}", path, key, "deny")
    with patch.object(f.db, "list_projects", side_effect=OSError("synthetic read outage")):
        after = observe("project-outage", p, expected="unavailable")
        a.log("prior-observation", prior=prior, response=after, fresh_absence=False)
        lookup("project-outage-lookup", 101, 503)
    with patch.object(f.db, "list_chat_threads", side_effect=OSError("synthetic read outage")):
        observe("thread-outage", t, expected="unavailable")
    with patch.object(f.db, "list_chat_threads", return_value=[None]):
        observe("thread-malformed", t, expected="unavailable")
    one = next(row for row in f.projects() if row["id"] == 101)
    with patch.object(f.db, "list_projects", return_value=[one]):
        observe("project-syntactically-truncated", p)
    f.revoke("A")
    observe("project-revoked-after-read", p, expected="deny")
    observe("thread-revoked-after-read", t, expected="deny")
    a.check("no-write", originals == (f.projects(), f.threads()))


if __name__ == "__main__":
    run("04B", measure)
