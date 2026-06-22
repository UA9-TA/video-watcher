# 🎬 VideoWatcher — The AI Agent Video-Understanding Bridge

[![GitHub Stars](https://img.shields.io/github/stars/yourusername/videowatcher?style=for-the-badge)](https://github.com/yourusername/videowatcher)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://opensource.org/licenses/MIT)
[![FastMCP](https://img.shields.io/badge/MCP-FastMCP-blue?style=for-the-badge)](https://modelcontextprotocol.org)

**VideoWatcher** is an agent-native video understanding tool. Right now, AI coding assistants (like Claude Code, Cursor, and AntiGravity) can read your files and look at images, but they are completely blind to videos. 

VideoWatcher acts as a bridge: feed it any local video file (screencasts, bug screen-recordings, tutorials) or YouTube link, and it transcribes, extracts key scenes, analyzes them using Vision LLMs, and feeds a rich chronological markdown timeline straight into your agent's context.

---

## ⚡ The Vibe Coder's Advantage (Why Star This?)

Most video parsing scripts are slow, expensive, and blow up your agent's context window. VideoWatcher is built differently:

1. **Agent-First Semantic Cache:** VideoWatcher hashes video files (SHA-256) and web URLs. Repeated queries return instantly (<50ms) from the cache, costing **zero** API tokens.
2. **Gemini Native Multimodal Mode:** Gemini 2.5 Flash / 1.5 Flash supports raw video uploads. VideoWatcher uploads the video directly to the Gemini Files API, bypassing local frame extraction and Whisper transcription. It's **10x cheaper, 5x faster, and natively reads visual action + audio timing**.
3. **Dual-Tool Context Pruning:** Don't dump 20,000 tokens of frame descriptions into your agent! VideoWatcher exposes two tools:
    *   `watch_video()`: Provides a lightweight, high-level summary and chapter outline.
    *   `query_video()`: Lets the agent query specific details (e.g. *"What error message was printed at 03:15?"*), returning only that exact segment of information.
4. **YouTube & Web URL Support:** Agents can watch YouTube tutorials or web streams directly by passing the link. `yt-dlp` automatically streams and downsamples it for analysis.
5. **Hybrid Local-First Mode:** Zero API keys required! Run completely offline using local `faster-whisper` and Ollama (`llama3.2-vision` or `minicpm-v`).
6. **Beautiful Rich CLI:** A gorgeous interactive terminal UI showing animated spinners and markdown tables.

---

## 🛠️ Architecture

```
                       [Video Source]
                 (Local File or YouTube URL)
                             │
                             ▼
                     ┌───────────────┐
                     │ Cache Lookup  │───(Hit!)───► [Instant Cached MD]
                     └───────────────┘
                             │ (Miss)
                             ▼
                    ┌─────────────────┐
                    │ Provider Select │
                    └─────────────────┘
                             │
            ┌────────────────┼────────────────┐
            ▼                ▼                ▼
     [Gemini Native]  [Claude Vision]   [Local Ollama]
      Natively reads   Scene Extraction  Scene Extraction
      video + audio      + Speech-text     + Local Speech
                             │
                             ▼
                      [Update Cache]
                             │
                             ▼
                 [Markdown Summary for Agent]
```

---

## 🚀 Quick Start

### 1. Install Dependencies
Ensure you have `ffmpeg` installed on your system.
```bash
# macOS
brew install ffmpeg

# Clone & Install Python dependencies
git clone https://github.com/yourusername/videowatcher.git
cd videowatcher
pip install -r requirements.txt
```

### 2. Configure Environment
Create a `.env` file:
```bash
cp .env.example .env
```
Open `.env` and set your preferred provider API keys:
```env
# Gemini Native Mode (Recommended)
VW_PROVIDER=gemini
GEMINI_API_KEY=AIzaSy...

# Claude Vision Mode (Fallback)
# ANTHROPIC_API_KEY=sk-ant...
```

### 3. Start watching!

#### From the CLI:
```bash
# Analyze a video
python cli.py watch demo.mp4

# Analyze a YouTube video
python cli.py watch "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

# Instantly query a cached video (zero-token query)
python cli.py query demo.mp4 "What code did they change?"
```

#### Run the MCP Server:
```bash
python cli.py serve --port 19234
```

---

## 🤖 Connecting to AI Agents

### 1. Claude Code / AntiGravity
Register the HTTP server:
```bash
claude mcp add --transport http video-watcher http://127.0.0.1:19234/mcp
```

### 2. Cursor
Go to **Settings -> Features -> MCP**, click **Add New MCP Server**:
*   **Name:** `video-watcher`
*   **Type:** `sse` or `http` (SSE is recommended)
*   **URL:** `http://127.0.0.1:19234/mcp`

### 3. Claude Desktop
Add this to your `claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "video-watcher": {
      "command": "python3",
      "args": ["/absolute/path/to/VideoWatcher/server.py", "--stdio"]
    }
  }
}
```

---

## ⚙️ Config Options (.env)

| Env Variable | Description | Default |
| :--- | :--- | :--- |
| `VW_PROVIDER` | `gemini` (native), `claude` (frames), or `ollama` (local) | `gemini` |
| `GEMINI_API_KEY` | Google Gemini API Key | - |
| `ANTHROPIC_API_KEY` | Anthropic API Key | - |
| `VW_WHISPER_MODEL` | Local Whisper model (`tiny`, `base`, `small`, `medium`) | `base` |
| `VW_OLLAMA_MODEL` | Local Ollama vision model | `llama3.2-vision` |
| `VW_PORT` | Server Port | `19234` |

---

## 📄 License
MIT License. Feel free to use, modify, and star! ⭐
