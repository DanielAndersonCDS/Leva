#!/usr/bin/env bash
# start_leva.sh - Start Leva: llama.cpp server + OpenCode skill + voice assistant
set -euo pipefail

COPILOT_DIR="/home/darien/Projects/Silly/Python/Copilot"
LLAMA_MODEL="/home/darien/.cache/huggingface/hub/models--pengsonal--DeepSeek-V4-All-Devices-GGUF/blobs/cdf56f772febcbbde7b282c75b697500a87841ed9f3f0086f970995f5be4225d"
LLAMA_MMPROJ="/home/darien/.cache/huggingface/hub/models--pengsonal--DeepSeek-V4-All-Devices-GGUF/blobs/8213ca8a0b3fa60d0c592af4d8acc7b7fce79927629eade8563e8a35fb0a6972"
LOG_DIR="/tmp/opencode"

mkdir -p "$LOG_DIR"

# 1. Start the llama.cpp server if not already running
if ! ss -tlnp 2>/dev/null | grep -q "9931"; then
    echo "Starting llama.cpp server on port 9931..."
    nohup /home/darien/.local/bin/llama serve \
        -m "$LLAMA_MODEL" \
        --mmproj "$LLAMA_MMPROJ" \
        -a deepseek-v4 \
        --host 127.0.0.1 \
        --port 9931 \
        --ctx-size 32768 \
        > "$LOG_DIR/llama-serve.log" 2>&1 &
    echo "  Waiting for model to load..."
    for i in $(seq 1 30); do
        if curl -s http://127.0.0.1:9931/v1/models >/dev/null 2>&1; then
            echo "  llama server ready."
            break
        fi
        sleep 1
    done
else
    echo "llama server already running on 9931."
fi

# 2. Install the Leva OpenCode skill
SKILL_DIR="$HOME/.opencode/skills"
mkdir -p "$SKILL_DIR"
cp "$COPILOT_DIR/leva.skill.yaml" "$SKILL_DIR/leva.skill.yaml"
echo "Leva skill installed."

# 3. Reload OpenCode
if command -v opencode >/dev/null 2>&1; then
    opencode reload 2>/dev/null || true
fi

echo ""
echo "=== Leva is ready ==="
echo "Local model: local/deepseek-v4 (http://127.0.0.1:9931/v1)"
echo "OpenCode skill: leva"
echo ""
echo "Voice assistant:"
echo "  python3 $COPILOT_DIR/leva_voice.py"
echo "  (Hold Ctrl+Alt to speak, release to hear Leva reply with Google TTS)"
echo ""
echo "To use Leva in OpenCode chat, select model 'local/deepseek-v4'."
