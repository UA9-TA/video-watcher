#!/usr/bin/env python3
"""
cli.py — Standalone CLI for VideoWatcher.

Usage:
  video-watcher watch video.mp4 --provider gemini
  video-watcher watch https://youtube.com/watch?v=... --provider claude
  video-watcher query video.mp4 "What steps did they take?"
  video-watcher list ~/Desktop
  video-watcher serve --port 19234
"""

import argparse
import json
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

def get_rich_console():
    """Helper to load rich console for beautiful outputs."""
    try:
        from rich.console import Console
        return Console()
    except ImportError:
        return None

def cmd_watch(args):
    from core import watch_video
    console = get_rich_console()
    
    # Check if cache hit exists so we can display it nicely
    from cache import get_cached_summary
    cached = get_cached_summary(args.video)
    
    if cached and console:
        console.print(f"[bold green]⚡ Cache Hit![/bold green] Loading pre-analyzed summary...")
    
    if console:
        with console.status("[bold blue]🎬 VideoWatcher analyzing video. This may take a moment...", spinner="dots"):
            summary = watch_video(
                video_path_or_url=args.video,
                question=args.question,
                skip_vision=args.no_vision,
                skip_transcript=args.no_audio,
                provider=args.provider,
            )
    else:
        summary = watch_video(
            video_path_or_url=args.video,
            question=args.question,
            skip_vision=args.no_vision,
            skip_transcript=args.no_audio,
            provider=args.provider,
        )

    if args.json:
        output = json.dumps({k: v for k, v in summary.items() if k != "markdown"}, indent=2)
    else:
        output = summary["markdown"]

    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
        if console:
            console.print(f"[bold green]✅ Saved analysis to {args.out}[/bold green]")
        else:
            print(f"✅ Saved to {args.out}")
    else:
        if console:
            from rich.markdown import Markdown
            console.print(Markdown(output))
        else:
            print(output)

def cmd_query(args):
    from cache import get_cached_summary
    from core import watch_video
    from providers import query_summary_llm
    console = get_rich_console()

    # Try cache first
    summary = get_cached_summary(args.video)
    
    if not summary:
        if console:
            console.print(f"[yellow]No cached summary found for this video. Running analysis first...[/yellow]")
            with console.status("[bold blue]🎬 Analyzing video to generate summary...[/bold blue]", spinner="dots"):
                summary = watch_video(video_path_or_url=args.video, provider=args.provider)
        else:
            print("No cached summary found. Analyzing video first...")
            summary = watch_video(video_path_or_url=args.video, provider=args.provider)

    # Now query the summary
    if console:
        with console.status("[bold green]🧠 Querying LLM about the video summary...[/bold green]", spinner="dots"):
            answer = query_summary_llm(summary["markdown"], args.question, provider=args.provider)
        console.print(f"\n[bold underline]Question:[/bold underline] {args.question}")
        console.print(f"[bold underline]Answer:[/bold underline]\n{answer}\n")
    else:
        answer = query_summary_llm(summary["markdown"], args.question, provider=args.provider)
        print(f"\nQuestion: {args.question}")
        print(f"Answer:\n{answer}\n")

def cmd_list(args):
    extensions = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".wmv"}
    directory = Path(args.directory).expanduser().resolve()
    videos = []
    for ext in extensions:
        videos.extend(directory.glob(f"*{ext}"))
        videos.extend(directory.glob(f"*{ext.upper()}"))
        
    console = get_rich_console()
    
    if not videos:
        if console:
            console.print(f"[red]No video files found in {directory}[/red]")
        else:
            print(f"No videos found in {directory}")
        return

    if console:
        from rich.table import Table
        table = Table(title=f"Videos in {directory}")
        table.add_column("Filename", style="cyan")
        table.add_column("Size (MB)", justify="right", style="green")
        for v in sorted(videos):
            size_mb = v.stat().st_size / (1024 * 1024)
            table.add_row(v.name, f"{size_mb:.1f}")
        console.print(table)
    else:
        print(f"\nVideos in {directory}:")
        for v in sorted(videos):
            size_mb = v.stat().st_size / (1024 * 1024)
            print(f"  {v.name:50s} {size_mb:6.1f} MB")

def main():
    parser = argparse.ArgumentParser(
        prog="video-watcher",
        description="🎬 VideoWatcher — Let AI agents see and understand video files & URLs",
    )
    sub = parser.add_subparsers(dest="command")

    # watch command
    p_watch = sub.add_parser("watch", help="Analyze a video file or URL")
    p_watch.add_argument("video", help="Path to local video file or web URL")
    p_watch.add_argument("--question", "-q", default="", help="Focused question to analyze")
    p_watch.add_argument("--provider", "-p", default="", help="LLM provider (gemini, claude, ollama)")
    p_watch.add_argument("--out", "-o", default="", help="Save output to file")
    p_watch.add_argument("--no-vision", action="store_true", help="Skip vision analysis (transcript only)")
    p_watch.add_argument("--no-audio", action="store_true", help="Skip audio analysis (visuals only)")
    p_watch.add_argument("--json", action="store_true", help="Output raw JSON")

    # query command
    p_query = sub.add_parser("query", help="Query a pre-analyzed video via the cached summary")
    p_query.add_argument("video", help="Path to local video file or web URL")
    p_query.add_argument("question", help="Question about the video content")
    p_query.add_argument("--provider", "-p", default="", help="LLM provider (gemini, claude, ollama)")

    # list command
    p_list = sub.add_parser("list", help="List videos in a directory")
    p_list.add_argument("directory", nargs="?", default="~/Desktop", help="Directory to scan")

    # serve command
    p_srv = sub.add_parser("serve", help="Start the MCP server")
    p_srv.add_argument("--port", type=int, default=19234)
    p_srv.add_argument("--stdio", action="store_true")

    args = parser.parse_args()

    if args.command == "watch":
        cmd_watch(args)
    elif args.command == "query":
        cmd_query(args)
    elif args.command == "list":
        cmd_list(args)
    elif args.command == "serve":
        import os
        os.execv(sys.executable, [sys.executable,
            str(Path(__file__).parent / "server.py"),
            "--port", str(args.port),
            *(["--stdio"] if args.stdio else [])
        ])
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
