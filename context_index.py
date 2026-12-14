"""Local, project-scoped retrieval index with exact evidence and bounded injection."""
import hashlib
from itertools import zip_longest
import os
import re
import sqlite3
from pathlib import Path
from contextlib import closing

WORDS = re.compile(r"[\w-]+", re.UNICODE)
IGNORED = {".git", ".venv", "node_modules", "__pycache__", ".env", ".aws", ".codex"}
EXTENSIONS = {".txt", ".md", ".py", ".ts", ".js", ".json", ".yaml", ".yml", ".ps1"}
ALIASES = {"outage": ("incident", "unavailable"), "ownership": ("owner", "custodian"),
           "deadline": ("due", "milestone"), "repair": ("recover", "restore")}


class ContextIndex:
    def __init__(self, db: Path):
        self.db = db
        with closing(self.connect()) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS sources(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL);
                CREATE VIRTUAL TABLE IF NOT EXISTS evidence USING fts5(
                    path UNINDEXED, first_line UNINDEXED, text, tokenize='unicode61'
                );
                CREATE TABLE IF NOT EXISTS standalone_sources(path TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS tree_sources(
                    root TEXT NOT NULL, path TEXT PRIMARY KEY
                );
                CREATE TABLE IF NOT EXISTS memory(
                    name TEXT PRIMARY KEY, note TEXT NOT NULL, updated TEXT NOT NULL
                );
            """)

    def connect(self):
        return sqlite3.connect(self.db, timeout=15)

    def update(self, name: str, text: str):
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM tree_sources WHERE path = ?", (name,)).fetchone():
                raise ValueError("Update the managed source on disk before synchronizing its tree")
            changed = self._replace_source(conn, name, text)
            conn.execute("INSERT OR IGNORE INTO standalone_sources VALUES (?)", (name,))
            return changed

    @staticmethod
    def _replace_source(conn, name, text):
        digest = hashlib.sha256(text.encode()).hexdigest()
        previous = conn.execute("SELECT sha256 FROM sources WHERE path = ?", (name,)).fetchone()
        if previous == (digest,):
            return False
        conn.execute("DELETE FROM evidence WHERE path = ?", (name,))
        rows = ((name, number, block) for number, block in split_text(text))
        conn.executemany("INSERT INTO evidence(path, first_line, text) VALUES (?, ?, ?)", rows)
        conn.execute("INSERT OR REPLACE INTO sources VALUES (?, ?)", (name, digest))
        return True

    def index_tree(self, root: Path):
        """Atomically refresh managed files; prune only sources previously owned by this root."""
        root = root.resolve(strict=True)
        root_id = os.path.normcase(str(root))

        def report_walk_error(error):
            raise error

        indexed = 0
        seen = set()
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            for folder, directories, filenames in os.walk(root, onerror=report_walk_error):
                directories[:] = sorted(name for name in directories if name not in IGNORED and not name.startswith("."))
                for filename in sorted(filenames):
                    path = Path(folder) / filename
                    if filename.startswith(".") or path.suffix.lower() not in EXTENSIONS:
                        continue
                    if any(word in path.stem.lower() for word in ("secret", "credential", "private-key")):
                        continue
                    if not path.resolve().is_relative_to(root) or path.stat().st_size > 2_000_000:
                        continue
                    name = path.relative_to(root).as_posix()
                    owner = conn.execute("SELECT root FROM tree_sources WHERE path = ?", (name,)).fetchone()
                    if owner and owner != (root_id,):
                        raise ValueError("Managed source path belongs to another root: " + name)
                    if not owner and conn.execute("SELECT 1 FROM standalone_sources WHERE path = ?", (name,)).fetchone():
                        raise ValueError("Managed source path conflicts with a standalone source: " + name)
                    text = path.read_text(encoding="utf-8")
                    indexed += self._replace_source(conn, name, text)
                    conn.execute("INSERT OR IGNORE INTO tree_sources VALUES (?, ?)", (root_id, name))
                    seen.add(name)
            current = conn.execute("SELECT path FROM tree_sources WHERE root = ?", (root_id,)).fetchall()
            for (name,) in current:
                if name not in seen:
                    conn.execute("DELETE FROM evidence WHERE path = ?", (name,))
                    conn.execute("DELETE FROM sources WHERE path = ?", (name,))
                    conn.execute("DELETE FROM tree_sources WHERE path = ?", (name,))
        return indexed

    def remember(self, name: str, note: str):
        if not name.strip() or not note.strip() or len(note.encode()) > 4096:
            raise ValueError("Project notes need a name and at most 4096 bytes")
        with closing(self.connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO memory VALUES (?, ?, datetime('now'))", (name, note))

    def recall(self, name: str):
        with closing(self.connect()) as conn:
            row = conn.execute("SELECT note FROM memory WHERE name = ?", (name,)).fetchone()
        return row[0] if row else None

    def retrieve(self, query: str, limit=8):
        terms = tuple(dict.fromkeys(WORDS.findall(query.lower())))[:20]
        if not terms or not 1 <= limit <= 100:
            return []
        expanded = dict.fromkeys(word for term in terms for word in (term, *ALIASES.get(term, ())))
        def fts_phrase(value):
            return '"' + value.replace('"', '""') + '"'
        expression = " OR ".join(fts_phrase(word) for word in expanded)
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT path, first_line, text FROM evidence WHERE evidence MATCH ? ORDER BY bm25(evidence) LIMIT ?",
                (expression, limit * 8),
            ).fetchall()
        return sorted(rows, key=lambda row: -sum(bool(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', row[2], re.I)) for term in terms))[:limit]

    def assemble(self, queries, budget_bytes=6000):
        groups = (self.retrieve(query) for query in queries)
        nodes = (row for rank in zip_longest(*groups) for row in rank if row is not None)
        collected, used = {}, 0
        for path, line, text in nodes:
            key = path, line, text
            block = f"[{path}:{line}]\n{text}\n"
            cost = len(block.encode())
            if key not in collected and used + cost <= budget_bytes:
                collected[key] = block
                used += cost
        return "".join(collected.values())


def split_text(text, max_chars=1200):
    """Split at line boundaries when possible, preserving original evidence text."""
    line_number, block, first = 1, "", 1
    for line in text.splitlines(keepends=True):
        if block and len(block) + len(line) > max_chars:
            yield first, block
            block = ""
        while len(line) > max_chars:
            yield line_number, line[:max_chars]
            line = line[max_chars:]
        if line:
            if not block:
                first = line_number
            block += line
        line_number += 1
    if block:
        yield first, block
