"""
report.py — Generates interactive, synced HTML reports for analyzed videos.
Creates a beautiful, responsive dark-mode web page linking the video player to the timeline.
"""

import os
import json
from pathlib import Path

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>VideoWatcher Report: {video_name}</title>
    <style>
        :root {{
            --bg-color: #0b0f19;
            --panel-bg: rgba(255, 255, 255, 0.03);
            --border-color: rgba(255, 255, 255, 0.08);
            --text-primary: #f3f4f6;
            --text-secondary: #9ca3af;
            --accent-color: #3b82f6;
            --accent-glow: rgba(59, 130, 246, 0.25);
            --active-bg: rgba(59, 130, 246, 0.15);
        }}

        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background-color: var(--bg-color);
            color: var(--text-primary);
            display: flex;
            flex-direction: column;
            height: 100vh;
            overflow: hidden;
        }}

        header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 1rem 2rem;
            border-bottom: 1px solid var(--border-color);
            background: rgba(11, 15, 25, 0.8);
            backdrop-filter: blur(12px);
            z-index: 10;
        }}

        header h1 {{
            font-size: 1.25rem;
            font-weight: 600;
            letter-spacing: -0.025em;
        }}

        .meta {{
            font-size: 0.875rem;
            color: var(--text-secondary);
        }}

        main {{
            display: flex;
            flex: 1;
            overflow: hidden;
        }}

        .player-container {{
            flex: 1.4;
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            background: #000;
            position: relative;
            border-right: 1px solid var(--border-color);
        }}

        video {{
            width: 100%;
            max-height: 90%;
            object-fit: contain;
            outline: none;
        }}

        .timeline-container {{
            flex: 1;
            display: flex;
            flex-direction: column;
            overflow: hidden;
            background: rgba(255, 255, 255, 0.01);
        }}

        .timeline-header {{
            padding: 1rem;
            font-size: 1rem;
            font-weight: 600;
            border-bottom: 1px solid var(--border-color);
            background: rgba(255, 255, 255, 0.02);
        }}

        .timeline-scroll {{
            flex: 1;
            overflow-y: auto;
            padding: 1rem;
        }}

        .timeline-item {{
            padding: 1rem;
            border-radius: 8px;
            border: 1px solid transparent;
            margin-bottom: 0.75rem;
            cursor: pointer;
            transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
        }}

        .timeline-item:hover {{
            background: var(--panel-bg);
            border-color: var(--border-color);
        }}

        .timeline-item.active {{
            background: var(--active-bg);
            border-color: var(--accent-color);
            box-shadow: 0 0 12px var(--accent-glow);
        }}

        .item-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 0.5rem;
        }}

        .timestamp {{
            font-family: monospace;
            font-weight: bold;
            color: var(--accent-color);
            background: rgba(59, 130, 246, 0.1);
            padding: 0.125rem 0.375rem;
            border-radius: 4px;
            font-size: 0.875rem;
        }}

        .description {{
            font-size: 0.95rem;
            line-height: 1.5;
            margin-bottom: 0.5rem;
        }}

        .audio-text {{
            font-size: 0.875rem;
            font-style: italic;
            color: var(--text-secondary);
            border-left: 2px solid var(--border-color);
            padding-left: 0.5rem;
        }}

        .frame-preview {{
            margin-top: 0.75rem;
            border-radius: 6px;
            overflow: hidden;
            border: 1px solid var(--border-color);
        }}

        .frame-preview img {{
            width: 100%;
            display: block;
        }}

        /* Custom Scrollbar */
        ::-webkit-scrollbar {{
            width: 6px;
        }}
        ::-webkit-scrollbar-track {{
            background: transparent;
        }}
        ::-webkit-scrollbar-thumb {{
            background: var(--border-color);
            border-radius: 3px;
        }}
        ::-webkit-scrollbar-thumb:hover {{
            background: var(--text-secondary);
        }}
    </style>
</head>
<body>
    <header>
        <h1>🎬 VideoWatcher: {video_name}</h1>
        <div class="meta">Duration: {duration} | Frames Analysed: {frame_count}</div>
    </header>
    <main>
        <div class="player-container">
            <video id="main-video" controls src="{video_src}"></video>
        </div>
        <div class="timeline-container">
            <div class="timeline-header">Timeline Navigation</div>
            <div class="timeline-scroll" id="timeline-list">
                {timeline_items}
            </div>
        </div>
    </main>

    <script>
        const video = document.getElementById('main-video');
        const items = document.querySelectorAll('.timeline-item');
        const scrollContainer = document.getElementById('timeline-list');

        // Clicking an item seeks the video
        items.forEach(item => {{
            item.addEventListener('click', () => {{
                const time = parseFloat(item.dataset.time);
                video.currentTime = time;
                video.play();
            }});
        }});

        // Highlight current item on playback
        video.addEventListener('timeupdate', () => {{
            const currTime = video.currentTime;
            let activeItem = null;

            for (let i = 0; i < items.length; i++) {{
                const itemTime = parseFloat(items[i].dataset.time);
                const nextTime = i + 1 < items.length ? parseFloat(items[i+1].dataset.time) : Infinity;

                if (currTime >= itemTime && currTime < nextTime) {{
                    activeItem = items[i];
                    break;
                }}
            }}

            if (activeItem) {{
                items.forEach(el => el.classList.remove('active'));
                activeItem.classList.add('active');
                
                // Smooth scroll active item into view
                activeItem.scrollIntoView({{
                    behavior: 'smooth',
                    block: 'nearest'
                }});
            }}
        }});
    </script>
</body>
</html>
"""

def generate_html_report(video_path: str, summary: dict, output_path: str):
    """
    Builds a self-contained interactive HTML page.
    Args:
        video_path:  Absolute path to the video file
        summary:     The generated summary dictionary containing timeline entries
        output_path: Target path to write the HTML report
    """
    video_name = Path(video_path).name
    
    # We resolve the video path relative to the HTML report location
    # so that the local video element plays correctly
    try:
        video_rel = os.path.relpath(video_path, start=os.path.dirname(output_path))
    except Exception:
        video_rel = video_path

    timeline_items_html = []
    
    for entry in summary.get("timeline", []):
        seconds = entry.get("seconds", 0.0)
        timestamp = entry.get("timestamp", "00:00")
        desc = entry.get("description", "Visual details")
        transcript = entry.get("transcript", "")
        
        audio_html = f'<div class="audio-text">🗣️ "{transcript}"</div>' if transcript else ""
        
        # Frame preview integration (if frame is cached/present)
        # Note: In the future, we could copy frames next to the report
        
        item_html = f"""
        <div class="timeline-item" data-time="{seconds}">
            <div class="item-header">
                <span class="timestamp">{timestamp}</span>
            </div>
            <div class="description">{desc}</div>
            {audio_html}
        </div>
        """
        timeline_items_html.append(item_html)

    html_content = HTML_TEMPLATE.format(
        video_name=video_name,
        duration=summary.get("duration", "00:00"),
        frame_count=summary.get("frame_count", 0),
        video_src=video_rel,
        timeline_items="\n".join(timeline_items_html)
    )

    Path(output_path).write_text(html_content, encoding="utf-8")
    print(f"🖥️ Interactive HTML report generated at: {output_path}")
