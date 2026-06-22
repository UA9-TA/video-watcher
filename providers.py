"""
providers.py — Model providers for VideoWatcher.
Supports Claude Vision (frame batches), Gemini Native (direct video upload), and Local Ollama.
"""

import os
import time
import base64
from pathlib import Path

# Load API keys from environment
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
GEMINI_API_KEY    = os.getenv("GEMINI_API_KEY", os.getenv("GOOGLE_API_KEY", ""))
OLLAMA_HOST       = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_MODEL      = os.getenv("VW_OLLAMA_MODEL", "llama3.2-vision")

def frame_to_base64(frame_path: str) -> str:
    with open(frame_path, "rb") as f:
        return base64.standard_b64encode(f.read()).decode("utf-8")

# ── Gemini Native Provider ───────────────────────────────────────────────────

def analyze_gemini_native(video_path: str, question: str = "") -> dict:
    """
    Uploads the video file directly to Gemini's Files API and uses gemini-2.5-flash.
    This processes both audio + video natively. No local Whisper/FFmpeg needed!
    """
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not set.")

    try:
        import google.generativeai as genai
    except ImportError:
        raise ImportError("google-generativeai is not installed. Run 'pip install google-generativeai'")

    genai.configure(api_key=GEMINI_API_KEY)
    
    print(f"☁️ Uploading video to Gemini API...")
    video_file = genai.upload_file(path=video_path)
    print(f"   File uploaded: {video_file.name}. Processing...")
    
    # Wait for the video processing to complete on Google's servers
    try:
        while video_file.state.name == "PROCESSING":
            time.sleep(2)
            video_file = genai.get_file(video_file.name)
            
        if video_file.state.name == "FAILED":
            raise RuntimeError(f"Gemini API video processing failed.")
    except Exception as e:
        # Cleanup file if possible on failure
        try:
            genai.delete_file(video_file.name)
        except Exception:
            pass
        raise e

    print("🧠 Gemini is analyzing video + audio natively...")
    
    prompt = (
        "You are an expert video understanding model. Analyze the uploaded video.\n"
        "Provide a comprehensive, high-quality markdown summary including:\n"
        "1. A high-level overview of the video.\n"
        "2. A detailed scene-by-scene visual and audio timeline with precise timestamps in [MM:SS] format.\n"
        "3. Key takeaways, code blocks, or UI elements shown.\n"
    )
    if question:
        prompt += f"\nSpecifically, focus on answering this user question: {question}\n"

    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content([video_file, prompt])
        
        # Build a synthetic result dict matching the core.py output format
        summary = {
            "video": Path(video_path).name,
            "markdown": response.text,
            "timeline": [],
            "full_transcript": "[Transcribed natively by Gemini]",
            "provider": "gemini-native"
        }
        return summary
    finally:
        # Always clean up the file from Google's servers to respect privacy
        try:
            print("🧹 Cleaning up uploaded file from Gemini server...")
            genai.delete_file(video_file.name)
        except Exception as e:
            print(f"Warning: Failed to delete Gemini file: {e}")

# ── Claude Vision Provider ────────────────────────────────────────────────────

def analyze_claude_vision(frames: list[dict], question: str = "") -> list[dict]:
    """
    Describe keyframes using Claude's Vision API (legacy core.py implementation).
    """
    if not ANTHROPIC_API_KEY:
        for f in frames:
            f["description"] = "[No ANTHROPIC_API_KEY set — vision skipped]"
        return frames

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    except ImportError:
        for f in frames:
            f["description"] = "[anthropic SDK not installed]"
        return frames

    BATCH_SIZE = 5
    for i in range(0, len(frames), BATCH_SIZE):
        batch = frames[i:i + BATCH_SIZE]
        content = []

        instruction = (
            "Describe each of the following video frames in order. "
            "For each frame, note what's on screen, any text/code visible, UI elements, and actions."
        )
        if question:
            instruction += f" Keep in mind the user is interested in: {question}"

        content.append({"type": "text", "text": instruction})

        for j, frame in enumerate(batch):
            content.append({
                "type": "text",
                "text": f"\n[Frame {i+j+1} — {frame['timestamp_sec']:.1f}s]"
            })
            content.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": frame_to_base64(frame["path"]),
                },
            })

        try:
            response = client.messages.create(
                model="claude-3-5-sonnet-latest", # Use Sonnet instead of hardcoded Opus
                max_tokens=2000,
                messages=[{"role": "user", "content": content}]
            )
            raw = response.content[0].text

            import re
            parts = re.split(r"\[Frame \d+", raw)
            parts = [p.strip() for p in parts if p.strip()]

            for j, frame in enumerate(batch):
                frame["description"] = parts[j] if j < len(parts) else raw
        except Exception as e:
            for frame in batch:
                frame["description"] = f"[Claude Vision error: {e}]"

        time.sleep(0.5)

    return frames

# ── Local Ollama Provider ─────────────────────────────────────────────────────

def analyze_ollama_vision(frames: list[dict], question: str = "") -> list[dict]:
    """
    Describe keyframes using a local Ollama vision model (e.g. llama3.2-vision).
    """
    import urllib.request
    import json

    print(f"🤖 Processing frames locally using Ollama ({OLLAMA_MODEL})...")
    
    for frame in frames:
        prompt = "Describe this video keyframe. Note text, code, and UI elements."
        if question:
            prompt += f" Answer the user's question about the frame: {question}"

        payload = {
            "model": OLLAMA_MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": [frame_to_base64(frame["path"])]
                }
            ],
            "stream": False
        }

        try:
            req = urllib.request.Request(
                f"{OLLAMA_HOST}/api/chat",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=30) as res:
                resp_data = json.loads(res.read().decode())
                frame["description"] = resp_data["message"]["content"].strip()
        except Exception as e:
            frame["description"] = f"[Ollama local vision error: {e}]"

    return frames


def query_summary_llm(summary_md: str, question: str, provider: str = "") -> str:
    """Queries an LLM text-only model to answer a question based on a video summary."""
    if not provider:
        if GEMINI_API_KEY:
            provider = "gemini"
        elif ANTHROPIC_API_KEY:
            provider = "claude"
        else:
            provider = "ollama"

    prompt = (
        f"Based on the following video analysis and transcription, please answer the user's question:\n\n"
        f"Video Analysis Summary:\n{summary_md}\n\n"
        f"User's Question: {question}\n\n"
        f"Answer clearly and concisely based ONLY on the provided video analysis contents."
    )

    if provider == "gemini" and GEMINI_API_KEY:
        try:
            import google.generativeai as genai
            genai.configure(api_key=GEMINI_API_KEY)
            model = genai.GenerativeModel("gemini-2.5-flash")
            response = model.generate_content(prompt)
            return response.text
        except Exception as e:
            return f"Error querying Gemini text model: {e}"

    elif provider == "claude" and ANTHROPIC_API_KEY:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
            response = client.messages.create(
                model="claude-3-5-sonnet-latest",
                max_tokens=1000,
                messages=[{"role": "user", "content": prompt}]
            )
            return response.content[0].text
        except Exception as e:
            return f"Error querying Claude text model: {e}"

    else:
        # Local Ollama
        import urllib.request
        import json
        
        # Use llama3.2 (text) if vision model was set to llama3.2-vision, else use the same model
        model_name = "llama3.2" if OLLAMA_MODEL == "llama3.2-vision" else OLLAMA_MODEL
        payload = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False
        }
        try:
            req = urllib.request.Request(
                f"{OLLAMA_HOST}/api/chat",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=30) as res:
                resp_data = json.loads(res.read().decode())
                return resp_data["message"]["content"].strip()
        except Exception as e:
            return f"Error querying local Ollama model: {e}"

