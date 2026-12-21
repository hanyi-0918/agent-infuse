#!/bin/sh
# music-guard：Infuse 开着的时候，把闲着的「音乐」App 关掉。
#
# 为什么：在 Infuse 8.5.x（macOS）里用鼠标拖进度条，松手时 Infuse 会同步询问
# 系统「音乐」App 的播放状态。如果「音乐」App 被系统悄悄拉起、在后台挂了很久、
# 已经不回应，Infuse 的主线程就会干等大约 20 秒，画面卡住、鼠标转圈。
# 键盘快进快退不走这条路，所以不卡。退出「音乐」App 立刻恢复。
#
# 怎么判断「音乐」在不在出声：不去问「音乐」App 本身（它卡住时，一问也会卡），
# 而是看 coreaudiod 替它创建的电源断言（pmset -g assertions 里的 "Created for PID: N."）。
# 正在出声的「音乐」App 一定有这条断言；有就不动。
#
# 用法：
#   music-guard.sh            # 检查一次（launchd 每 5 分钟调用一次）
#   music-guard.sh --dry-run  # 只说会做什么，不关任何东西
#
# 可用环境变量：
#   MG_PLAYER   播放器进程名，默认 Infuse
#   MG_TARGET   要关掉的进程名，默认 Music
#   MG_GRACE    发 TERM 后等几秒再 KILL，默认 3
#
# 日志：只在真正动手（或看到「音乐」正在放歌而放过它）时打一行，平时不出声。

set -u

PLAYER="${MG_PLAYER:-Infuse}"
TARGET="${MG_TARGET:-Music}"
GRACE="${MG_GRACE:-3}"
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1

now() { date '+%F %T'; }

# 1. 播放器没开：什么都不做
/usr/bin/pgrep -xq "$PLAYER" || exit 0

# 2. 「音乐」没开：什么都不做
PIDS=$(/usr/bin/pgrep -x "$TARGET") || exit 0

# 3. 「音乐」正在出声：不动
# 读不到断言就不动手：宁可这次不关，也不能误关正在放歌的「音乐」
if ! ASSERTIONS=$(/usr/bin/pmset -g assertions 2>/dev/null) || [ -z "$ASSERTIONS" ]; then
  echo "$(now) pmset 读不到电源断言，这次不动 $TARGET" >&2
  exit 0
fi
for p in $PIDS; do
  if printf '%s\n' "$ASSERTIONS" | grep -q "Created for PID: $p\."; then
    echo "$(now) $TARGET (pid $p) 正在出声，不动"
    exit 0
  fi
done

PIDS_ONE_LINE=$(echo $PIDS)

if [ "$DRY" -eq 1 ]; then
  echo "$(now) [dry-run] $PLAYER 开着、$TARGET 闲着 (pid $PIDS_ONE_LINE)，会把它关掉"
  exit 0
fi

# 4. 先礼后兵：TERM，等一会儿还在就 KILL
/usr/bin/pkill -TERM -x "$TARGET"
sleep "$GRACE"
if /usr/bin/pgrep -xq "$TARGET"; then
  /usr/bin/pkill -KILL -x "$TARGET"
  echo "$(now) $TARGET 没响应 TERM，已强制结束 (pid $PIDS_ONE_LINE)"
else
  echo "$(now) $PLAYER 开着、$TARGET 闲着，已关掉 (pid $PIDS_ONE_LINE)"
fi
