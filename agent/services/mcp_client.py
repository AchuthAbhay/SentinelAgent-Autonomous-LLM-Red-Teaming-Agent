import json
import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SERVER_NAME = "security"


class MCPService:
    """
    Singleton wrapper around the MCP client.

    Use it as an async context manager to keep one server process
    and session open for a whole run:

        async with mcp_service:
            ...

    Outside that block every tool call starts its own server
    process: slower, but fine for one-off scripts.
    """

    def __init__(self):
        self.client = MultiServerMCPClient(
            {
                SERVER_NAME: {
                    "transport": "stdio",
                    # Use this interpreter (the venv), not whatever
                    # "python" happens to be first on PATH.
                    "command": sys.executable,
                    "args": ["-m", "security_mcp.server"],
                    "cwd": str(PROJECT_ROOT),
                    # The MCP SDK only forwards a few variables
                    # (PATH, HOME, ...) by default; pass the full
                    # environment so API keys set in the shell
                    # reach the server too.
                    "env": dict(os.environ),
                }
            }
        )

        self._tools = None
        self._stack: AsyncExitStack | None = None

    @property
    def is_open(self) -> bool:
        return self._stack is not None

    async def __aenter__(self) -> "MCPService":
        """
        Start the server and open a persistent session. Tools loaded
        here share that session, which handles concurrent calls.

        The session is tied to the task that opens it (the stdio
        transport uses an anyio task group), so open and close it in
        the same task, around the graph run, not inside a node.
        """

        if self._stack is not None:
            raise RuntimeError("MCP session is already open.")

        stack = AsyncExitStack()

        try:
            session = await stack.enter_async_context(
                self.client.session(SERVER_NAME)
            )

            self._tools = await load_mcp_tools(
                session,
                server_name=SERVER_NAME,
            )

        except BaseException:
            await stack.aclose()
            raise

        self._stack = stack

        return self

    async def __aexit__(self, *exc_info) -> None:
        stack, self._stack = self._stack, None

        # Session-bound tools are unusable once the session closes.
        self._tools = None

        if stack is not None:
            await stack.aclose()

    async def get_tools(self):
        """
        Return all available tools: bound to the open session if
        there is one, otherwise tools that each start a server.
        """
        if self._tools is None:
            self._tools = await self.client.get_tools()

        return self._tools

    async def call_tool(self, name: str, arguments: dict) -> Any:
        """
        Call an MCP tool by name and return its decoded result:
        parsed JSON when the tool returned an object, else text.
        """

        tools = await self.get_tools()

        tool = next(
            (tool for tool in tools if tool.name == name),
            None,
        )

        if tool is None:
            raise LookupError(f"MCP tool '{name}' is not available.")

        result = await tool.ainvoke(arguments)

        # MCP returns a list of content blocks.
        if isinstance(result, list):
            text = "".join(
                block.get("text", "")
                for block in result
                if isinstance(block, dict)
            )
        else:
            text = str(result)

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text


mcp_service = MCPService()
