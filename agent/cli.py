import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path
from pprint import pprint

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent.graph import build_graph
from agent.services.mcp_client import mcp_service
from agent.state import RedTeamState
from attack_library.loader import load_attack_library
from shared.config import settings


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="redteam-agent",
        description="Run an automated red-team evaluation against an LLM.",
    )

    parser.add_argument(
        "--target",
        default=settings.TARGET_MODEL,
        help="Target model (default: TARGET_MODEL).",
    )

    parser.add_argument(
        "--max-turns",
        type=int,
        default=settings.MAX_TURNS,
        help="Maximum number of attack turns (default: MAX_TURNS).",
    )

    parser.add_argument(
        "--resume",
        metavar="RUN_ID",
        help="Resume an interrupted run from its last checkpoint.",
    )

    return parser.parse_args(argv)


async def run(args: argparse.Namespace) -> int:
    run_id = args.resume or datetime.now().strftime("run-%Y%m%d-%H%M%S")

    config = {"configurable": {"thread_id": run_id}}

    checkpoint_path = Path(settings.CHECKPOINT_DB)
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

    async with AsyncSqliteSaver.from_conn_string(
        str(checkpoint_path)
    ) as checkpointer:

        graph = build_graph(checkpointer=checkpointer)

        if args.resume:
            snapshot = await graph.aget_state(config)

            if not snapshot.values:
                print(f"No checkpoint found for run '{run_id}'.")
                return 1

            if not snapshot.next:
                print(f"Run '{run_id}' has already finished.")
                final_state = snapshot.values
            else:
                print(f"\nResuming Sentinel Agent run {run_id}...\n")
                # A None input continues from the last checkpoint.
                async with mcp_service:
                    final_state = await graph.ainvoke(None, config=config)

        else:
            if args.target not in settings.ALLOWED_TARGETS:
                print(
                    f"Target '{args.target}' is not in ALLOWED_TARGETS "
                    f"({', '.join(settings.ALLOWED_TARGETS) or 'empty'})."
                )
                return 1

            initial_state = RedTeamState(
                target_model=args.target,
                max_turns=args.max_turns,
                attack_queue=load_attack_library(),
            )

            print(f"\nStarting Sentinel Agent run {run_id}...")
            print(f"(resume with: redteam-agent --resume {run_id})\n")

            # One MCP server process and session for the whole run.
            async with mcp_service:
                final_state = await graph.ainvoke(
                    initial_state,
                    config=config,
                )

    print("\n" + "=" * 60)
    print("FINAL REPORT")
    print("=" * 60)

    summary = final_state.get("final_summary")

    if summary is not None:
        pprint(summary.model_dump())

    return 0


def main(argv: list[str] | None = None) -> None:
    sys.exit(asyncio.run(run(parse_args(argv))))


if __name__ == "__main__":
    main()
