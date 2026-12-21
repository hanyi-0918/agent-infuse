#!/bin/sh
# keepopen：Infuse 没在运行，就在后台悄悄把它打开。
#
# 为什么：macOS 版 Infuse 点窗口左上角的红叉，整个 App 就退出了（不是只关窗口），
# 这是它写死的行为，设置里改不了。App 退出后，它就不会再自己定期扫描媒体库，
# 新放进网盘 / NAS 的片子要等你下次手动打开才出现。
#
# 这个脚本由 launchd 每天定时跑一次：
#   - 已经在运行：什么都不做（只记一行 "already running"）
#   - 没在运行：open -g -j 在后台隐藏打开，不抢焦点、不弹窗口
#
# 平时想让 Infuse 从眼前消失，按 ⌘H（隐藏），别点红叉。
#
# 用法：
#   keepopen.sh            # 检查一次
#   keepopen.sh --dry-run  # 只说会做什么
#
# 可用环境变量：
#   KO_APP_NAME  进程名，默认 Infuse
#   KO_APP_PATH  App 路径，默认 /Applications/Infuse.app

set -u

APP_NAME="${KO_APP_NAME:-Infuse}"
APP_PATH="${KO_APP_PATH:-/Applications/Infuse.app}"

now() { date '+%F %T'; }

if /usr/bin/pgrep -xq "$APP_NAME"; then
  echo "$(now) $APP_NAME already running"
  exit 0
fi

if [ ! -d "$APP_PATH" ]; then
  echo "$(now) 找不到 $APP_PATH，什么都没做" >&2
  exit 1
fi

if [ "${1:-}" = "--dry-run" ]; then
  echo "$(now) [dry-run] $APP_NAME 没在运行，会用 open -g -j 后台打开"
  exit 0
fi

# -g：不切到前台；-j：启动后隐藏
/usr/bin/open -g -j -a "$APP_PATH" && echo "$(now) $APP_NAME opened hidden"
