"""
cache.py — Smart cache manager for VideoWatcher.
Computes SHA-256 of files / URLs and saves processed summaries in ~/.cache/videowatcher/
"""

import os
import json
import hashlib
from pathlib import Path

CACHE_DIR = Path("~/.cache/videowatcher").expanduser()

def get_file_hash(file_path: str) -> str:
    """Compute SHA-256 hash of a file's first 8MB to keep it fast, plus file size."""
    path = Path(file_path).resolve()
    if not path.exists():
        return ""
    
    sha256 = hashlib.sha256()
    # Hash size and modification time as a fast check
    stat = path.stat()
    sha256.update(f"{stat.st_size}_{stat.st_mtime}".encode())
    
    # Also read first 8MB of file content
    try:
        with open(path, "rb") as f:
            chunk = f.read(8 * 1024 * 1024)
            sha256.update(chunk)
    except Exception:
        pass
        
    return sha256.hexdigest()

def get_url_hash(url: str) -> str:
    """Compute hash for a URL."""
    return hashlib.sha256(url.encode()).hexdigest()

def get_video_hash(path_or_url: str) -> str:
    """Get unique hash key for local path or web URL."""
    if path_or_url.startswith(("http://", "https://")):
        return get_url_hash(path_or_url)
    return get_file_hash(path_or_url)

def get_cached_summary(path_or_url: str) -> dict | None:
    """Retrieve cached summary if it exists."""
    video_hash = get_video_hash(path_or_url)
    if not video_hash:
        return None
        
    cache_path = CACHE_DIR / f"{video_hash}.json"
    if cache_path.exists():
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None

def save_cached_summary(path_or_url: str, summary: dict):
    """Save processed summary to local cache."""
    video_hash = get_video_hash(path_or_url)
    if not video_hash:
        return
        
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / f"{video_hash}.json"
    
    try:
        # Don't cache huge binary image components if any, but ensure markdown is saved
        cache_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"Error writing to cache: {e}")
