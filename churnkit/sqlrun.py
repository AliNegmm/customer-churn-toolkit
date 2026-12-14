"""Run a .sql file statement by statement and return each query's result."""
from __future__ import annotations

import re
from pathlib import Path


def split_statements(sql: str) -> list[tuple[str, str]]:
    """Split a script into statements (ending in ';' at the end of a line).

    Each statement is paired with a title from the comment block above it: the first
    numbered line ("-- 2. Cohort retention ...") if there is one, otherwise the first line.
    """
    out, comments, body = [], [], []
    for line in sql.splitlines():
        s = line.strip()
        if not body:
            if s.startswith("--"):
                comments.append(s.lstrip("-").strip())
                continue
            if not s:
                continue
        body.append(line)
        if s.endswith(";") and not s.startswith("--"):
            numbered = [c for c in comments if re.match(r"^\d+\.", c)]
            title = numbered[0] if numbered else (comments[0] if comments else "")
            out.append((title, "\n".join(body).rstrip().rstrip(";")))
            comments, body = [], []
    if any(b.strip() and not b.strip().startswith("--") for b in body):
        out.append((comments[0] if comments else "", "\n".join(body)))
    return out


def run_file(path: str | Path, duckdb_module, con=None):
    con = con or duckdb_module.connect()
    results = []
    for title, stmt in split_statements(Path(path).read_text(encoding="utf-8")):
        rel = con.sql(stmt)
        first = stmt.lstrip().split(None, 1)[0].upper()
        if rel is not None and first in {"SELECT", "WITH", "FROM", "SUMMARIZE", "DESCRIBE", "VALUES"}:
            results.append((title, rel.df()))
    return results
