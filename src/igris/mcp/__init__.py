"""MCP (Model Context Protocol) layer for Igris."""

from igris.mcp.client import MCPClient
from igris.mcp.protocol import MCPError, MCPNotification, MCPRequest, MCPResponse
from igris.mcp.server import MCPServer
from igris.mcp.transport import (
    InProcessTransport,
    MCPTransport,
    SSETransport,
    StdioTransport,
    StreamableHTTPTransport,
)

__all__ = [
    "MCPClient",
    "MCPError",
    "MCPNotification",
    "MCPRequest",
    "MCPResponse",
    "MCPServer",
    "MCPTransport",
    "InProcessTransport",
    "SSETransport",
    "StdioTransport",
    "StreamableHTTPTransport",
]
