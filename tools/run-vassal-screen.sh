#!/usr/bin/env bash
set -Eeuo pipefail

# Attach a browser-accessible VNC view to an X display and launch the module
# unless a VASSAL Player already exists there. Starts Xpra if the display is absent.
ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  cat <<'HELP'
Использование: tools/run-vassal-screen.sh [путь-к-vmod]

Подключается к доступному X-дисплею или запускает отдельный Xpra-дисплей,
запускает Openbox при необходимости, модуль (если Player там ещё нет),
x11vnc и noVNC.
Откройте напечатанный localhost URL; Ctrl+C останавливает запущенные скриптом
службы, Player и созданный скриптом Xpra-дисплей. Уже работающие процессы
скрипт не останавливает.

Настройки через переменные окружения:
  VASSAL_DISPLAY=:3       X-дисплей (по умолчанию :3)
  XPRA_BIN=/path/to/xpra  Xpra launcher (по умолчанию из PATH)
  VASSAL_VNC_PORT=5900    VNC порт
  VASSAL_WEB_PORT=6080    noVNC порт
  NOVNC_PROXY=/path/...   путь к utils/novnc_proxy
  VASSAL_BIN=/path/...    путь к VASSAL launcher
HELP
  exit 0
fi
MODULE="${1:-$ROOT_DIR/dist/Paths_of_Glory_10.8.0.0_ru.vmod}"
DISPLAY_ID="${VASSAL_DISPLAY:-:3}"
VNC_PORT="${VASSAL_VNC_PORT:-5900}"
WEB_PORT="${VASSAL_WEB_PORT:-6080}"
NOVNC_PROXY="${NOVNC_PROXY:-}"
VASSAL_BIN="${VASSAL_BIN:-/usr/bin/vassal}"
XPRA_BIN="${XPRA_BIN:-$(command -v xpra || true)}"
started_groups=()
started_vassal_pid=""
xpra_pid=""
xpra_started=0

fail() { printf 'Ошибка: %s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1 || fail "не найдена команда: $1"; }
port_free() { ! ss -H -ltn "sport = :$1" 2>/dev/null | grep -q .; }
cleanup() {
  local group_id
  if [[ -n "$started_vassal_pid" ]] && kill -0 "$started_vassal_pid" 2>/dev/null; then
    kill "$started_vassal_pid" 2>/dev/null || true
  fi
  for ((i=${#started_groups[@]}-1; i>=0; i--)); do
    group_id="${started_groups[i]}"
    kill -- "-$group_id" 2>/dev/null || true
  done
  if [[ -n "$xpra_pid" ]]; then
    if (( xpra_started )) && kill -0 "$xpra_pid" 2>/dev/null; then
      # Only issue xpra stop after confirming this invocation created the server.
      "$XPRA_BIN" stop "$DISPLAY_ID" >/dev/null 2>&1 || kill -- "-$xpra_pid" 2>/dev/null || true
    else
      # Startup was interrupted or timed out; terminate only our Xpra group.
      kill -- "-$xpra_pid" 2>/dev/null || true
    fi
    wait "$xpra_pid" 2>/dev/null || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

[[ -r "$MODULE" ]] || fail "файл модуля не найден: $MODULE"
[[ -x "$VASSAL_BIN" ]] || fail "не найден исполняемый VASSAL_BIN: $VASSAL_BIN"
[[ "$DISPLAY_ID" =~ ^:[0-9]+$ ]] || fail "VASSAL_DISPLAY должен иметь вид :N, например :3"
[[ "$VNC_PORT" =~ ^[0-9]+$ && "$WEB_PORT" =~ ^[0-9]+$ ]] || fail "порты должны быть числами"
(( VNC_PORT > 0 && VNC_PORT <= 65535 && WEB_PORT > 0 && WEB_PORT <= 65535 )) || fail "порты должны быть в диапазоне 1–65535"

for command in xset xprop openbox x11vnc ss pgrep setsid; do have "$command"; done
if [[ -z "$NOVNC_PROXY" ]]; then
  for candidate in \
    "${HOME:-}/opt/noVNC/utils/novnc_proxy" \
    /usr/share/novnc/utils/novnc_proxy \
    /usr/share/webapps/novnc/utils/novnc_proxy; do
    if [[ -x "$candidate" ]]; then NOVNC_PROXY="$candidate"; break; fi
  done
fi
[[ -x "$NOVNC_PROXY" ]] || fail "noVNC proxy не найден; задайте NOVNC_PROXY=/путь/к/novnc_proxy"

if ! DISPLAY="$DISPLAY_ID" xset q >/dev/null 2>&1; then
  [[ -n "$XPRA_BIN" && -x "$XPRA_BIN" ]] || fail "X-дисплей $DISPLAY_ID недоступен; установите Xpra или задайте XPRA_BIN"
  # Xpra --daemon=no stays in this process, so its PID belongs to this script.
  # Default Xpra transport is a local Unix socket; no TCP listener is enabled.
  setsid "$XPRA_BIN" start "$DISPLAY_ID" --daemon=no --use-display=no --attach=no &
  xpra_pid="$!"
  for _ in {1..40}; do
    if DISPLAY="$DISPLAY_ID" xset q >/dev/null 2>&1 \
      && "$XPRA_BIN" info "$DISPLAY_ID" >/dev/null 2>&1 \
      && kill -0 "$xpra_pid" 2>/dev/null; then
      xpra_started=1
      break
    fi
    kill -0 "$xpra_pid" 2>/dev/null || fail "Xpra не смог запустить дисплей $DISPLAY_ID"
    sleep 0.25
  done
  (( xpra_started )) || fail "Xpra не поднял дисплей $DISPLAY_ID за 10 секунд"
fi
port_free "$VNC_PORT" || fail "порт VNC $VNC_PORT занят; не запускаю второй сервер"
port_free "$WEB_PORT" || fail "порт noVNC $WEB_PORT занят; не запускаю второй прокси"

# Start Openbox only if the selected X display has no window manager.
if ! DISPLAY="$DISPLAY_ID" xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q 'window id #'; then
  setsid env -u WAYLAND_DISPLAY DISPLAY="$DISPLAY_ID" openbox --replace &
  started_groups+=("$!")
  # Give Openbox time to claim the display before starting VASSAL.
  for _ in {1..20}; do
    DISPLAY="$DISPLAY_ID" xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q 'window id #' && break
    sleep 0.25
  done
  DISPLAY="$DISPLAY_ID" xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q 'window id #' || fail "Openbox не смог подключиться к $DISPLAY_ID"
fi

# VASSAL's wrapper detaches its Java Player. Inspect process environment and
# arguments instead of matching the wrapper command line (which may match us).
existing_player=""
for proc_cmd in /proc/[0-9]*/cmdline; do
  [[ -r "$proc_cmd" ]] || continue
  proc_pid="${proc_cmd#/proc/}"
  proc_pid="${proc_pid%/cmdline}"
  tr '\0' ' ' <"$proc_cmd" 2>/dev/null | grep -q 'VASSAL\.launch\.Player' || continue
  [[ -r "/proc/$proc_pid/environ" ]] || continue
  if tr '\0' '\n' <"/proc/$proc_pid/environ" 2>/dev/null | grep -Fxq "DISPLAY=$DISPLAY_ID"; then
    existing_player="$proc_pid"
    break
  fi
done

if [[ -n "$existing_player" ]]; then
  printf 'На дисплее %s уже работает VASSAL (PID %s); использую его окно.\n' "$DISPLAY_ID" "$existing_player"
else
  before_players=" $(pgrep -f 'VASSAL\.launch\.Player' 2>/dev/null | tr '\n' ' ') "
  setsid env -u WAYLAND_DISPLAY DISPLAY="$DISPLAY_ID" "$VASSAL_BIN" "$MODULE" &
  started_groups+=("$!")
  # The launcher wrapper exits quickly; capture the Java Player it creates so
  # Ctrl+C can stop only the session started by this invocation.
  for _ in {1..40}; do
    for proc_cmd in /proc/[0-9]*/cmdline; do
      [[ -r "$proc_cmd" ]] || continue
      proc_pid="${proc_cmd#/proc/}"
      proc_pid="${proc_pid%/cmdline}"
      [[ "$before_players" == *" $proc_pid "* ]] && continue
      tr '\0' ' ' <"$proc_cmd" 2>/dev/null | grep -q 'VASSAL\.launch\.Player' || continue
      [[ -r "/proc/$proc_pid/environ" ]] || continue
      if tr '\0' '\n' <"/proc/$proc_pid/environ" 2>/dev/null | grep -Fxq "DISPLAY=$DISPLAY_ID"; then
        started_vassal_pid="$proc_pid"
        break 2
      fi
    done
    sleep 0.25
  done
  [[ -n "$started_vassal_pid" ]] || fail "VASSAL Player не появился на $DISPLAY_ID; проверьте запуск вручную"
fi

setsid env -u WAYLAND_DISPLAY x11vnc -display "$DISPLAY_ID" -rfbport "$VNC_PORT" \
  -localhost -forever -shared -nopw &
started_groups+=("$!")
setsid "$NOVNC_PROXY" --vnc "localhost:$VNC_PORT" --listen "127.0.0.1:$WEB_PORT" &
started_groups+=("$!")

printf 'Откройте http://127.0.0.1:%s/vnc.html\n' "$WEB_PORT"
printf 'Нажмите Ctrl+C для остановки запущенных этим скриптом процессов.\n'
wait
