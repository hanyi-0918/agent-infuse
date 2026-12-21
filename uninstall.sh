#!/bin/bash
set -eu

fail() { printf '错误：%s\n' "$*" >&2; exit 1; }
[ "$(uname -s)" = Darwin ] || fail '此脚本仅适用于 macOS。'
root=$(cd "$(dirname "$0")" && pwd -P)
prefix="$HOME/.local/share/agent-infuse"
logs="$HOME/Library/Logs/agent-infuse"
agents="$HOME/Library/LaunchAgents"
domain="gui/$(id -u)"
yes=0
dry=0
components=
while [ "$#" -gt 0 ]; do
    case "$1" in
        music-guard|keepopen|rotate-covers)
            case " $components " in
                *" $1 "*) ;;
                *) components="${components:+$components }$1" ;;
            esac ;;
        --prefix)
            [ "$#" -ge 2 ] && [ -n "$2" ] || fail '--prefix 需要目录参数。'
            prefix=$2
            shift ;;
        --yes) yes=1 ;;
        --dry-run) dry=1 ;;
        *) fail "用法：$0 [music-guard] [keepopen] [rotate-covers] [--prefix DIR] [--dry-run] [--yes]" ;;
    esac
    shift
done
components=${components:-"music-guard keepopen"}
case "$prefix" in
    /*) ;;
    *) prefix="$PWD/$prefix" ;;
esac
if [ "$prefix" -ef "$root" ] || [ "$prefix" -ef "$HOME" ] || [ "$prefix" -ef / ]; then
    fail '请指定独立的安装目录。'
fi

run() {
    if [ "$dry" = 1 ]; then
        printf '演练：'
        for arg in "$@"; do
            printf ' %s' "$arg"
        done
        printf '\n'
    else
        "$@"
    fi
}

for component in $components; do
    label="io.github.agent-infuse.$component"
    run launchctl bootout "$domain/$label" 2>/dev/null || :
    run rm -f "$agents/$label.plist"
done

echo "保留日志目录：$logs"
if [ "$yes" = 0 ]; then
    if [ "$dry" = 1 ]; then
        echo '演练：删除前会询问是否继续。'
    else
        printf '删除 %s 内所选组件的安装文件（含所选封面任务的配置），并清理空目录？[y/N] ' "$prefix"
        read -r reply || exit 0
        case "$reply" in y|Y|yes|YES) ;; *) exit 0 ;; esac
    fi
fi

# 自定义目录可能还有其他文件，只删除本次卸载的组件，最后尝试删除空目录。
for component in $components; do
    dir="$prefix/$component"
    if [ "$component" = rotate-covers ]; then
        dir="$prefix/jellyfin-covers"
    fi
    [ ! -L "$dir" ] || fail "跳过符号链接目录：$dir"
    if [ "$component" = rotate-covers ]; then
        run rm -f "$dir/rotate_covers.py" "$dir/cropping.py" "$dir/facebox.swift" "$dir/facebox" "$dir/config.toml"
        if [ -d "$dir/__pycache__" ] && [ ! -L "$dir/__pycache__" ]; then
            run rm -f "$dir/__pycache__"/cropping.*.pyc
            run rmdir "$dir/__pycache__" 2>/dev/null || :
        fi
    else
        run rm -f "$dir/$component.sh"
    fi
    run rmdir "$dir" 2>/dev/null || :
done
run rmdir "$prefix" 2>/dev/null || echo "安装目录非空或无法删除，已保留：$prefix"
