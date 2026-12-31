"""Explicit statement evidence for synthetic Project readers in route tests."""

from copy import deepcopy


def project_reader(read):
    def list_projects(*, observe=None):
        rows = read()
        if observe is not None:
            observe(deepcopy(rows))
        return rows

    return list_projects


def bind_mock_project_reader(db):
    db.list_projects.side_effect = project_reader(lambda: db.list_projects.return_value)
