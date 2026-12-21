"""Data source connectors for Deep Research."""

from igris.connectors._stubs import (
    Attachment,
    BaseConnector,
    Document,
    SyncStatus,
)
from igris.connectors.store import KnowledgeStore

__all__ = ["Attachment", "BaseConnector", "Document", "KnowledgeStore", "SyncStatus"]

# Auto-register built-in connectors
import igris.connectors.obsidian  # noqa: F401

try:
    import igris.connectors.gmail  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.gmail_imap  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.gdrive  # noqa: F401
except ImportError:
    pass  # httpx may not be installed

try:
    import igris.connectors.notion  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.granola  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.gcontacts  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.imessage  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.apple_notes  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.apple_music  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.apple_contacts  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.apple_calendar  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.slack_connector  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.outlook  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.imap  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.gcalendar  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.dropbox  # noqa: F401
except ImportError:
    pass  # httpx may not be installed

try:
    import igris.connectors.whatsapp  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.oura  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.apple_health  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.strava  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.spotify  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.google_tasks  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.weather  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.github_notifications  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.hackernews  # noqa: F401
except ImportError:
    pass

try:
    import igris.connectors.news_rss  # noqa: F401
except ImportError:
    pass
