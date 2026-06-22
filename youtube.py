"""
youtube.py — Downloader module for VideoWatcher.
Downloads videos from YouTube or direct URLs in low resolution for cost-efficient AI processing.
"""

import os
import tempfile
from pathlib import Path

def is_url(path_or_url: str) -> bool:
    """Check if the path is a web URL."""
    return path_or_url.startswith(("http://", "https://", "www.youtube.com"))

def download_video(url: str, output_dir: str = None) -> str:
    """
    Downloads a video from YouTube or any direct link using yt-dlp.
    Selects worstvideo/low-resolution (max 360p/480p) to save bandwidth and API tokens.
    Returns: Absolute path of downloaded video file.
    """
    try:
        import yt_dlp
    except ImportError:
        raise ImportError("yt-dlp is not installed. Run 'pip install yt-dlp' to support URL downloads.")

    if not output_dir:
        output_dir = tempfile.mkdtemp(prefix="vw_download_")

    # Clean up URL format if it's just www.youtube.com
    if url.startswith("www."):
        url = "https://" + url

    out_tmpl = os.path.join(output_dir, "downloaded_video.%(ext)s")
    
    ydl_opts = {
        # Select best audio + worst video (up to 480p) to minimize file size and speed up download
        "format": "worstvideo[height>=240]+bestaudio/worst/best",
        "outtmpl": out_tmpl,
        "quiet": True,
        "no_warnings": True,
    }

    print(f"📥 Downloading video from: {url}")
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info)
        
        # In case the format merged audio+video and changed extension
        actual_path = Path(filename)
        if not actual_path.exists():
            # Try to search the output_dir for any downloaded file
            files = list(Path(output_dir).glob("downloaded_video.*"))
            if files:
                actual_path = files[0]
            else:
                raise FileNotFoundError(f"Failed to find downloaded video for {url}")
                
        print(f"💾 Video downloaded to: {actual_path} ({actual_path.stat().st_size / (1024*1024):.1f} MB)")
        return str(actual_path.resolve())
