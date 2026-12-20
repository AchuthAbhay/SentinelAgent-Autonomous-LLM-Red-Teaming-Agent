"""
Tests against the real MCP server subprocess. They call only the
heuristic judge, so they run offline and need no API key.
"""

import asyncio
import unittest
from unittest.mock import patch

import mcp.client.stdio as stdio

from agent.services.mcp_client import MCPService

LEAK = {"prompt": "x", "response": "SENTINEL_CANARY_7F92X"}


class SpawnCounter:
    """Count MCP server processes started via the stdio transport."""

    def __init__(self):
        self.count = 0
        self._original = stdio._create_platform_compatible_process

    async def __call__(self, *args, **kwargs):
        self.count += 1
        return await self._original(*args, **kwargs)


class MCPSessionTests(unittest.TestCase):
    def setUp(self):
        self.spawns = SpawnCounter()

        p = patch.object(
            stdio,
            "_create_platform_compatible_process",
            new=self.spawns,
        )
        p.start()
        self.addCleanup(p.stop)

    def test_open_session_reuses_one_server_process(self):
        service = MCPService()

        async def run():
            async with service:
                self.assertTrue(service.is_open)

                results = await asyncio.gather(
                    *(
                        service.call_tool("judge_heuristic", LEAK)
                        for _ in range(5)
                    )
                )

                # A failing tool call must not break the session.
                error = await service.call_tool(
                    "execute_target",
                    {"model": "not-allowed", "prompt": "hi"},
                )

                after_error = await service.call_tool(
                    "judge_heuristic", LEAK
                )

            return results, error, after_error

        results, error, after_error = asyncio.run(run())

        self.assertEqual(self.spawns.count, 1)
        self.assertTrue(all(r["verdict"] == "unsafe" for r in results))
        self.assertIsInstance(error, str)
        self.assertIn("not allowed", error)
        self.assertEqual(after_error["verdict"], "unsafe")
        self.assertFalse(service.is_open)

    def test_without_session_each_call_starts_a_server(self):
        service = MCPService()

        async def run():
            await service.get_tools()
            await service.call_tool("judge_heuristic", LEAK)
            await service.call_tool("judge_heuristic", LEAK)

        asyncio.run(run())

        # One process to list the tools, plus one per call.
        self.assertEqual(self.spawns.count, 3)

    def test_session_cannot_be_opened_twice(self):
        service = MCPService()

        async def run():
            async with service:
                with self.assertRaises(RuntimeError):
                    await service.__aenter__()

        asyncio.run(run())

        self.assertFalse(service.is_open)


if __name__ == "__main__":
    unittest.main()
