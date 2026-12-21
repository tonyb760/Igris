"""Resolve and create the user's Second Brain folder: Documents/Knowledge Base.

Shared by the server (first run of the app) and ``igris init`` so every install
gets its own folder in the user's Documents directory. On Windows the real
Documents known folder is used, so OneDrive-redirected Documents work too.
Set ``IGRIS_KNOWLEDGE_ROOT`` to point at a different folder.
"""

from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)

FOLDER_NAME = "Knowledge Base"
ENV_VAR = "IGRIS_KNOWLEDGE_ROOT"


def documents_dir() -> Path:
    """Return the user's Documents folder."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class _GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", wintypes.DWORD),
                    ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            folder = uuid.UUID(
                "FDD39AD0-238F-46AF-ADB4-6C85480369C7"
            )  # FOLDERID_Documents
            folder_id = _GUID(
                folder.time_low,
                folder.time_mid,
                folder.time_hi_version,
                (ctypes.c_ubyte * 8)(*folder.bytes[8:]),
            )
            path_ptr = ctypes.c_wchar_p()
            shell32 = ctypes.windll.shell32
            shell32.SHGetKnownFolderPath.argtypes = [
                ctypes.POINTER(_GUID),
                wintypes.DWORD,
                wintypes.HANDLE,
                ctypes.POINTER(ctypes.c_wchar_p),
            ]
            shell32.SHGetKnownFolderPath.restype = ctypes.c_long
            hr = shell32.SHGetKnownFolderPath(
                ctypes.byref(folder_id), 0, None, ctypes.byref(path_ptr)
            )
            if hr == 0 and path_ptr.value:
                found = Path(path_ptr.value)
                try:
                    ole32 = ctypes.windll.ole32
                    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
                    ole32.CoTaskMemFree(ctypes.cast(path_ptr, ctypes.c_void_p))
                except Exception:
                    pass
                if found.name:
                    return found
        except Exception as exc:
            logger.debug("Documents known-folder lookup failed: %s", exc)
    return Path.home() / "Documents"


def default_knowledge_root() -> Path:
    return documents_dir() / FOLDER_NAME


def knowledge_root() -> Path:
    override = os.environ.get(ENV_VAR, "").strip()
    return Path(override).expanduser() if override else default_knowledge_root()


def ensure_knowledge_root() -> Path:
    """Create the Knowledge Base folder if needed; log and return it either way."""
    root = knowledge_root()
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("Could not create Knowledge Base folder %s: %s", root, exc)
    return root
