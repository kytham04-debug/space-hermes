#!/bin/sh
# Boot script for the @galaxy.whatif team on the Hostinger VPS (official Hermes Docker image).
# Runs as the hermes user, HERMES_HOME=/opt/data (persistent volume). bootstrap.sh downloads this kit first.
# The kit is the source of truth for roles, configs and skills: re-copied on every start.
# Memories, sessions, the Kanban board, cron jobs and the Claude CLI live in the volume and survive restarts.
set -eu
H="${HERMES_HOME:-/opt/data}"
KIT="${KIT_DIR:-$H/space-kit}"
SHARED="$H/space-shared"
PROFILES="space-director space-writer space-factcheck space-creative space-editor space-qc space-publisher"
NPM_PREFIX="$H/.npm-global"
export PATH="$NPM_PREFIX/bin:$PATH"
export CLAUDE_SUBSCRIPTION_DIRECTSDK_COMMAND="$NPM_PREFIX/bin/claude"
unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY 2>/dev/null || true

# Wait (instead of crash-looping) until the secrets are filled in, in hPanel > Docker Manager > space-hermes > environment.
missing=""
for v in CLAUDE_CODE_OAUTH_TOKEN TELEGRAM_BOT_TOKEN TELEGRAM_ALLOWED_USERS BUFFER_API_KEY; do
  eval "val=\${$v:-}"; [ -n "$val" ] || missing="$missing $v"
done
if [ -n "$missing" ]; then
  echo "[space] waiting: fill in$missing in the project's environment, then redeploy" >&2
  exec sleep infinity
fi
: "${TELEGRAM_HOME_CHANNEL:=$TELEGRAM_ALLOWED_USERS}"

if ! "$NPM_PREFIX/bin/claude" --version >/dev/null 2>&1; then
  echo "[space] installing Claude Code CLI"
  npm install -g --prefix "$NPM_PREFIX" --allow-scripts=@anthropic-ai/claude-code @anthropic-ai/claude-code >/dev/null 2>&1 || true
  "$NPM_PREFIX/bin/claude" --version >/dev/null 2>&1 || \
    node "$NPM_PREFIX/lib/node_modules/@anthropic-ai/claude-code/install.cjs" || true
fi
claude --version || true

echo "[space] syncing shared skills"
mkdir -p "$SHARED" "$SHARED/instagram-memory"
rm -rf "$SHARED/skills"; cp -R "$KIT/shared/skills" "$SHARED/skills"
[ -f "$SHARED/calendar.md" ]     || printf '# @galaxy.whatif calendar\n\n' > "$SHARED/calendar.md"
[ -f "$SHARED/ideas.md" ]        || printf '# Idea backlog\n\n' > "$SHARED/ideas.md"
[ -f "$SHARED/hashtags-log.md" ] || printf '# Hashtag sets used (newest last)\n\n' > "$SHARED/hashtags-log.md"

# --- Video tools (Phase 2): Kokoro voice, fonts, Python env. All free, cached in the volume. ---
VENV="$H/space-venv"; MODELS="$SHARED/models"; FONTS="$SHARED/fonts"
mkdir -p "$MODELS" "$FONTS" "$SHARED/media" "$SHARED/reels" "$SHARED/music"
# kokoro-onnx needs Python 3.10-3.13 and the image ships 3.14, so the voice env gets its own 3.12 via uv.
if ! "$VENV/bin/python" -c "import kokoro_onnx, soundfile" >/dev/null 2>&1; then
  echo "[space] installing voice tools (Python 3.12 + kokoro-onnx)"
  UVENV="$H/.uv-tool"
  [ -x "$UVENV/bin/uv" ] || { python3 -m venv "$UVENV" && "$UVENV/bin/python" -m pip install -q "uv==0.9.*"; } || true
  export UV_PYTHON_INSTALL_DIR="$H/.uv-python" UV_CACHE_DIR="$H/.uv-cache"
  rm -rf "$VENV"
  "$UVENV/bin/uv" venv -q --python 3.12 "$VENV" && \
    "$UVENV/bin/uv" pip install -q --python "$VENV/bin/python" "kokoro-onnx==0.6.1" "soundfile>=0.12" \
    || echo "[space] voice tools install failed" >&2
fi
KREL="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
for f in kokoro-v1.0.int8.onnx voices-v1.0.bin; do
  [ -s "$MODELS/$f" ] || { echo "[space] downloading $f"; curl -fsSL -o "$MODELS/$f.part" "$KREL/$f" && mv "$MODELS/$f.part" "$MODELS/$f" || echo "[space] download failed: $f" >&2; }
done
[ -s "$FONTS/Anton-Regular.ttf" ] || curl -fsSL -o "$FONTS/Anton-Regular.ttf" \
  "https://raw.githubusercontent.com/google/fonts/main/ofl/anton/Anton-Regular.ttf" || echo "[space] font download failed" >&2
GF="https://raw.githubusercontent.com/google/fonts/main/ofl"
for pair in "BebasNeue-Regular.ttf bebasneue" "ArchivoBlack-Regular.ttf archivoblack" "Poppins-Bold.ttf poppins" "Poppins-ExtraBold.ttf poppins"; do
  set -- $pair
  [ -s "$FONTS/$1" ] || curl -fsSL -o "$FONTS/$1" "$GF/$2/$1" || echo "[space] font download failed: $1" >&2
done
mkdir -p "$SHARED/style" "$SHARED/references"
"$VENV/bin/python" -c "import kokoro_onnx" >/dev/null 2>&1 && echo "[space] voice tools ready" || echo "[space] voice tools NOT ready" >&2

if [ -n "${ATLAS_API_KEY:-}" ]; then echo "[space] Atlas Cloud key: set (video clips on, cap \$${ATLAS_DAILY_USD:-3}/day)"; else echo "[space] Atlas Cloud key: missing (real images only)"; fi
[ -s "$H/.media-token" ] || { umask 077; python3 -c "import secrets;print(secrets.token_hex(32))" > "$H/.media-token"; }
MEDIA_BASE_URL="${STUDIO_PUBLIC_URL:-https://space-hermes.srv2287397.hstgr.cloud}/media/$(cat "$H/.media-token")"

[ -s "$H/.studio-api-key" ] || { umask 077; python3 -c "import secrets;print(secrets.token_hex(32))" > "$H/.studio-api-key"; }
STUDIO_API_KEY="$(cat "$H/.studio-api-key")"

write_env() {  # $1 = profile
  f="$H/profiles/$1/.env"
  umask 077
  {
    echo "CLAUDE_CODE_OAUTH_TOKEN=$CLAUDE_CODE_OAUTH_TOKEN"
    echo "CLAUDE_SUBSCRIPTION_DIRECTSDK_COMMAND=$CLAUDE_SUBSCRIPTION_DIRECTSDK_COMMAND"
    echo "INSTAGRAM_MEMORY_DIR=$SHARED/instagram-memory"
    echo "SPACE_SHARED=$SHARED"
    echo "SPACE_SCRIPTS=$SHARED/skills/scripts"
    echo "SPACE_PY=$VENV/bin/python"
    echo "KOKORO_DIR=$MODELS"
    echo "SPACE_FONTS=$FONTS"
    echo "SPACE_VOICE=${SPACE_VOICE:-af_heart}"
    echo "MEDIA_BASE_URL=$MEDIA_BASE_URL"
    [ -n "${TAVILY_API_KEY:-}" ] && echo "TAVILY_API_KEY=$TAVILY_API_KEY"
    case "$1" in
      space-director)
        echo "TELEGRAM_BOT_TOKEN=$TELEGRAM_BOT_TOKEN"
        echo "TELEGRAM_ALLOWED_USERS=$TELEGRAM_ALLOWED_USERS"
        echo "TELEGRAM_HOME_CHANNEL=$TELEGRAM_HOME_CHANNEL"
        echo "BUFFER_API_KEY=$BUFFER_API_KEY"
        echo "API_SERVER_KEY=$STUDIO_API_KEY" ;;
      space-publisher|space-qc)
        echo "BUFFER_API_KEY=$BUFFER_API_KEY" ;;
      space-creative)
        [ -n "${ATLAS_API_KEY:-}" ] && echo "ATLAS_API_KEY=$ATLAS_API_KEY"
        echo "ATLAS_VIDEO_MODEL=${ATLAS_VIDEO_MODEL:-bytedance/seedance-v1-pro-t2v-720p}"
        echo "ATLAS_USD_PER_SECOND=${ATLAS_USD_PER_SECOND:-0.05}"
        echo "ATLAS_DAILY_USD=${ATLAS_DAILY_USD:-3}" ;;
    esac
  } > "$f"
}

for p in $PROFILES; do
  if [ ! -d "$H/profiles/$p" ]; then
    echo "[space] creating profile $p"
    hermes profile create "$p" --description "$(cat "$KIT/profiles/$p/DESCRIPTION")"
  fi
  if [ ! -d "$H/profiles/$p/plugins/claude-subscription-directsdk-experimental" ]; then
    echo "[space] installing Claude subscription provider for $p"
    hermes -p "$p" plugins install claude-subscription-directsdk </dev/null || echo "[space] plugin install failed for $p" >&2
  fi
  cp "$KIT/profiles/$p/SOUL.md"     "$H/profiles/$p/SOUL.md"
  cp "$KIT/profiles/$p/config.yaml" "$H/profiles/$p/config.yaml"
  write_env "$p"
done

[ -f "$H/kanban.db" ] || hermes kanban init || true

if [ ! -f "$SHARED/.cron-v4" ]; then
  echo "[space] (re)creating scheduled jobs"
  rm -f "$H/profiles/space-director/cron/jobs.json"
  sh "$KIT/deploy/cron-jobs.sh" && touch "$SHARED/.cron-v4"
fi

echo "[space] starting Space Studio dashboard on :${STUDIO_PORT:-8090} (read-only)"
( while true; do python3 "$KIT/studio/app.py"; echo "[studio] exited; restarting in 5s" >&2; sleep 5; done ) &

# The image's default profile also sees TELEGRAM_BOT_TOKEN in the container env.
# If its gateway grabs the bot, a generic Hermes (no SOUL, no skills) answers Ky.
# Explicit enabled:false wins over the env token, so only the director owns the bot.
echo "[space] keeping Telegram off the default profile"
hermes config set --force telegram.enabled false >/dev/null 2>&1 || echo "[space] could not disable telegram on default profile" >&2
hermes gateway restart >/dev/null 2>&1 || true
sleep 8

echo "[space] starting space-director gateway under s6 (Telegram + Kanban dispatcher + cron)"
hermes -p space-director gateway restart || echo "[space] gateway start reported an error; check: hermes -p space-director gateway status" >&2
sleep 20
if ! hermes -p space-director gateway status >/dev/null 2>&1; then
  echo "[space] director gateway not up yet; retrying once" >&2
  hermes -p space-director gateway start || hermes -p space-director gateway restart || true
  sleep 20
fi
hermes -p space-director gateway status || true
echo "[space] setup done; keeping the container alive"
exec sleep infinity
