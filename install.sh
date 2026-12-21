#!/bin/bash
set -eu

fail() { printf '错误：%s\n' "$*" >&2; exit 1; }
[ "$(uname -s)" = Darwin ] || fail '此脚本仅适用于 macOS。'
root=$(cd "$(dirname "$0")" && pwd -P)
prefix="$HOME/.local/share/agent-infuse"
logs="$HOME/Library/Logs/agent-infuse"
agents="$HOME/Library/LaunchAgents"
domain="gui/$(id -u)"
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
        --dry-run) dry=1 ;;
        *) fail "用法：$0 [music-guard] [keepopen] [rotate-covers] [--prefix DIR] [--dry-run]" ;;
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

# 用 PYTHON=/某个虚拟环境/bin/python ./install.sh rotate-covers 指定解释器（推荐虚拟环境）
python=${PYTHON:-python3}
covers="$prefix/jellyfin-covers"
config="$covers/config.toml"
check_covers() {
    if [ "$dry" = 1 ]; then
        echo '演练：检查 Python 3.11 以上版本、隔离模式下的 Pillow 和 ffmpeg。'
    else
        python=$(command -v "$python") || fail '找不到 Python；需要 3.11 或更高版本。'
        case "$python" in /*) ;; *) python="$PWD/$python" ;; esac
        "$python" -I -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
            fail '需要 Python 3.11 或更高版本。'
        "$python" -I -c 'import PIL' 2>/dev/null ||
            fail "$python 里没有 Pillow。定时任务用 python -I 运行，会忽略 pip --user 装的包，请用虚拟环境：
  python3 -m venv ~/.local/share/agent-infuse-venv
  ~/.local/share/agent-infuse-venv/bin/pip install Pillow
  PYTHON=~/.local/share/agent-infuse-venv/bin/python ./install.sh rotate-covers"
        command -v ffmpeg >/dev/null || [ -x /opt/homebrew/bin/ffmpeg ] ||
            fail '在 PATH 和 /opt/homebrew/bin 中找不到 ffmpeg。'
    fi
    if [ ! -f "$config" ]; then
        run mkdir -p "$covers"
        run cp "$root/jellyfin-covers/config.example.toml" "$config"
        echo "请先编辑 ${config}，设置 api_key_file 后重新运行。首次生成配置时不加载任务。"
        [ "$dry" = 1 ] || exit 1
        echo '演练：配置完成后将继续以下步骤。'
    fi
}

# 先转义 XML 文本，再转义 sed 替换串中的特殊字符。
replacement() {
    printf '%s\n' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g' -e 's/[\\&|]/\\&/g'
}

case " $components " in *" rotate-covers "*) check_covers ;; esac
run mkdir -p "$prefix" "$logs" "$agents"
for component in $components; do
    if [ "$component" = rotate-covers ]; then
        run mkdir -p "$covers"
        for file in rotate_covers.py cropping.py facebox.swift; do
            run cp "$root/jellyfin-covers/$file" "$covers/$file"
        done
        run chmod +x "$covers/rotate_covers.py"
        if command -v swiftc >/dev/null; then
            run swiftc -O "$covers/facebox.swift" -o "$covers/facebox"
        else
            echo '未找到 swiftc，若没有已编译的 facebox，请在配置中关闭人脸检测。'
        fi
    else
        script="$component/$component.sh"
        run mkdir -p "$prefix/$component"
        run cp "$root/$script" "$prefix/$script"
        run chmod +x "$prefix/$script"
    fi

    label="io.github.agent-infuse.$component"
    template="$root/launchd/$label.plist"
    plist="$agents/$label.plist"
    if [ "$dry" = 1 ]; then
        echo "演练：用 sed 填写 ${template}，写入并校验 $plist"
    else
        temp=$(mktemp "$agents/$label.XXXXXX")
        trap 'rm -f "$temp"' EXIT
        sed -e "s|@PREFIX@|$(replacement "$prefix")|g" \
            -e "s|@LOGDIR@|$(replacement "$logs")|g" \
            -e "s|@PYTHON@|$(replacement "$python")|g" "$template" > "$temp"
        plutil -lint "$temp" >/dev/null || fail "模板生成失败：$template"
        mv -f "$temp" "$plist"
        trap - EXIT
    fi
    run launchctl bootout "$domain/$label" 2>/dev/null || :
    run launchctl bootstrap "$domain" "$plist"
done

for component in $components; do
    printf '%s 查看日志：tail -f "%s"\n' "$component" "$logs/$component.log"
    printf '%s 卸载："%s" %s --prefix "%s"\n' "$component" "$root/uninstall.sh" "$component" "$prefix"
done
