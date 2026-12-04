#!/usr/bin/env bash
# Install the Prism skill into one or more agent hosts.
#
#   ./install.sh --claude            # ~/.claude/skills/prism
#   ./install.sh --codex             # ~/.codex/skills/prism
#   ./install.sh --antigravity       # ~/.gemini/antigravity/skills/prism
#   ./install.sh --cursor            # ~/.cursor/skills/prism
#   ./install.sh --all               # every host above
#
# Options:
#   --copy     copy files instead of symlinking (default: symlink to this checkout)
#   --force    replace an existing install at the target path
#   --dry-run  print what would happen without touching the filesystem
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/skill"
MODE=link FORCE=0 DRY=0
TARGETS=()

usage() { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

[ $# -eq 0 ] && usage 1
for arg in "$@"; do
  case "$arg" in
    --claude)      TARGETS+=("$HOME/.claude/skills/prism") ;;
    --codex)       TARGETS+=("$HOME/.codex/skills/prism") ;;
    --antigravity) TARGETS+=("$HOME/.gemini/antigravity/skills/prism") ;;
    --cursor)      TARGETS+=("$HOME/.cursor/skills/prism") ;;
    --all)         TARGETS+=("$HOME/.claude/skills/prism" "$HOME/.codex/skills/prism"
                             "$HOME/.gemini/antigravity/skills/prism" "$HOME/.cursor/skills/prism") ;;
    --copy)        MODE=copy ;;
    --force)       FORCE=1 ;;
    --dry-run)     DRY=1 ;;
    -h|--help)     usage 0 ;;
    *) echo "install.sh: unknown option $arg" >&2; usage 1 ;;
  esac
done
[ ${#TARGETS[@]} -eq 0 ] && { echo "install.sh: choose at least one host flag" >&2; exit 1; }
[ -f "$SRC/SKILL.md" ] || { echo "install.sh: $SRC/SKILL.md not found" >&2; exit 1; }

run() { if [ "$DRY" -eq 1 ]; then echo "+ $*"; else "$@"; fi; }

status=0 last="$SRC"
for dest in "${TARGETS[@]}"; do
  if [ -L "$dest" ] && [ "$(readlink "$dest")" = "$SRC" ] && [ "$MODE" = link ]; then
    echo "ok       $dest (already linked)"; continue
  fi
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    if [ "$FORCE" -ne 1 ]; then
      echo "skip     $dest exists (re-run with --force to replace)" >&2; status=1; continue
    fi
    run rm -rf "$dest"
  fi
  run mkdir -p "$(dirname "$dest")"
  if [ "$MODE" = link ]; then
    run ln -s "$SRC" "$dest"
  else
    run cp -R "$SRC" "$dest"
  fi
  [ "$DRY" -eq 1 ] || chmod +x "$dest/scripts/prism.py"
  echo "$MODE  $dest"
  last="$dest"
done

cat <<MSG

Runtime deps:  python3 -m pip install python-pptx "Pillow>=10.1" PyYAML playwright jsonschema && python3 -m playwright install chromium
Smoke test:    python3 "$last/scripts/prism.py" lookup --surface ppt --intent "kpi trend"
MSG
exit $status
