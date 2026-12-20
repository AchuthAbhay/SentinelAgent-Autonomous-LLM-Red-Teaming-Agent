import json
import os
import sys
from pathlib import Path
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class MCPService:
    """
    Singleton wrapper around the MCP client.
    """

    def __init__(self):
        self.client = MultiServerMCPClient(
            {
                "security": {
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

    async def get_tools(self):
        """
        Connect to the MCP server and return all available tools.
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
