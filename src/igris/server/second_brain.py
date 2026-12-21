"""Second Brain: local, read-only search over the user's Knowledge Base.

Files under the knowledge root (default ``<Documents>/Knowledge Base``, created
on first run; override with ``IGRIS_KNOWLEDGE_ROOT``) are indexed into
``~/.igris/second_brain.db`` (SQLite FTS5). The knowledge folder is only ever
indexed read-only; the index, database and temp files live under ``~/.igris``.
No note content leaves the PC except as tool output to the brain the user
already talks to.
"""

from __future__ import annotations

import html
import logging
import os
import re
import sqlite3
import threading
import time
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from igris.core.paths import get_config_dir
from igris.knowledge_paths import ensure_knowledge_root, knowledge_root
from igris.server.igris_safety import request_guard

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(request_guard)])

EXTENSIONS = {
    ".md",
    ".markdown",
    ".mdown",
    ".txt",
    ".rst",
    ".html",
    ".htm",
    ".pdf",
    ".docx",
    ".json",
    ".csv",
}
_SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".obsidian",
    ".trash",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "$RECYCLE.BIN",
    "System Volume Information",
}
MAX_FILE_BYTES = 30 * 1024 * 1024
MAX_TEXT_CHARS = 1_500_000
CHUNK_CHARS = 1000
CHUNK_OVERLAP = 140
AUTO_RESCAN_SECONDS = 6 * 3600
SCHEMA_VERSION = "1"

_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "but",
    "by",
    "can",
    "could",
    "did",
    "do",
    "does",
    "for",
    "from",
    "had",
    "has",
    "have",
    "he",
    "her",
    "his",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "me",
    "my",
    "of",
    "on",
    "or",
    "our",
    "she",
    "should",
    "so",
    "some",
    "that",
    "the",
    "their",
    "them",
    "then",
    "there",
    "these",
    "they",
    "this",
    "to",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "will",
    "with",
    "would",
    "you",
    "your",
}

_SCAN_LOCK = threading.Lock()
_SCHEMA_LOCK = threading.Lock()
_SCHEMA_READY = False
_STATE: dict[str, Any] = {
    "running": False,
    "phase": "idle",
    "done": 0,
    "total": 0,
    "current": "",
    "started_at": 0.0,
    "finished_at": 0.0,
    "indexed": 0,
    "skipped": 0,
    "failed": 0,
    "deleted": 0,
    "error": "",
}


# -- paths / database ------------------------------------------------------------


def db_path() -> Path:
    return get_config_dir() / "second_brain.db"


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    with _SCHEMA_LOCK:
        if _SCHEMA_READY:
            return
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS files (
                path TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT '',
                ext TEXT NOT NULL DEFAULT '',
                size INTEGER NOT NULL DEFAULT 0,
                mtime REAL NOT NULL DEFAULT 0,
                chars INTEGER NOT NULL DEFAULT 0,
                chunks INTEGER NOT NULL DEFAULT 0,
                indexed_at REAL NOT NULL DEFAULT 0,
                error TEXT NOT NULL DEFAULT ''
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(
                path UNINDEXED, line UNINDEXED, title, text,
                tokenize='porter unicode61'
            );
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
            """
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)",
            (SCHEMA_VERSION,),
        )
        conn.commit()
        _SCHEMA_READY = True


def _meta_get(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row else default


def _meta_set(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, str(value))
    )


# -- text extraction -------------------------------------------------------------


def _io_path(path: Path) -> str:
    """Windows extended-length path for deep Knowledge Base folders (>260 chars)."""
    text = str(path)
    if os.name == "nt" and len(text) >= 240 and not text.startswith("\\\\?\\"):
        return "\\\\?\\" + str(path.resolve())
    return text


def _read_bytes(path: Path, limit: int | None = None) -> bytes:
    with open(_io_path(path), "rb") as fh:
        return fh.read() if limit is None else fh.read(limit)


def _decode_bytes(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


class _HTMLText(HTMLParser):
    _SKIP = {"script", "style", "noscript", "svg", "template", "head"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = True
        if tag in self._SKIP:
            self._skip += 1
        if tag in (
            "br",
            "p",
            "div",
            "li",
            "tr",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "section",
            "article",
            "blockquote",
        ):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        if tag in self._SKIP and self._skip:
            self._skip -= 1
        if tag in (
            "p",
            "div",
            "li",
            "tr",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "section",
            "article",
            "blockquote",
        ):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
            return
        if self._skip:
            return
        self.parts.append(data)


def _html_to_text(raw: str) -> tuple[str, str]:
    parser = _HTMLText()
    try:
        parser.feed(raw)
        parser.close()
    except Exception:
        # fall back to a crude tag strip
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw)), ""
    text = "".join(parser.parts)
    return text, html.unescape(parser.title).strip()


def _docx_to_text(path: Path) -> str:
    with zipfile.ZipFile(_io_path(path)) as zf:
        names = [
            n
            for n in zf.namelist()
            if n == "word/document.xml"
            or n.startswith("word/header")
            or n.startswith("word/footer")
        ]
        parts: list[str] = []
        for name in sorted(names, key=lambda n: (n != "word/document.xml", n)):
            if name not in zf.namelist():
                continue
            xml = zf.read(name).decode("utf-8", errors="replace")
            xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
            xml = re.sub(r"</w:p>", "\n", xml)
            xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
            xml = re.sub(r"<[^>]+>", "", xml)
            parts.append(html.unescape(xml))
        return "\n".join(parts)


def _pdf_to_text(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except Exception as exc:  # pragma: no cover - depends on venv
        raise RuntimeError(
            "PDF reader not installed (add pypdf to the environment)"
        ) from exc
    reader = PdfReader(_io_path(path))
    if getattr(reader, "is_encrypted", False):
        try:
            reader.decrypt("")
        except Exception:
            pass
    pages: list[str] = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception as exc:
            logger.debug("PDF page extract failed in %s: %s", path.name, exc)
    return "\n\n".join(pages)


def _extract_text(path: Path, ext: str) -> str:
    if ext in (".html", ".htm"):
        raw = _decode_bytes(_read_bytes(path, MAX_FILE_BYTES * 2))
        text, _ = _html_to_text(raw)
        return text[:MAX_TEXT_CHARS]
    if ext == ".pdf":
        return _pdf_to_text(path)[:MAX_TEXT_CHARS]
    if ext == ".docx":
        return _docx_to_text(path)[:MAX_TEXT_CHARS]
    raw = _read_bytes(path, MAX_TEXT_CHARS * 4)
    return _decode_bytes(raw)[:MAX_TEXT_CHARS]


def _title_for(path: Path, ext: str, text: str) -> str:
    if ext in (".html", ".htm"):
        try:
            raw_head = _decode_bytes(_read_bytes(path, 65536))
            _, found = _html_to_text(raw_head)
            if found:
                return found[:200]
        except OSError:
            pass
    if ext in (".md", ".markdown", ".mdown", ".txt", ".rst"):
        for line in text.splitlines()[:12]:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                heading = stripped.lstrip("#").strip()
                if heading:
                    return heading[:200]
            m = re.match(r"^(.+)\n[=~-]{3,}\s*$", "\n".join(text.splitlines()[:12]))
            if m:
                return m.group(1).strip()[:200]
            break
    stem = path.stem.replace("_", " ").strip()
    return (stem or path.name)[:200]


# -- chunking --------------------------------------------------------------------


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _chunk_text(text: str) -> list[tuple[int, str]]:
    """Split normalized text into ~CHUNK_CHARS passages with line numbers."""
    if not text:
        return []
    out: list[tuple[int, str]] = []
    n = len(text)
    start = 0
    while start < n:
        end = min(n, start + CHUNK_CHARS)
        if end < n:
            window = text[start:end]
            para = window.rfind("\n\n")
            line = window.rfind("\n")
            sent = window.rfind(". ")
            cut = max(para, line, sent)
            if cut > int(CHUNK_CHARS * 0.45):
                end = start + cut + (1 if cut == line or cut == para else 1)
        piece = text[start:end].strip()
        if piece:
            line_no = text.count("\n", 0, start) + 1
            out.append((line_no, piece))
        if end >= n:
            break
        start = max(start + 1, end - CHUNK_OVERLAP)
    return out


# -- scanning / indexing ---------------------------------------------------------


def _scan_files(root: Path) -> dict[str, tuple[Path, os.stat_result]]:
    found: dict[str, tuple[Path, os.stat_result]] = {}
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    name = entry.name
                    if name.startswith("."):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if name in _SKIP_DIRS:
                                continue
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            ext = os.path.splitext(name)[1].lower()
                            if ext not in EXTENSIONS:
                                continue
                            stat = entry.stat(follow_symlinks=False)
                            if stat.st_size <= 0 or stat.st_size > MAX_FILE_BYTES:
                                continue
                            full = Path(entry.path)
                            rel = full.relative_to(root).as_posix()
                            found[rel] = (full, stat)
                    except OSError:
                        continue
        except OSError as exc:
            logger.debug("Second Brain could not list %s: %s", current, exc)
    return found


def _index_one(
    conn: sqlite3.Connection, rel: str, full: Path, stat: os.stat_result
) -> int:
    ext = full.suffix.lower()
    now = time.time()
    try:
        text = _extract_text(full, ext)
        norm = _normalize_text(text)
        title = _title_for(full, ext, norm)
        chunks = _chunk_text(norm)
        conn.execute("DELETE FROM chunks WHERE path = ?", (rel,))
        conn.execute("DELETE FROM files WHERE path = ?", (rel,))
        if chunks:
            conn.executemany(
                "INSERT INTO chunks (path, line, title, text) VALUES (?,?,?,?)",
                [(rel, line_no, title, piece) for line_no, piece in chunks],
            )
        conn.execute(
            "INSERT INTO files (path, title, ext, size, mtime, chars, chunks, indexed_at, error) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                rel,
                title,
                ext,
                stat.st_size,
                stat.st_mtime,
                len(norm),
                len(chunks),
                now,
                "",
            ),
        )
        conn.commit()
        return len(chunks)
    except Exception as exc:
        try:
            conn.rollback()
            conn.execute("DELETE FROM chunks WHERE path = ?", (rel,))
            conn.execute("DELETE FROM files WHERE path = ?", (rel,))
            if isinstance(exc, FileNotFoundError):
                conn.commit()
                raise
            conn.execute(
                "INSERT INTO files (path, title, ext, size, mtime, chars, chunks, indexed_at, error) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    rel,
                    full.stem.replace("_", " "),
                    ext,
                    stat.st_size,
                    stat.st_mtime,
                    0,
                    0,
                    now,
                    str(exc)[:400],
                ),
            )
            conn.commit()
        except Exception:
            pass
        raise


def reindex(force: bool = False) -> dict[str, Any]:
    """Incrementally index the knowledge root (blocking). Safe to call often."""
    if not _SCAN_LOCK.acquire(blocking=False):
        return {"started": False, "running": True, "status": status()}
    try:
        root = ensure_knowledge_root()
        started = time.time()
        _STATE.update(
            running=True,
            phase="scanning",
            done=0,
            total=0,
            current="",
            started_at=started,
            finished_at=0.0,
            indexed=0,
            skipped=0,
            failed=0,
            deleted=0,
            error="",
        )
        if not root.is_dir():
            _STATE.update(
                running=False,
                phase="idle",
                finished_at=time.time(),
                error=f"Knowledge folder not found: {root}",
            )
            return {
                "started": True,
                "running": False,
                "error": _STATE["error"],
                "status": status(),
            }
        conn = _connect()
        try:
            _ensure_schema(conn)
            root_resolved = root.resolve()
            found = _scan_files(root_resolved)
            existing = {
                row["path"]: (row["mtime"], row["size"], row["error"])
                for row in conn.execute(
                    "SELECT path, mtime, size, error FROM files"
                ).fetchall()
            }
            to_delete = [p for p in existing if p not in found]
            to_index: list[tuple[str, Path, os.stat_result]] = []
            for rel, (full, stat) in found.items():
                old = existing.get(rel)
                if (
                    not force
                    and old
                    and abs(old[0] - stat.st_mtime) < 1e-6
                    and old[1] == stat.st_size
                    and not old[2]
                ):
                    continue
                to_index.append((rel, full, stat))
            _STATE.update(
                phase="indexing" if to_index else "cleanup",
                total=len(to_index),
                skipped=len(found) - len(to_index),
                done=0,
            )
            if to_delete:
                for i in range(0, len(to_delete), 200):
                    batch = to_delete[i : i + 200]
                    marks = ",".join("?" for _ in batch)
                    conn.execute(f"DELETE FROM chunks WHERE path IN ({marks})", batch)
                    conn.execute(f"DELETE FROM files WHERE path IN ({marks})", batch)
                conn.commit()
                _STATE["deleted"] = len(to_delete)
            for pos, (rel, full, stat) in enumerate(to_index, start=1):
                _STATE.update(done=pos, current=rel)
                try:
                    _index_one(conn, rel, full, stat)
                    _STATE["indexed"] += 1
                except Exception:
                    _STATE["failed"] += 1
            _meta_set(conn, "last_scan", time.time())
            conn.commit()
            _STATE.update(
                running=False, phase="idle", current="", finished_at=time.time()
            )
            return {"started": True, "running": False, "status": status()}
        except Exception as exc:
            logger.warning("Second Brain reindex failed: %s", exc, exc_info=True)
            _STATE.update(
                running=False,
                phase="idle",
                finished_at=time.time(),
                error=str(exc)[:400],
            )
            return {
                "started": True,
                "running": False,
                "error": str(exc),
                "status": status(),
            }
        finally:
            conn.close()
    finally:
        _SCAN_LOCK.release()


def reindex_async(force: bool = False) -> dict[str, Any]:
    if _STATE["running"]:
        return {"started": False, "running": True, "status": status()}
    threading.Thread(
        target=reindex,
        kwargs={"force": force},
        daemon=True,
        name="igris-second-brain-index",
    ).start()
    time.sleep(0.05)
    return {"started": True, "running": _STATE["running"], "status": status()}


def start() -> None:
    """Server startup hook: index in the background, never block boot."""

    def loop() -> None:
        time.sleep(3)
        try:
            ensure_knowledge_root()
            st = status()
            if st.get("root_exists") and (
                st.get("chunks", 0) == 0
                or time.time() - float(st.get("last_scan") or 0) > AUTO_RESCAN_SECONDS
            ):
                reindex()
        except Exception as exc:
            logger.warning("Second Brain startup index skipped: %s", exc)
        while True:
            time.sleep(AUTO_RESCAN_SECONDS)
            try:
                if knowledge_root().is_dir() and not _STATE["running"]:
                    reindex()
            except Exception as exc:
                logger.warning("Second Brain periodic index failed: %s", exc)

    threading.Thread(target=loop, daemon=True, name="igris-second-brain").start()


def status() -> dict[str, Any]:
    root = knowledge_root()
    out: dict[str, Any] = {
        "root": str(root),
        "root_exists": root.is_dir(),
        "db_path": str(db_path()),
        "files": 0,
        "chunks": 0,
        "errors": 0,
        "by_ext": {},
        "db_bytes": 0,
        "last_scan": 0.0,
        "indexing": dict(_STATE),
    }
    try:
        if db_path().exists():
            out["db_bytes"] = db_path().stat().st_size
        conn = _connect()
        try:
            _ensure_schema(conn)
            out["files"] = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            out["chunks"] = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            out["errors"] = conn.execute(
                "SELECT COUNT(*) FROM files WHERE error != ''"
            ).fetchone()[0]
            out["by_ext"] = {
                row["ext"]: {"files": row[1], "chunks": row[2]}
                for row in conn.execute(
                    "SELECT ext, COUNT(*), COALESCE(SUM(chunks),0) FROM files GROUP BY ext ORDER BY COUNT(*) DESC"
                ).fetchall()
            }
            try:
                out["last_scan"] = float(_meta_get(conn, "last_scan", "0") or 0)
            except ValueError:
                out["last_scan"] = 0.0
        finally:
            conn.close()
    except Exception as exc:
        out["error"] = str(exc)
    return out


# -- search / read ---------------------------------------------------------------


def _query_terms(query: str) -> list[str]:
    tokens = re.findall(
        r"[\w\u00c0-\u024f]+", str(query or "").lower(), flags=re.UNICODE
    )
    seen: set[str] = set()
    out: list[str] = []
    for token in tokens:
        if len(token) < 2 and token.isascii():
            continue
        if token not in seen:
            seen.add(token)
            out.append(token[:64])
    return out[:12]


def _fts_match(terms: list[str], op: str) -> str:
    joiner = f" {op} "
    return joiner.join(f'"{t}"*' for t in terms)


def search(query: str, limit: int = 8) -> list[dict[str, Any]]:
    terms = _query_terms(query)
    if not terms:
        return []
    meaningful = [t for t in terms if t not in _STOPWORDS] or terms
    limit = max(1, min(int(limit or 8), 25))
    db = db_path()
    if not db.exists():
        return []
    conn = _connect()
    try:
        _ensure_schema(conn)
        if conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0:
            return []
        attempts = [_fts_match(meaningful, "AND")]
        if len(meaningful) > 1:
            attempts.append(_fts_match(meaningful, "OR"))
        rows: list[sqlite3.Row] = []
        for match in attempts:
            try:
                rows = conn.execute(
                    """
                    SELECT path, line, title,
                           snippet(chunks, 3, '', '', '…', 22) AS snippet,
                           bm25(chunks, 0.0, 0.0, 2.5, 1.0) AS rank
                    FROM chunks
                    WHERE chunks MATCH ?
                    ORDER BY rank
                    LIMIT ?
                    """,
                    (match, limit),
                ).fetchall()
            except sqlite3.OperationalError as exc:
                logger.debug("Second Brain query %r failed: %s", match, exc)
                rows = []
            if rows:
                break
        return [
            {
                "path": row["path"],
                "title": row["title"] or Path(row["path"]).stem,
                "line": int(row["line"] or 1),
                "snippet": re.sub(r"\s+", " ", row["snippet"] or "").strip(),
                "score": round(float(row["rank"] or 0.0), 4),
            }
            for row in rows
        ]
    finally:
        conn.close()


def _safe_path(raw: str) -> Path:
    root = knowledge_root().resolve()
    text = str(raw or "").strip().strip('"')
    if not text or "\x00" in text:
        raise ValueError("file path is required")
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("path is outside the Knowledge Base")
    if not resolved.is_file():
        raise ValueError(f"file not found in the Knowledge Base: {raw}")
    return resolved


def read_file(raw_path: str, start_line: int = 1, lines: int = 80) -> dict[str, Any]:
    path = _safe_path(raw_path)
    ext = path.suffix.lower()
    if ext in (".pdf", ".docx", ".html", ".htm"):
        text = _extract_text(path, ext)
        title = (
            _title_for(path, ext, text)
            if ext != ".html" and ext != ".htm"
            else _title_for(path, ext, "")
        )
    else:
        text = _decode_bytes(_read_bytes(path, MAX_FILE_BYTES))
        title = _title_for(path, ext, text)
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    all_lines = norm.splitlines()
    total = len(all_lines)
    start = max(1, int(start_line or 1))
    count = max(1, min(int(lines or 80), 400))
    end = min(total, start + count - 1)
    chunk = all_lines[start - 1 : end]
    rel = path.relative_to(knowledge_root().resolve()).as_posix()
    return {
        "path": rel,
        "title": title,
        "total_lines": total,
        "start_line": start,
        "end_line": end,
        "text": "\n".join(chunk),
        "lines": [{"n": i, "text": line} for i, line in enumerate(chunk, start=start)],
    }


# -- voice tools -----------------------------------------------------------------


def _fn(
    name: str,
    desc: str,
    props: dict[str, Any] | None = None,
    required: list[str] | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"type": "object", "properties": props or {}}
    if required:
        params["required"] = required
    return {
        "type": "function",
        "function": {"name": name, "description": desc, "parameters": params},
    }


TOOLS = [
    _fn(
        "second_brain_search",
        "Search the user's personal Knowledge Base (their own notes, documents and PDFs; local, read-only). "
        "Use it for questions about what the user wrote, saved, studies or knows. Returns matching passages "
        "with title, path and line so you can cite them.",
        {
            "query": {
                "type": "string",
                "description": "What to look for (keywords or a question).",
            },
            "limit": {
                "type": "integer",
                "description": "How many passages (1-10), default 5.",
            },
        },
        ["query"],
    ),
    _fn(
        "second_brain_read",
        "Read a passage of a document from the user's Knowledge Base by its path (from second_brain_search).",
        {
            "path": {
                "type": "string",
                "description": "Path returned by second_brain_search.",
            },
            "start_line": {
                "type": "integer",
                "description": "First line to read, default 1.",
            },
            "lines": {
                "type": "integer",
                "description": "How many lines (1-120), default 60.",
            },
        },
        ["path"],
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def run(name: str, args: dict[str, Any], said: str) -> Any:
    args = args or {}
    try:
        if name == "second_brain_search":
            query = str(args.get("query", "")).strip()
            if not query:
                return "What should I search for in your Knowledge Base?"
            try:
                limit = int(args.get("limit") or 5)
            except (TypeError, ValueError):
                limit = 5
            hits = search(query, limit=limit)
            if not hits:
                st = status()
                if not st.get("root_exists"):
                    return f"Knowledge Base folder not found at {st.get('root')}. Nothing has been indexed."
                if st.get("files", 0) == 0:
                    if not st.get("indexing", {}).get("running"):
                        reindex_async()
                    return "Your Knowledge Base is being indexed right now. Try again in a moment."
                return f"No matching passages in the Knowledge Base for {query!r}."
            lines = [f"Second Brain results for {query!r}:"]
            for i, hit in enumerate(hits, start=1):
                lines.append(
                    f"[{i}] {hit['title']} — {hit['path']} (line {hit['line']})"
                )
                lines.append("    " + hit["snippet"][:320])
            lines.append(
                "Cite the title and path; call second_brain_read to see more of a document."
            )
            return "\n".join(lines)[:3800]

        if name == "second_brain_read":
            raw_path = str(args.get("path", "")).strip()
            try:
                start_line = int(args.get("start_line") or 1)
                lines_n = int(args.get("lines") or 60)
            except (TypeError, ValueError):
                start_line, lines_n = 1, 60
            data = read_file(raw_path, start_line=start_line, lines=min(lines_n, 120))
            head = f"{data['title']} — {data['path']} (lines {data['start_line']}-{data['end_line']} of {data['total_lines']})"
            body = "\n".join(f"{ln['n']}: {ln['text']}" for ln in data["lines"])
            return (head + "\n" + body)[:4200]

        return f"Unknown Second Brain tool {name}."
    except ValueError as exc:
        return str(exc)
    except Exception as exc:
        logger.warning("Second Brain tool %s failed: %s", name, exc)
        return f"Second Brain error: {exc}"


# -- HTTP ------------------------------------------------------------------------


class ReindexBody(BaseModel):
    force: bool = False


@router.get("/v1/igris/knowledge/status")
def knowledge_status() -> dict[str, Any]:
    return status()


@router.post("/v1/igris/knowledge/reindex")
def knowledge_reindex(body: ReindexBody | None = None) -> dict[str, Any]:
    return reindex_async(force=bool(body.force) if body else False)


@router.get("/v1/igris/knowledge/search")
def knowledge_search(q: str = "", limit: int = 8) -> dict[str, Any]:
    return {"query": q, "results": search(q, limit=limit)}


@router.get("/v1/igris/knowledge/file")
def knowledge_file(path: str, start: int = 1, lines: int = 120) -> dict[str, Any]:
    try:
        return read_file(path, start_line=start, lines=lines)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
