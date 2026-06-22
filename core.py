"""
core.py — Orchestrates the VideoWatcher video understanding pipeline.

Supports:
- Local caching of summaries and frame JPEGs to prevent repetitive API charges.
- Direct YouTube / Web video URLs.
- Multi-provider visual analysis (Gemini Native, Claude Vision, Ollama local).
- Permanent keyframe storage and Markdown Visual Evidence embeds.
- Interactive synced HTML report generation.
"""

import os
import json
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

# Local imports
from cache import get_cached_summary, save_cached_summary, get_video_hash, CACHE_DIR
from youtube import is_url, download_video
from providers import (
    analyze_gemini_native,
    analyze_claude_vision,
    analyze_ollama_vision,
    ANTHROPIC_API_KEY,
    GEMINI_API_KEY,
)
from report import generate_html_report

# ── Config ────────────────────────────────────────────────────────────────────

MAX_FRAMES        = int(os.getenv("VW_MAX_FRAMES", "40"))       # cap frames sent to Vision
WHISPER_MODEL     = os.getenv("VW_WHISPER_MODEL", "base")       # tiny/base/small/medium/large
FRAME_INTERVAL    = float(os.getenv("VW_FRAME_INTERVAL", "3"))  # seconds between frames
SCENE_DETECT      = os.getenv("VW_SCENE_DETECT", "1") == "1"    # use scene-change detection
DEFAULT_PROVIDER  = os.getenv("VW_PROVIDER", "")                # gemini / claude / ollama


# ── Frame Extraction ──────────────────────────────────────────────────────────

def get_video_duration(video_path: str) -> float:
    """Return video duration in seconds using ffprobe."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet",
            "-show_entries", "format=duration",
            "-of", "json", video_path
        ],
        capture_output=True, text=True
    )
    try:
        data = json.loads(result.stdout)
        return float(data["format"]["duration"])
    except Exception:
        return 0.0


def extract_frames(video_path: str, output_dir: str, max_frames: int = MAX_FRAMES) -> list[dict]:
    """
    Extract frames from video.
    Uses scene-change detection first; falls back to uniform interval sampling.
    """
    duration = get_video_duration(video_path)
    if duration <= 0:
        duration = 10.0
    frames = []

    if SCENE_DETECT:
        scene_frames_dir = os.path.join(output_dir, "scenes")
        os.makedirs(scene_frames_dir, exist_ok=True)
        # 1. Run scene selection to extract frames
        subprocess.run([
            "ffmpeg", "-i", video_path,
            "-vf", "select='gt(scene,0.3)',scale=1280:-2",
            "-vsync", "vfr",
            "-frame_pts", "1",
            "-q:v", "3",
            f"{scene_frames_dir}/frame_%06d.jpg"
        ], capture_output=True)

        # 2. Run with showinfo to gather timestamps
        result = subprocess.run([
            "ffmpeg", "-i", video_path,
            "-vf", "select='gt(scene,0.3)',showinfo",
            "-vsync", "vfr",
            "-q:v", "3",
            "-f", "null", "-"
        ], capture_output=True, text=True)

        import re
        timestamps = []
        for line in result.stderr.splitlines():
            m = re.search(r"pts_time:([\d.]+)", line)
            if m:
                timestamps.append(float(m.group(1)))

        frame_files = sorted(Path(scene_frames_dir).glob("*.jpg"))
        for fp, ts in zip(frame_files, timestamps):
            if len(frames) >= max_frames:
                break
            frames.append({"path": str(fp), "timestamp_sec": ts})

    # If scene detection gave too few frames, fill with uniform samples
    if len(frames) < 5:
        # Clear directory if needed
        frames = []
        interval = max(FRAME_INTERVAL, duration / max_frames)
        timestamps = [i * interval for i in range(int(duration / interval) + 1)]
        for ts in timestamps[:max_frames]:
            out_path = os.path.join(output_dir, f"uniform_{ts:.1f}.jpg")
            subprocess.run([
                "ffmpeg", "-ss", str(ts), "-i", video_path,
                "-frames:v", "1", "-q:v", "3",
                "-vf", "scale=1280:-2",
                out_path
            ], capture_output=True)
            if os.path.exists(out_path):
                frames.append({"path": out_path, "timestamp_sec": ts})

    # Sort by timestamp
    frames.sort(key=lambda x: x["timestamp_sec"])
    return frames[:max_frames]


# ── Audio Transcription ───────────────────────────────────────────────────────

def transcribe_audio(video_path: str) -> list[dict]:
    """Extract audio and transcribe with faster-whisper."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return [{"start": 0.0, "end": 0.0, "text": "[faster-whisper not installed — no transcript]"}]

    # Extract audio to WAV
    temp_dir = tempfile.mkdtemp()
    audio_path = os.path.join(temp_dir, "audio.wav")
    subprocess.run([
        "ffmpeg", "-i", video_path,
        "-vn", "-acodec", "pcm_s16le",
        "-ar", "16000", "-ac", "1",
        audio_path
    ], capture_output=True)

    if not os.path.exists(audio_path):
        return [{"start": 0.0, "end": 0.0, "text": "[no audio track found]"}]

    # Transcribe
    try:
        model = WhisperModel(WHISPER_MODEL, device="auto", compute_type="auto")
        segments, _ = model.transcribe(audio_path, beam_size=5)
        
        result = []
        for seg in segments:
            result.append({
                "start": round(seg.start, 2),
                "end":   round(seg.end, 2),
                "text":  seg.text.strip(),
            })
        return result
    except Exception as e:
        return [{"start": 0.0, "end": 0.0, "text": f"[Transcription error: {e}]"}]


# ── Summary Builder ───────────────────────────────────────────────────────────

def format_timestamp(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def build_summary(
    video_name: str,
    duration: float,
    frames: list[dict],
    transcript: list[dict],
    user_question: str = "",
) -> dict:
    """Merge frames + transcript into a structured summary."""
    # Merge transcript segments with nearby frames
    def get_transcript_at(ts: float, window: float = 3.0) -> str:
        snippets = [
            seg["text"] for seg in transcript
            if abs(seg["start"] - ts) <= window or (seg["start"] <= ts <= seg["end"])
        ]
        return " ".join(snippets).strip()

    # Build structured timeline
    timeline = []
    for frame in frames:
        ts = frame["timestamp_sec"]
        timeline.append({
            "timestamp":   format_timestamp(ts),
            "seconds":     ts,
            "description": frame.get("description", ""),
            "transcript":  get_transcript_at(ts),
            "frame_path":  frame.get("path", "")
        })

    full_transcript = " ".join(seg["text"] for seg in transcript)

    result = {
        "video":           video_name,
        "duration_sec":    round(duration, 2),
        "duration":        format_timestamp(duration),
        "frame_count":     len(frames),
        "transcript":      transcript,
        "timeline":        timeline,
        "full_transcript": full_transcript,
    }

    # Markdown format for easy agent ingestion with embedded local images (Visual Evidence)
    lines = [
        f"# Video Analysis: {video_name}",
        f"**Duration:** {format_timestamp(duration)}  |  **Analysis Frames:** {len(frames)}",
        "",
    ]

    if user_question:
        lines += [f"**Focused Question:** {user_question}", ""]

    if full_transcript:
        lines += ["## 📝 Audio Transcript", full_transcript, ""]

    lines += ["## 🎬 Combined Visual/Audio Timeline", ""]
    for entry in timeline:
        lines.append(f"### [{entry['timestamp']}]")
        lines.append(f"**Visuals:** {entry['description']}")
        if entry["transcript"]:
            lines.append(f"**Audio:** *{entry['transcript']}*")
            
        # Add visual evidence link if frame file is present
        if entry["frame_path"]:
            frame_url = Path(entry["frame_path"]).resolve().as_uri()
            lines.append("")
            lines.append(f"![Frame at {entry['timestamp']}]({frame_url})")
            
        lines.append("")

    result["markdown"] = "\n".join(lines)
    return result


# ── Main Entrance ─────────────────────────────────────────────────────────────

def watch_video(
    video_path_or_url: str,
    question: str = "",
    output_dir: Optional[str] = None,
    skip_vision: bool = False,
    skip_transcript: bool = False,
    provider: str = DEFAULT_PROVIDER,
) -> dict:
    """
    Analyzes a local video file or web URL.
    Returns: A summary dictionary with 'markdown' text, metadata, and generates an HTML report.
    """
    # Calculate Cache Hash
    video_hash = get_video_hash(video_path_or_url)
    
    # 1. Cache Check
    cached = get_cached_summary(video_path_or_url)
    if cached:
        print(f"⚡ Cache Hit! Returning pre-analyzed summary.")
        # Re-trigger report generation if missing, so report is always available
        if not is_url(video_path_or_url):
            report_path = video_path_or_url.rsplit(".", 1)[0] + "_report.html"
            if not os.path.exists(report_path):
                generate_html_report(video_path_or_url, cached, report_path)
        return cached

    # 2. Handle URL Downloads
    is_web = is_url(video_path_or_url)
    video_path = video_path_or_url
    if is_web:
        download_dir = output_dir or tempfile.mkdtemp(prefix="vw_dl_")
        video_path = download_video(video_path_or_url, download_dir)

    video_path = str(Path(video_path).expanduser().resolve())
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video not found: {video_path}")

    # Establish permanent frames folder in the cache directory
    frames_dir = CACHE_DIR / "frames" / video_hash
    frames_dir.mkdir(parents=True, exist_ok=True)

    # Determine Provider
    if not provider:
        if GEMINI_API_KEY:
            provider = "gemini"
        elif ANTHROPIC_API_KEY:
            provider = "claude"
        else:
            provider = "ollama"

    print(f"🎬 VideoWatcher processing with provider: {provider}")

    # 3. Handle Gemini Native Direct Multimodal Pipeline
    if provider == "gemini" and not skip_vision and GEMINI_API_KEY:
        try:
            summary = analyze_gemini_native(video_path, question)
            # Add video name matching the original source
            summary["video"] = Path(video_path_or_url).name
            
            # Since Gemini runs fully in the cloud, extract a few frames locally 
            # so the HTML report and Visual Evidence embeds still work.
            print("  → Extracting local preview keyframes for reports...")
            preview_frames = extract_frames(video_path, str(frames_dir), max_frames=10)
            summary["frame_count"] = len(preview_frames)
            
            # Attach the local paths to our timeline
            # (Synthesizes times from previews)
            summary["timeline"] = []
            for f in preview_frames:
                summary["timeline"].append({
                    "timestamp": format_timestamp(f["timestamp_sec"]),
                    "seconds": f["timestamp_sec"],
                    "description": "[Natively parsed by Gemini]",
                    "transcript": "",
                    "frame_path": f["path"]
                })
            
            # Generate Interactive HTML report next to original video
            if not is_web:
                report_path = video_path.rsplit(".", 1)[0] + "_report.html"
                generate_html_report(video_path, summary, report_path)
                summary["report_path"] = report_path
            
            # Save to cache
            save_cached_summary(video_path_or_url, summary)
            return summary
        except Exception as e:
            print(f"⚠️ Gemini Native failed: {e}. Falling back to standard pipeline...")

    # 4. Standard Fallback Pipeline (Frame Extraction + Whisper + Vision LLM)
    print(f"  → Extracting keyframes to permanent cache: {frames_dir}")
    frames = extract_frames(video_path, str(frames_dir))
    
    transcript = []
    if not skip_transcript:
        print("  → Transcribing audio (Local Whisper)...")
        transcript = transcribe_audio(video_path)

    if not skip_vision:
        if provider == "claude":
            print("  → Analyzing frames (Claude Vision)...")
            frames = analyze_claude_vision(frames, question)
        elif provider == "ollama":
            print("  → Analyzing frames (Local Ollama Vision)...")
            frames = analyze_ollama_vision(frames, question)

    duration = get_video_duration(video_path)
    summary = build_summary(
        video_name=Path(video_path_or_url).name,
        duration=duration,
        frames=frames,
        transcript=transcript,
        user_question=question,
    )
    summary["provider"] = provider

    # Generate Interactive HTML report next to the video
    if not is_web:
        report_path = video_path.rsplit(".", 1)[0] + "_report.html"
        generate_html_report(video_path, summary, report_path)
        summary["report_path"] = report_path
    else:
        # Save report in current working directory for downloaded stream
        report_path = os.path.join(os.getcwd(), f"{video_hash}_report.html")
        generate_html_report(video_path, summary, report_path)
        summary["report_path"] = report_path

    # Save cache
    save_cached_summary(video_path_or_url, summary)
    return summary
