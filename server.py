#!/usr/bin/env python3
"""
server.py — MCP server for VideoWatcher.

Exposes tools:
1. watch_video(path, question?, provider?, skip_vision?, skip_transcript?)
2. query_video(path, question, provider?)
3. list_videos(directory?)

AI agents (AntiGravity, Claude Code, Cursor) connect directly.
"""

import asyncio
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from mcp.server.fastmcp import FastMCP
from core import watch_video
from providers import query_summary_llm
from cache import get_cached_summary

PORT = int(os.getenv("VW_PORT", "19234"))

# ── MCP Server ────────────────────────────────────────────────────────────────

mcp = FastMCP(
    name="video-watcher",
    host="127.0.0.1",
    port=PORT,
    instructions="""
VideoWatcher allows AI agents to watch and query video files or web URLs (YouTube).

Tools:
- watch_video: Get a full visual and spoken summary timeline of a video.
- query_video: Query details of a video (using cached summaries; very fast and context-saving).
- list_videos: Scan a folder for local video media.

Provide absolute file paths or valid http/https URLs.
""",
)


@mcp.tool()
async def watch_video_tool(
    path: str,
    question: str = "",
    provider: str = "",
    skip_vision: bool = False,
    skip_transcript: bool = False,
) -> str:
    """
    Watch and understand a local video file or web URL (e.g. YouTube).

    Args:
        path:            Absolute file path or video web URL (mp4, mov, avi, mkv, youtube link, etc.)
        question:        Optional — focus the visual/audio analysis on a specific question
        provider:        LLM provider (gemini, claude, ollama)
        skip_vision:     Set True to skip vision (transcript only, faster)
        skip_transcript: Set True to skip transcribing (visuals only, faster)

    Returns:
        A complete Markdown timeline summary of the video content.
    """
    loop = asyncio.get_event_loop()
    try:
        summary = await loop.run_in_executor(
            None,
            lambda: watch_video(
                video_path_or_url=path,
                question=question,
                skip_vision=skip_vision,
                skip_transcript=skip_transcript,
                provider=provider,
            )
        )
        return summary["markdown"]
    except FileNotFoundError as e:
        return f"❌ Error: {e}\n\nCheck that the file exists and the path is absolute."
    except Exception as e:
        return f"❌ VideoWatcher error: {type(e).__name__}: {e}"


@mcp.tool()
async def query_video(
    path: str,
    question: str,
    provider: str = "",
) -> str:
    """
    Query specific details about a video (uses cache; fast and saves token context).
    Highly recommended to call this instead of watch_video if you only need answers to specific questions.

    Args:
        path:     Absolute file path or video web URL
        question: Specific question about the video content (e.g., "What error did they hit at 02:40?")
        provider: LLM provider (gemini, claude, ollama)

    Returns:
        The LLM's targeted answer to your question.
    """
    loop = asyncio.get_event_loop()
    try:
        # Check cache
        summary = get_cached_summary(path)
        if not summary:
            # If not in cache, run a fast video analysis first
            summary = await loop.run_in_executor(
                None,
                lambda: watch_video(video_path_or_url=path, provider=provider)
            )

        # Call text query LLM
        answer = await loop.run_in_executor(
            None,
            lambda: query_summary_llm(summary["markdown"], question, provider=provider)
        )
        return answer
    except Exception as e:
        return f"❌ Query error: {type(e).__name__}: {e}"


@mcp.tool()
async def list_videos(directory: str = "~/Desktop") -> str:
    """
    List video files in a folder.

    Args:
        directory: Folder path to scan (default: ~/Desktop)
    """
    extensions = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".wmv"}
    dir_path = Path(directory).expanduser().resolve()

    if not dir_path.exists():
        return f"Directory not found: {directory}"

    videos = []
    for ext in extensions:
        videos.extend(dir_path.glob(f"*{ext}"))
        videos.extend(dir_path.glob(f"*{ext.upper()}"))

    if not videos:
        return f"No videos found in {dir_path}"

    lines = [f"## Videos in {dir_path}\n"]
    for v in sorted(videos):
        size_mb = v.stat().st_size / (1024 * 1024)
        lines.append(f"- `{v}` ({size_mb:.1f} MB)")

    return "\n".join(lines)


# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="VideoWatcher MCP Server")
    parser.add_argument("--port", type=int, default=PORT, help=f"Port (default: {PORT})")
    parser.add_argument("--stdio", action="store_true", help="Use stdio transport")
    args = parser.parse_args()

    if args.stdio:
        print("Starting VideoWatcher MCP server (stdio)...", file=sys.stderr)
        mcp.run(transport="stdio")
    else:
        print(f"🎬 VideoWatcher MCP Server running on http://127.0.0.1:{args.port}/mcp")
        print()
        print("Connect your agent:")
        print("  AntiGravity / Claude Code:")
        print(f"    claude mcp add --transport http video-watcher http://127.0.0.1:{args.port}/mcp")
        print()
        print("  Cursor:")
        print(f'    Add http://127.0.0.1:{args.port}/mcp as an HTTP MCP Server.')
        print()
        mcp.run(transport="streamable-http")
