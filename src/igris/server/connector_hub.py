"""Connector & MCP Hub: one place for Igris's external connections.

Reuses the framework's connector credentials and OAuth flow:
- Google (Drive, Tasks, Contacts; Gmail/Calendar share the same OAuth files)
  stored under ``~/.igris/connectors/*.json`` via ``/v1/connectors`` OAuth.
- GitHub notifications (PAT, validated + saved through the framework connector).
- RSS / News feeds (SSRF-checked through the framework NewsRSSConnector).

Adds an MCP server hub (``~/.igris/mcp_servers.json``): stdio commands or
streamable-HTTP endpoints using the framework's MCPClient/transports. Cached
tool lists are exposed to Igris's voice brain as ``mcp_<server>_<tool>``
functions (returned as untrusted data, and covered by Permission Center).
"""

from __future__ import annotations

import json
import logging
import re
import shlex
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from igris.core.paths import get_config_dir
from igris.server.igris_safety import request_guard

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(request_guard)])

GOOGLE_SERVICES = (
    ("gdrive", "Drive", "gdrive.json"),
    ("google_tasks", "Tasks", "google_tasks.json"),
    ("gcontacts", "Contacts", "gcontacts.json"),
    ("gmail", "Gmail", "gmail.json"),
    ("gcalendar", "Calendar", "gcalendar.json"),
)
MCP_TIMEOUT = 20.0
MCP_CALL_TIMEOUT = 60.0
MAX_MCP_TOOLS = 40

_LOCK = threading.RLock()


def _connectors_dir() -> Path:
    return get_config_dir() / "connectors"


def _mcp_path() -> Path:
    return get_config_dir() / "mcp_servers.json"


def _mcp_cache_path() -> Path:
    return get_config_dir() / "mcp_tools_cache.json"


def _load_json(path: Path, default: Any) -> Any:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from igris.security.file_utils import secure_write_json

        secure_write_json(path, data)
    except Exception:
        path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )


# -- Google Workspace ------------------------------------------------------------


def google_status() -> dict[str, Any]:
    try:
        from igris.connectors.oauth import (
            get_client_credentials,
            get_provider_for_connector,
            load_tokens,
        )

        provider = get_provider_for_connector("gdrive")
        has_client = bool(get_client_credentials(provider)) if provider else False
        connected: dict[str, bool] = {}
        for cid, _label, filename in GOOGLE_SERVICES:
            found = False
            for name in (filename, "google.json"):
                tokens = load_tokens(str(_connectors_dir() / name)) or {}
                if (
                    tokens.get("access_token")
                    or tokens.get("token")
                    or tokens.get("refresh_token")
                ):
                    found = True
                    break
            connected[cid] = found
        return {
            "oauth_client": has_client,
            "connected": connected,
            "any_connected": any(connected.values()),
            "setup_url": provider.setup_url if provider else "",
        }
    except Exception as exc:
        logger.debug("Google connector status failed: %s", exc)
        return {
            "oauth_client": False,
            "connected": {},
            "any_connected": False,
            "setup_url": "",
        }


def save_google_client(client_id: str, client_secret: str) -> dict[str, Any]:
    client_id = str(client_id or "").strip()
    client_secret = str(client_secret or "").strip()
    if not client_id or not client_secret:
        raise ValueError("Google Client ID and Client Secret are both required.")
    if ".apps.googleusercontent.com" not in client_id:
        raise ValueError(
            "That doesn't look like a Google OAuth Client ID (expected ...apps.googleusercontent.com)."
        )
    from igris.connectors.oauth import (
        get_provider_for_connector,
        save_client_credentials,
    )

    provider = get_provider_for_connector("gdrive")
    if provider is None:
        raise RuntimeError("Google OAuth provider is not available.")
    save_client_credentials(provider, client_id, client_secret)
    return google_status()


def _google_creds_path(module: Any) -> str:
    from igris.connectors.oauth import load_tokens, resolve_google_credentials

    path = resolve_google_credentials(module._DEFAULT_CREDENTIALS_PATH)
    tokens = load_tokens(path) or {}
    if not (
        tokens.get("access_token") or tokens.get("token") or tokens.get("refresh_token")
    ):
        raise RuntimeError(
            "Google isn't connected yet. Open Connect in the HUD and connect Google first."
        )
    return path


def _drive_query(query: str) -> str:
    q = str(query or "").strip()
    if not q:
        return "trashed = false"
    safe = q.replace("\\", "\\\\").replace("'", "\\'")[:200]
    return f"trashed = false and fullText contains '{safe}'"


def _drive_list_files(token: str, query: str, limit: int) -> dict[str, Any]:
    params = {
        "q": _drive_query(query),
        "pageSize": max(1, min(int(limit), 25)),
        "fields": "files(id,name,mimeType,modifiedTime,webViewLink)",
        "orderBy": "modifiedTime desc",
        "includeItemsFromAllDrives": "true",
        "supportsAllDrives": "true",
    }
    resp = httpx.get(
        "https://www.googleapis.com/drive/v3/files",
        headers={"Authorization": f"Bearer {token}"},
        params=params,
        timeout=30.0,
    )
    resp.raise_for_status()
    return resp.json()


def drive_search(query: str, limit: int = 8) -> list[dict[str, Any]]:
    from igris.connectors import gdrive
    from igris.connectors.google_auth import call_with_refresh

    path = _google_creds_path(gdrive)
    data = call_with_refresh(_drive_list_files, path, query, limit)
    return [
        {
            "id": f.get("id", ""),
            "name": f.get("name", ""),
            "mimeType": f.get("mimeType", ""),
            "modifiedTime": f.get("modifiedTime", ""),
            "webViewLink": f.get("webViewLink", ""),
        }
        for f in (data.get("files") or [])
        if isinstance(f, dict)
    ]


def _drive_meta(token: str, file_id: str) -> dict[str, Any]:
    resp = httpx.get(
        f"https://www.googleapis.com/drive/v3/files/{file_id}",
        headers={"Authorization": f"Bearer {token}"},
        params={"fields": "id,name,mimeType", "supportsAllDrives": "true"},
        timeout=30.0,
    )
    resp.raise_for_status()
    return resp.json()


def _drive_download(token: str, file_id: str) -> bytes:
    resp = httpx.get(
        f"https://www.googleapis.com/drive/v3/files/{file_id}",
        headers={"Authorization": f"Bearer {token}"},
        params={"alt": "media", "supportsAllDrives": "true"},
        timeout=60.0,
    )
    resp.raise_for_status()
    return resp.content


def drive_read(file_id: str, max_chars: int = 3000) -> str:
    from igris.connectors import gdrive
    from igris.connectors.google_auth import call_with_refresh

    file_id = str(file_id or "").strip()
    if not file_id:
        raise ValueError("file_id is required")
    path = _google_creds_path(gdrive)
    meta = call_with_refresh(_drive_meta, path, file_id)
    name = meta.get("name", file_id)
    mime = str(meta.get("mimeType") or "")
    exports = {
        "application/vnd.google-apps.document": "text/plain",
        "application/vnd.google-apps.spreadsheet": "text/csv",
        "application/vnd.google-apps.presentation": "text/plain",
    }
    if mime in exports:
        text = call_with_refresh(
            gdrive._gdrive_api_export, path, file_id, exports[mime]
        )
    else:
        raw = call_with_refresh(_drive_download, path, file_id)
        if not isinstance(raw, (bytes, bytearray)):
            raw = str(raw).encode("utf-8", "replace")
        if "pdf" in mime or bytes(raw[:5]) == b"%PDF-":
            try:
                import io

                from pypdf import PdfReader

                reader = PdfReader(io.BytesIO(bytes(raw)))
                text = "\n".join((p.extract_text() or "") for p in reader.pages[:12])
            except Exception as exc:
                raise RuntimeError(f"could not read PDF from Drive: {exc}") from exc
        elif (
            mime.startswith(("text/", "application/json", "application/xml"))
            or mime == ""
        ):
            text = bytes(raw).decode("utf-8", errors="replace")
        else:
            raise RuntimeError(f"Unsupported Drive file type for reading: {mime}")
    max_chars = max(300, min(int(max_chars or 3000), 6000))
    return f"{name} ({mime})\n\n{str(text).strip()[:max_chars]}"


def _tasks_insert(token: str, payload: dict[str, Any]) -> dict[str, Any]:
    resp = httpx.post(
        "https://tasks.googleapis.com/tasks/v1/lists/@default/tasks",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
        timeout=30.0,
    )
    resp.raise_for_status()
    return resp.json()


def google_tasks_list(limit: int = 15) -> list[dict[str, Any]]:
    from igris.connectors.google_tasks import GoogleTasksConnector

    docs = list(GoogleTasksConnector().sync())
    tasks = []
    for doc in docs:
        meta = getattr(doc, "metadata", {}) or {}
        if meta.get("status") == "completed":
            continue
        tasks.append(
            {
                "title": getattr(doc, "title", "") or "Untitled task",
                "list": meta.get("task_list", "Tasks"),
                "due": str(meta.get("due") or "")[:10],
                "notes": (getattr(doc, "content", "") or "")[:200],
            }
        )
    tasks.sort(key=lambda t: (t["due"] or "9999", t["title"].lower()))
    return tasks[: max(1, min(int(limit or 15), 40))]


def add_google_task(title: str, due: str = "", notes: str = "") -> dict[str, Any]:
    from igris.connectors import google_tasks
    from igris.connectors.google_auth import call_with_refresh

    title = str(title or "").strip()
    if not title:
        raise ValueError("task title is required")
    payload: dict[str, Any] = {"title": title[:300]}
    if notes.strip():
        payload["notes"] = notes.strip()[:2000]
    due_text = str(due or "").strip()
    if due_text:
        try:
            parsed = datetime.strptime(due_text[:10], "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("due date must be YYYY-MM-DD") from exc
        payload["due"] = parsed.strftime("%Y-%m-%dT00:00:00.000Z")
    path = _google_creds_path(google_tasks)
    try:
        created = call_with_refresh(_tasks_insert, path, payload)
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code == 403:
            raise RuntimeError(
                "Google Tasks permission is read-only for this connection; reconnect Google in the Connect tab to grant task write access."
            ) from exc
        raise
    return {"id": created.get("id", ""), "title": created.get("title", title)}


def _contacts_all(token: str) -> list[dict[str, Any]]:
    people: list[dict[str, Any]] = []
    page_token = ""
    for _ in range(4):
        params = {
            "personFields": "names,emailAddresses,phoneNumbers,organizations",
            "pageSize": 200,
        }
        if page_token:
            params["pageToken"] = page_token
        resp = httpx.get(
            "https://people.googleapis.com/v1/people/me/connections",
            headers={"Authorization": f"Bearer {token}"},
            params=params,
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()
        people.extend(p for p in (data.get("connections") or []) if isinstance(p, dict))
        page_token = str(data.get("nextPageToken") or "")
        if not page_token:
            break
    return people


def contacts_search(query: str, limit: int = 8) -> list[dict[str, str]]:
    from igris.connectors import gcontacts
    from igris.connectors.google_auth import call_with_refresh

    path = _google_creds_path(gcontacts)
    people = call_with_refresh(_contacts_all, path)
    needle = str(query or "").strip().lower()
    out: list[dict[str, str]] = []
    for person in people:
        names = person.get("names") or []
        emails = [
            e.get("value", "")
            for e in (person.get("emailAddresses") or [])
            if isinstance(e, dict)
        ]
        phones = [
            p.get("value", "")
            for p in (person.get("phoneNumbers") or [])
            if isinstance(p, dict)
        ]
        orgs = [
            o.get("name", "")
            for o in (person.get("organizations") or [])
            if isinstance(o, dict)
        ]
        name = ""
        if names and isinstance(names[0], dict):
            name = names[0].get("displayName", "")
        hay = " ".join([name, *emails, *phones, *orgs]).lower()
        if needle and needle not in hay:
            continue
        out.append(
            {
                "name": name or "(no name)",
                "email": emails[0] if emails else "",
                "phone": phones[0] if phones else "",
                "org": orgs[0] if orgs else "",
            }
        )
        if len(out) >= max(1, min(int(limit or 8), 25)):
            break
    return out


# -- GitHub ----------------------------------------------------------------------


def github_status() -> dict[str, Any]:
    path = _connectors_dir() / "github.json"
    data = _load_json(path, {})
    return {"connected": bool(str(data.get("token") or "").strip()), "path": str(path)}


def set_github_token(token: str) -> dict[str, Any]:
    token = str(token or "").strip()
    if not token:
        raise ValueError("A GitHub personal access token is required.")
    try:
        from igris.connectors.github_notifications import GitHubNotificationsConnector

        GitHubNotificationsConnector().set_token(token)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code if exc.response is not None else "?"
        raise ValueError(
            f"GitHub rejected the token (HTTP {status}). Check that it is valid and can read notifications."
        ) from exc
    except Exception as exc:
        raise ValueError(f"Could not verify the GitHub token: {exc}") from exc
    return github_status()


def disconnect_github() -> dict[str, Any]:
    try:
        from igris.connectors.github_notifications import GitHubNotificationsConnector

        GitHubNotificationsConnector().disconnect()
    except Exception:
        path = _connectors_dir() / "github.json"
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    return github_status()


def github_notifications(limit: int = 10) -> list[dict[str, str]]:
    data = _load_json(_connectors_dir() / "github.json", {})
    token = str(data.get("token") or "").strip()
    if not token:
        raise RuntimeError(
            "GitHub isn't connected yet. Add a personal access token in the Connect tab."
        )
    limit = max(1, min(int(limit or 10), 30))
    resp = httpx.get(
        "https://api.github.com/notifications",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        },
        params={"all": "false", "per_page": str(limit)},
        timeout=30.0,
    )
    if resp.status_code in (401, 403):
        raise RuntimeError(
            f"GitHub rejected the stored token (HTTP {resp.status_code}); reconnect GitHub in Connect."
        )
    resp.raise_for_status()
    out: list[dict[str, str]] = []
    for n in resp.json() or []:
        subject = n.get("subject") or {}
        repo = (n.get("repository") or {}).get("full_name", "")
        out.append(
            {
                "title": str(subject.get("title") or "(untitled)"),
                "repo": str(repo),
                "type": str(subject.get("type") or ""),
                "reason": str(n.get("reason") or ""),
                "updated": str(n.get("updated_at") or ""),
            }
        )
    return out[:limit]


# -- RSS / News ------------------------------------------------------------------


def _rss_connector() -> Any:
    from igris.connectors.news_rss import NewsRSSConnector

    return NewsRSSConnector()


def rss_feeds() -> list[dict[str, str]]:
    try:
        feeds = _rss_connector()._load_config()
        return [
            {"name": str(f.get("name") or ""), "url": str(f.get("url") or "")}
            for f in feeds
            if isinstance(f, dict)
        ]
    except Exception:
        return []


def add_rss_feed(url: str, name: str = "") -> list[dict[str, str]]:
    url = str(url or "").strip()
    if not url:
        raise ValueError("feed URL is required")
    feeds = rss_feeds()
    if any(f["url"] == url for f in feeds):
        raise ValueError("That feed is already in your list.")
    label = str(name or "").strip() or urlparse(url).hostname or "Feed"
    feeds.append({"name": label[:80], "url": url})
    _rss_connector().configure(feeds)
    return rss_feeds()


def remove_rss_feed(ref: str) -> list[dict[str, str]]:
    ref = str(ref or "").strip().lower()
    if not ref:
        raise ValueError("feed URL or name is required")
    feeds = rss_feeds()
    remaining = [
        f for f in feeds if f["url"].lower() != ref and f["name"].lower() != ref
    ]
    if len(remaining) == len(feeds):
        remaining = [
            f
            for f in feeds
            if ref not in f["name"].lower() and ref not in f["url"].lower()
        ]
    if len(remaining) == len(feeds):
        raise ValueError(f"No RSS feed matches {ref!r}.")
    if remaining:
        _rss_connector().configure(remaining)
    else:
        _rss_connector().disconnect()
    return rss_feeds()


def rss_latest(feed: str = "", limit: int = 8) -> list[dict[str, str]]:
    from igris.connectors import news_rss

    feeds = rss_feeds()
    if not feeds:
        raise RuntimeError("No RSS feeds yet. Add one in the Connect tab.")
    needle = str(feed or "").strip().lower()
    selected = [
        f
        for f in feeds
        if not needle or needle in f["name"].lower() or needle in f["url"].lower()
    ]
    if not selected:
        raise ValueError(f"No RSS feed matches {feed!r}.")
    limit = max(1, min(int(limit or 8), 20))
    items: list[dict[str, Any]] = []
    for entry in selected[:5]:
        try:
            xml_text = news_rss._fetch_feed(entry["url"])
            parsed = news_rss._parse_rss_items(xml_text, max_items=limit)
        except Exception as exc:
            logger.debug("RSS fetch failed for %s: %s", entry["url"], exc)
            continue
        for item in parsed:
            dt = news_rss._parse_pub_date(item.get("pubDate", ""))
            items.append(
                {
                    "feed": entry["name"],
                    "title": item.get("title") or "Untitled",
                    "link": item.get("link") or "",
                    "summary": (item.get("description") or "")[:220],
                    "_ts": dt.timestamp() if dt else 0.0,
                }
            )
    items.sort(key=lambda x: x["_ts"], reverse=True)
    return [{k: v for k, v in item.items() if k != "_ts"} for item in items[:limit]]


# -- MCP servers -----------------------------------------------------------------


def _mcp_load() -> list[dict[str, Any]]:
    data = _load_json(_mcp_path(), {})
    servers = data.get("servers") if isinstance(data, dict) else None
    return (
        [s for s in servers if isinstance(s, dict) and s.get("name")]
        if isinstance(servers, list)
        else []
    )


def _mcp_save(servers: list[dict[str, Any]]) -> None:
    _save_json(_mcp_path(), {"servers": servers})


def _mcp_cache_load() -> dict[str, Any]:
    return _load_json(_mcp_cache_path(), {})


def _mcp_cache_save(cache: dict[str, Any]) -> None:
    _save_json(_mcp_cache_path(), cache)


def _server_public(
    entry: dict[str, Any], cache_entry: dict[str, Any] | None = None
) -> dict[str, Any]:
    cache_entry = cache_entry or {}
    tools = [
        {
            "name": str(t.get("name") or ""),
            "description": str(t.get("description") or "")[:200],
        }
        for t in (cache_entry.get("tools") or [])
        if isinstance(t, dict) and t.get("name")
    ]
    error = str(cache_entry.get("error") or "")
    return {
        "name": entry["name"],
        "transport": entry.get("transport", "stdio"),
        "command": entry.get("command", ""),
        "args": list(entry.get("args") or []),
        "url": entry.get("url", ""),
        "has_token": bool(entry.get("token")),
        "enabled": bool(entry.get("enabled", True)),
        "tools": tools,
        "tool_count": len(tools),
        "status": "error" if error else ("connected" if tools else "not connected"),
        "error": error,
        "updated_at": float(cache_entry.get("updated_at") or 0),
    }


def mcp_servers() -> list[dict[str, Any]]:
    cache = _mcp_cache_load()
    return [_server_public(s, cache.get(s["name"])) for s in _mcp_load()]


def add_mcp_server(
    name: str,
    transport: str = "stdio",
    command: str = "",
    args: Any = None,
    url: str = "",
    token: str = "",
    enabled: bool = True,
) -> dict[str, Any]:
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:60]
    if not name:
        raise ValueError("MCP server name is required")
    transport = str(transport or "stdio").strip().lower()
    if transport not in ("stdio", "http"):
        raise ValueError("transport must be 'stdio' or 'http'")
    servers = _mcp_load()
    if any(s["name"].lower() == name.lower() for s in servers):
        raise ValueError(f"An MCP server named {name!r} already exists.")
    entry: dict[str, Any] = {
        "name": name,
        "transport": transport,
        "enabled": bool(enabled),
    }
    if transport == "stdio":
        command = str(command or "").strip()
        if not command:
            raise ValueError("command is required for a stdio MCP server")
        if isinstance(args, str):
            arg_list = shlex.split(args)
        elif isinstance(args, (list, tuple)):
            arg_list = [str(a) for a in args]
        else:
            arg_list = []
        entry["command"] = command
        entry["args"] = arg_list
    else:
        url = str(url or "").strip()
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                "url must be a full http:// or https:// address for an HTTP MCP server"
            )
        entry["url"] = url
        if str(token or "").strip():
            entry["token"] = str(token).strip()
    with _LOCK:
        servers.append(entry)
        _mcp_save(servers)
    return _server_public(entry, _mcp_cache_load().get(name))


def remove_mcp_server(name: str) -> bool:
    needle = str(name or "").strip().lower()
    if not needle:
        return False
    with _LOCK:
        servers = _mcp_load()
        kept = [s for s in servers if s["name"].lower() != needle]
        if len(kept) == len(servers):
            return False
        _mcp_save(kept)
        cache = _mcp_cache_load()
        for key in [k for k in cache if k.lower() == needle]:
            cache.pop(key, None)
        _mcp_cache_save(cache)
    return True


def _find_mcp(name: str) -> dict[str, Any] | None:
    needle = str(name or "").strip().lower()
    for entry in _mcp_load():
        if entry["name"].lower() == needle:
            return entry
    return None


def _build_transport(entry: dict[str, Any], timeout: float) -> Any:
    from igris.mcp.transport import StdioTransport, StreamableHTTPTransport

    if entry.get("transport") == "http":
        return StreamableHTTPTransport(
            entry["url"],
            token=entry.get("token") or None,
            connect_timeout=min(8.0, timeout),
            request_timeout=timeout,
        )
    return StdioTransport(
        [str(entry["command"])] + [str(a) for a in (entry.get("args") or [])],
        response_timeout=timeout,
    )


def refresh_mcp_server(name: str, timeout: float | None = None) -> dict[str, Any]:
    from igris.mcp.client import MCPClient

    entry = _find_mcp(name)
    if entry is None:
        raise ValueError(f"No MCP server named {name!r}.")
    timeout = float(timeout or MCP_TIMEOUT)
    cache = _mcp_cache_load()
    result: dict[str, Any] = {"tools": [], "error": "", "updated_at": time.time()}
    client = None
    try:
        transport = _build_transport(entry, timeout)
        client = MCPClient(transport)
        client.initialize()
        specs = client.list_tools()
        result["tools"] = [
            {
                "name": str(spec.name),
                "description": str(getattr(spec, "description", "") or ""),
                "parameters": getattr(spec, "parameters", {}) or {},
            }
            for spec in specs
        ]
    except Exception as exc:
        result["error"] = (str(exc) or type(exc).__name__)[:400]
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
    cache[entry["name"]] = result
    _mcp_cache_save(cache)
    return _server_public(entry, result)


def _tool_slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(text or "").lower()).strip("_")
    return slug or "tool"


def _mcp_schema_map() -> dict[str, tuple[dict[str, Any], dict[str, Any]]]:
    cache = _mcp_cache_load()
    mapping: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for entry in _mcp_load():
        if not entry.get("enabled", True):
            continue
        cached = cache.get(entry["name"]) or {}
        for tool in cached.get("tools") or []:
            if not isinstance(tool, dict) or not tool.get("name"):
                continue
            base = f"mcp_{_tool_slug(entry['name'])}_{_tool_slug(tool['name'])}"[
                :58
            ].rstrip("_")
            name = base
            n = 2
            while name in mapping:
                suffix = f"_{n}"
                name = base[: 60 - len(suffix)] + suffix
                n += 1
            mapping[name] = (entry, tool)
            if len(mapping) >= MAX_MCP_TOOLS:
                return mapping
    return mapping


def brain_tools() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for schema_name, (entry, tool) in _mcp_schema_map().items():
        params = tool.get("parameters")
        if not isinstance(params, dict) or params.get("type") != "object":
            params = {"type": "object", "properties": {}}
        desc = f"[MCP: {entry['name']}] {tool.get('description') or tool['name']}"
        out.append(
            {
                "type": "function",
                "function": {
                    "name": schema_name,
                    "description": desc[:600],
                    "parameters": params,
                },
            }
        )
    return out


def _mcp_result_text(result: Any) -> str:
    if isinstance(result, dict):
        content = result.get("content")
        if isinstance(content, list):
            parts: list[str] = []
            for item in content:
                if isinstance(item, dict):
                    if item.get("text") is not None:
                        parts.append(str(item["text"]))
                    else:
                        parts.append(
                            json.dumps(item, ensure_ascii=False, default=str)[:600]
                        )
                else:
                    parts.append(str(item))
            if parts:
                return "\n".join(parts)
        if result.get("structuredContent") is not None:
            return json.dumps(
                result["structuredContent"], ensure_ascii=False, default=str
            )
    return json.dumps(result, ensure_ascii=False, default=str)


def run_brain_tool(schema_name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """Execute an MCP tool discovered for the brain. None if name isn't an MCP tool."""
    from igris.mcp.client import MCPClient

    pair = _mcp_schema_map().get(schema_name)
    if pair is None:
        return None
    entry, tool = pair
    client = None
    try:
        transport = _build_transport(entry, MCP_CALL_TIMEOUT)
        client = MCPClient(transport)
        client.initialize()
        result = client.call_tool(str(tool["name"]), args or {})
        return {
            "server": entry["name"],
            "tool": tool["name"],
            "isError": bool(isinstance(result, dict) and result.get("isError")),
            "text": _mcp_result_text(result)[:5000],
        }
    except Exception as exc:
        return {
            "server": entry["name"],
            "tool": tool["name"],
            "error": (str(exc) or type(exc).__name__)[:400],
        }
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


def mcp_add_and_connect(**kwargs: Any) -> dict[str, Any]:
    added = add_mcp_server(**kwargs)
    try:
        return refresh_mcp_server(added["name"])
    except ValueError:
        return added


# -- overview / voice helpers ----------------------------------------------------


def overview() -> dict[str, Any]:
    return {
        "google": google_status(),
        "github": github_status(),
        "rss": {"feeds": rss_feeds()},
        "mcp": {"servers": mcp_servers()},
        "now": time.time(),
    }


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
        "connector_status",
        "Show which external connectors are connected: Google Drive/Tasks/Contacts (and Gmail/Calendar), GitHub, "
        "RSS feeds and MCP servers.",
    ),
    _fn(
        "drive_search",
        "Search the user's Google Drive files by name/content. Returns file names, types, ids and links.",
        {
            "query": {
                "type": "string",
                "description": "Search text (empty lists recent files).",
            },
            "limit": {"type": "integer", "description": "How many (default 8)."},
        },
    ),
    _fn(
        "drive_read",
        "Read a Google Drive file's text by file id (from drive_search): Google Docs/Sheets/Slides, text/JSON, or PDF.",
        {
            "file_id": {
                "type": "string",
                "description": "Drive file id from drive_search.",
            },
            "max_chars": {
                "type": "integer",
                "description": "Max characters (default 3000).",
            },
        },
        ["file_id"],
    ),
    _fn(
        "google_tasks_list",
        "List the user's open Google Tasks with their list and due date.",
        {"limit": {"type": "integer", "description": "How many (default 15)."}},
    ),
    _fn(
        "google_tasks_add",
        "Add a task to the user's default Google Tasks list.",
        {
            "title": {"type": "string"},
            "due": {"type": "string", "description": "Due date YYYY-MM-DD (optional)."},
            "notes": {"type": "string", "description": "Optional notes."},
        },
        ["title"],
    ),
    _fn(
        "contacts_search",
        "Search the user's Google Contacts by name, email, phone or organization.",
        {
            "query": {
                "type": "string",
                "description": "Search text (empty lists first contacts).",
            },
            "limit": {"type": "integer", "description": "How many (default 8)."},
        },
    ),
    _fn(
        "github_notifications",
        "List the user's unread GitHub notifications (repository, title, reason).",
        {"limit": {"type": "integer", "description": "How many (default 10)."}},
    ),
    _fn(
        "rss_latest",
        "Read the latest headlines from the user's configured RSS/Atom feeds.",
        {
            "feed": {
                "type": "string",
                "description": "Optional feed name fragment to filter.",
            },
            "limit": {"type": "integer", "description": "How many (default 8)."},
        },
    ),
    _fn(
        "mcp_list_servers",
        "List configured MCP servers with their connection status and discovered tools.",
    ),
    _fn(
        "mcp_add_server",
        "Add an MCP server and connect to discover its tools. Use transport 'stdio' with a command (and optional "
        "args list) or 'http' with a URL (and optional bearer token).",
        {
            "name": {"type": "string"},
            "transport": {
                "type": "string",
                "enum": ["stdio", "http"],
                "description": "Default stdio.",
            },
            "command": {
                "type": "string",
                "description": "Executable for stdio transport.",
            },
            "args": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Arguments for stdio command.",
            },
            "url": {"type": "string", "description": "URL for http transport."},
            "token": {
                "type": "string",
                "description": "Optional bearer token for http transport.",
            },
        },
        ["name"],
    ),
    _fn(
        "mcp_connect_server",
        "Reconnect to an MCP server and refresh its discovered tools.",
        {"name": {"type": "string"}},
        ["name"],
    ),
    _fn(
        "mcp_remove_server",
        "Remove an MCP server and its discovered tools.",
        {"name": {"type": "string"}},
        ["name"],
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def run(name: str, args: dict[str, Any], said: str) -> Any:
    args = args or {}
    try:
        if name == "connector_status":
            g = google_status()
            labels = {
                "gdrive": "Drive",
                "google_tasks": "Tasks",
                "gcontacts": "Contacts",
                "gmail": "Gmail",
                "gcalendar": "Calendar",
            }
            if g.get("oauth_client"):
                conn = [labels[c] for c, ok in (g.get("connected") or {}).items() if ok]
                gline = (
                    "connected: " + ", ".join(conn)
                    if conn
                    else "Google app configured, not connected yet"
                )
            else:
                gline = "not set up (open Connect in the HUD)"
            gh = "connected" if github_status()["connected"] else "not connected"
            feeds = rss_feeds()
            servers = mcp_servers()
            mtools = sum(s["tool_count"] for s in servers)
            return (
                f"Connectors:\n- Google Workspace: {gline}\n- GitHub: {gh}\n"
                f"- RSS feeds: {len(feeds)}\n- MCP servers: {len(servers)} ({mtools} tools)"
            )

        if name == "drive_search":
            try:
                limit = int(args.get("limit") or 8)
            except (TypeError, ValueError):
                limit = 8
            files = drive_search(str(args.get("query") or ""), limit=limit)
            if not files:
                return "No Google Drive files matched."
            labels = {
                "application/vnd.google-apps.document": "Doc",
                "application/vnd.google-apps.spreadsheet": "Sheet",
                "application/vnd.google-apps.presentation": "Slides",
                "application/pdf": "PDF",
            }
            lines = ["Google Drive files:"]
            for f in files:
                kind = labels.get(f["mimeType"], f["mimeType"].split("/")[-1][:18])
                mod = str(f.get("modifiedTime") or "")[:10]
                lines.append(f"- {f['name']} ({kind}, {mod}) — id: {f['id']}")
            return "\n".join(lines)[:3500]

        if name == "drive_read":
            try:
                max_chars = int(args.get("max_chars") or 3000)
            except (TypeError, ValueError):
                max_chars = 3000
            return drive_read(str(args.get("file_id") or ""), max_chars=max_chars)

        if name == "google_tasks_list":
            try:
                limit = int(args.get("limit") or 15)
            except (TypeError, ValueError):
                limit = 15
            tasks = google_tasks_list(limit=limit)
            if not tasks:
                return "No open Google Tasks."
            lines = ["Google Tasks:"]
            for t in tasks:
                due = f", due {t['due']}" if t.get("due") else ""
                lines.append(f"- {t['title']} ({t['list']}{due})")
            return "\n".join(lines)[:3200]

        if name == "google_tasks_add":
            task = add_google_task(
                str(args.get("title") or ""),
                str(args.get("due") or ""),
                str(args.get("notes") or ""),
            )
            return f"Google Task added: {task['title']}."

        if name == "contacts_search":
            try:
                limit = int(args.get("limit") or 8)
            except (TypeError, ValueError):
                limit = 8
            people = contacts_search(str(args.get("query") or ""), limit=limit)
            if not people:
                return "No matching Google Contacts."
            lines = ["Google Contacts:"]
            for p in people:
                bits = [p["name"]]
                if p.get("email"):
                    bits.append(p["email"])
                if p.get("phone"):
                    bits.append(p["phone"])
                if p.get("org"):
                    bits.append(p["org"])
                lines.append("- " + " — ".join(bits))
            return "\n".join(lines)[:3200]

        if name == "github_notifications":
            try:
                limit = int(args.get("limit") or 10)
            except (TypeError, ValueError):
                limit = 10
            notes = github_notifications(limit=limit)
            if not notes:
                return "No unread GitHub notifications."
            lines = [f"GitHub notifications ({len(notes)}):"]
            for n in notes:
                lines.append(
                    f"- {n['repo']}: {n['title']} ({n['reason'] or n['type']})"
                )
            return "\n".join(lines)[:3500]

        if name == "rss_latest":
            try:
                limit = int(args.get("limit") or 8)
            except (TypeError, ValueError):
                limit = 8
            items = rss_latest(str(args.get("feed") or ""), limit=limit)
            if not items:
                return "No recent RSS items found."
            lines = [f"Latest from your feeds ({len(items)}):"]
            for it in items:
                lines.append(
                    f"- [{it['feed']}] {it['title']}"
                    + (f" — {it['summary'][:120]}" if it.get("summary") else "")
                )
            return "\n".join(lines)[:3500]

        if name == "mcp_list_servers":
            servers = mcp_servers()
            if not servers:
                return "No MCP servers configured yet. Add one in the Connect tab or with mcp_add_server."
            lines = [f"MCP servers ({len(servers)}):"]
            for s in servers:
                info = (
                    s["command"] + (" " + " ".join(s["args"]) if s["args"] else "")
                    if s["transport"] == "stdio"
                    else s["url"]
                )
                line = f"- {s['name']} [{s['transport']}] {s['status']} — {info[:140]}"
                if s["tools"]:
                    line += " · tools: " + ", ".join(t["name"] for t in s["tools"][:8])
                if s["error"]:
                    line += f" · error: {s['error'][:140]}"
                lines.append(line)
            return "\n".join(lines)[:3200]

        if name == "mcp_add_server":
            server = mcp_add_and_connect(
                name=str(args.get("name") or ""),
                transport=str(args.get("transport") or "stdio"),
                command=str(args.get("command") or ""),
                args=args.get("args"),
                url=str(args.get("url") or ""),
                token=str(args.get("token") or ""),
            )
            if server["error"]:
                return f"MCP server {server['name']} saved, but connection failed: {server['error']}"
            names = ", ".join(t["name"] for t in server["tools"][:10]) or "no tools"
            return f"MCP server {server['name']} connected with {server['tool_count']} tools: {names}."

        if name == "mcp_connect_server":
            server = refresh_mcp_server(str(args.get("name") or ""))
            if server["error"]:
                return f"Could not connect to MCP server {server['name']}: {server['error']}"
            names = ", ".join(t["name"] for t in server["tools"][:10]) or "no tools"
            return f"MCP server {server['name']} connected with {server['tool_count']} tools: {names}."

        if name == "mcp_remove_server":
            sname = str(args.get("name") or "")
            if not remove_mcp_server(sname):
                return f"No MCP server named {sname!r}."
            return f"Removed MCP server {sname!r}."

        return f"Unknown connector hub tool {name}."
    except ValueError as exc:
        return str(exc)
    except Exception as exc:
        return f"Connector error: {exc}"


# -- HTTP ------------------------------------------------------------------------


class GoogleSetupBody(BaseModel):
    client_id: str
    client_secret: str


class GitHubBody(BaseModel):
    token: str


class RSSBody(BaseModel):
    url: str
    name: str = ""


class MCPBody(BaseModel):
    name: str
    transport: str = "stdio"
    command: str = ""
    args: list[str] | str | None = None
    url: str = ""
    token: str = ""


@router.get("/v1/igris/connectors/overview")
def connectors_overview(request: Request) -> dict[str, Any]:
    data = overview()
    base = str(request.base_url).rstrip("/")
    data["google"]["redirect_uri"] = f"{base}/v1/connectors/gdrive/oauth/callback"
    data["google"]["oauth_start"] = f"{base}/v1/connectors/gdrive/oauth/start"
    return data


@router.post("/v1/igris/connectors/google/setup")
def connectors_google_setup(body: GoogleSetupBody) -> dict[str, Any]:
    try:
        return save_google_client(body.client_id, body.client_secret)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/v1/igris/connectors/github")
def connectors_github_connect(body: GitHubBody) -> dict[str, Any]:
    try:
        return set_github_token(body.token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/v1/igris/connectors/github")
def connectors_github_disconnect() -> dict[str, Any]:
    return disconnect_github()


@router.post("/v1/igris/connectors/rss/feeds")
def connectors_rss_add(body: RSSBody) -> dict[str, Any]:
    try:
        return {"feeds": add_rss_feed(body.url, body.name)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/v1/igris/connectors/rss/feeds")
def connectors_rss_remove(url: str = "") -> dict[str, Any]:
    try:
        return {"feeds": remove_rss_feed(url)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/v1/igris/connectors/mcp")
def connectors_mcp_add(body: MCPBody) -> dict[str, Any]:
    try:
        return mcp_add_and_connect(
            name=body.name,
            transport=body.transport,
            command=body.command,
            args=body.args,
            url=body.url,
            token=body.token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/v1/igris/connectors/mcp/{name}/connect")
def connectors_mcp_connect(name: str) -> dict[str, Any]:
    try:
        return refresh_mcp_server(name)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/v1/igris/connectors/mcp/{name}")
def connectors_mcp_remove(name: str) -> dict[str, Any]:
    return {"ok": remove_mcp_server(name)}


def start() -> None:
    """Nothing to start; connector files are read on demand."""
    return None
