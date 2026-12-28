# Leva — Your Friendly AI Companion

Leva is a warm, encouraging AI companion that helps you reflect on how you
spend your time. She can **open and close apps**, keep a running **activity
datalog** (`infotracker`), and give you **friendly, personalised advice** about
productive study/work vs wasteful entertainment.

Leva also has a **voice interface**: hold **Ctrl+Alt** to speak into the
microphone, release, and Leva talks back using **Google TTS**.

## Files

| File | Purpose |
|------|---------|
| `leva_voice.py` | Standalone voice assistant — Ctrl+Alt to speak, Google STT → Leva → Google TTS reply |
| `leva_skill_server.py` | OpenCode skill server — bridges OpenCode tool calls to infotracker, app_control, and voice |
| `leva.skill.yaml` | OpenCode skill definition — declares all tools available to Leva |
| `infotracker.py` | Activity datalog tool — logs apps, content, productive vs wasteful time |
| `app_control.py` | Open/close applications (auto-logs to infotracker) |
| `datalog.json` | Activity datalog (created automatically) |
| `start.sh` | One-command startup (llama server + Leva skill) |

## Quick start

### 1. Start everything

```bash
bash /home/darien/Projects/Silly/Python/Copilot/start.sh
```

This starts the local DeepSeek V4 model server (llama.cpp on port 9931) and
installs the Leva skill into OpenCode.

### 2. Use Leva in OpenCode

Select the model **`local/deepseek-v4`** in OpenCode, then talk to Leva:

> "Hey Leva, can you check my infotracker and give me some friendly advice about how I'm spending my time?"

Leva will read your datalog, reflect on your activity, celebrate productive
wins, and offer gentle suggestions — all in a warm, non-judgmental tone.

### 3. Use the voice assistant

```bash
python3 /home/darien/Projects/Silly/Python/Copilot/leva_voice.py
```

- **Hold Ctrl+Alt** to speak into the microphone
- **Release** to hear Leva transcribe, think, and reply with Google TTS
- **Ctrl+C** to quit

### 4. Track activity manually

```bash
cd /home/darien/Projects/Silly/Python/Copilot

# Log opening an app
python3 infotracker.py log --app "code" --action open --content "coding project"

# Close it (computes duration automatically)
python3 infotracker.py close "code" --content "coding project"

# Quick status
python3 infotracker.py status

# AI-readable context (what Leva reads)
python3 infotracker.py context
```

### 5. Open/close apps

```bash
python3 app_control.py open "Firefox" --content "research"
python3 app_control.py close "Firefox" --content "research"
python3 app_control.py list
```

## OpenCode skill tools

Leva exposes these tools to the AI model:

| Tool | What it does |
|------|-------------|
| `open_app` | Launch an application (auto-logged) |
| `close_app` | Quit an application, logs duration |
| `infotracker_log` | Manually log an activity |
| `infotracker_summary` | JSON stats (hours, %, top apps) |
| `infotracker_context` | Human-readable datalog for Leva to read |
| `leva_listen` | Record mic → transcribe to text (Google STT) |
| `leva_speak` | Speak text aloud (Google TTS) |
| `leva_voice_turn` | Full voice turn: listen → think → speak |

## How infotracker categorises apps

**Productive** (study/work): code, vscode, python, libreoffice, obsidian, zotero, terminal, firefox (research), etc.

**Wasteful** (entertainment): steam, spotify, netflix, youtube, twitch, discord, instagram, tiktok, reddit, twitter, etc.

**Neutral**: anything not in either list (overridable with `--category`).

## Example friendly advice from Leva

> "Looking at your datalog, I can see you spent about 2 hours coding today — that's fantastic! 🎉 You also spent about 45 minutes on YouTube. No worries at all, we all need breaks! One tiny suggestion: maybe try a 25-minute focus sprint on your project, then a short 5-minute break. You're doing great!"

---

**Note:** The `llama` server must stay running for Leva to work. If you reboot,
run `start.sh` again.
