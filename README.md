<p align="center"><img src="docs/images/banner.svg" alt="agent-infuse：给 Mac 上的 Infuse 补几块短板" width="100%"></p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/platform-macOS-lightgrey.svg" alt="macOS">
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB.svg" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/shell-POSIX%20sh-89e051.svg" alt="POSIX sh">
  <img src="https://img.shields.io/badge/与%20Infuse%20%2F%20Firecore-无关-orange.svg" alt="与 Infuse / Firecore 无关">
  <img src="https://img.shields.io/badge/lang-中文-red.svg" alt="中文">
</p>

<p align="center">
  <a href="README.md">中文</a> · <a href="README.en.md">English</a>
</p>

<p align="center"><b>几个本机小工具，修 Infuse（macOS）日常用起来最烦的几件事。</b><br>
全部在你自己的 Mac 上运行，不联网刮削，不含任何抓取代码。</p>

<table align="center">
  <tr>
    <td align="center"><b>🎚️ music-guard</b><br/><sub>拖进度条不再卡 20 秒</sub></td>
    <td align="center"><b>🚪 keepopen</b><br/><sub>点了红叉也会自己回来</sub></td>
    <td align="center"><b>💬 danmaku_xml</b><br/><sub>任意弹幕 → Infuse 原生弹幕</sub></td>
    <td align="center"><b>🖼️ rotate_covers</b><br/><sub>Jellyfin 封面每晚换，头不被切</sub></td>
  </tr>
</table>

> **声明**：这是个人做的第三方工具，**和 Infuse、Firecore 没有任何关系**，也没有得到它们的认可。Infuse 是 Firecore, LLC 的产品和商标。

---

## 🤔 你是不是也被这些卡住了

- 😫 **刚想拖到精彩处，画面卡住 20 秒。** 鼠标转圈，什么都点不动；可用键盘快进又一点不卡。换片源、关弹幕、换网络都没用。
- 😫 **顺手点了红叉，Infuse 整个退出了。** 第二天新放进网盘的剧没出现在首页，因为它根本没在运行，也就没扫描。
- 😫 **好不容易弄到一份弹幕，Infuse 不认。** 要么格式不对，要么文件名差一个字，要么里面混了个看不见的控制字符，整份都不显示。
- 😫 **弹幕一到名场面就糊成一片。** 一秒二十条，字叠在一起，什么也看不清。
- 😫 **Jellyfin 自动截的封面全是黑屏和转场。** 手动换一张，Infuse 又从正中间裁，人物的头顶没了。
- 😫 **改了文件名，Infuse 还是认成原来那部。** 点了「更新媒体库」也没用。
- 😫 **片子都在 115 和百度网盘里，整理全靠手点。** 新下载的要一集集改名、归到文件夹；想找一个文件，得两个盘各翻一遍。

**这个仓库把每个问题的原因查清楚，能用脚本解决的写成脚本，解决不了的写进[踩坑记录](docs/pitfalls.md)。**

---

## 🧠 30 秒看懂

| 你遇到的 | 原因（查实过的） | 这里的办法 |
|---|---|---|
| 鼠标拖进度条卡约 20 秒 | 松手时 Infuse 同步询问系统「音乐」App 的播放状态；「音乐」被系统悄悄拉起、挂久了不回应，Infuse 主线程就干等 | [`music-guard`](music-guard/music-guard.sh)：Infuse 开着时，每 5 分钟把**闲着的**「音乐」App 关掉 |
| 点红叉 App 就退出，之后不再自动扫描 | Infuse 写死的行为，设置里改不了 | [`keepopen`](keepopen/keepopen.sh)：每天检查一次，没在运行就后台隐藏打开 |
| 弹幕不显示 / 太密 | 文件名、格式、控制字符；来源密度太高 | [`danmaku_xml.py`](danmaku/danmaku_xml.py)：通用 JSON/CSV → B 站 XML，清洗、限密度、点赞标记、校验 |
| Jellyfin 封面黑屏、头被切 | 入库时只截一帧；显示时居中裁切 | [`rotate_covers.py`](jellyfin-covers/rotate_covers.py)：随机截帧挑最好的，macOS Vision 找人脸，按 16:9 裁切保住头 |
| NTFS 移动硬盘 Jellyfin 扫不出来 | 第三方 NTFS 驱动把文件夹报成文件 | [`mirror_tree.py`](ntfs-mirror/mirror_tree.py)：本机建符号链接影子目录 |
| 115 / 百度网盘上的片子要手动整理 | Infuse 只管播放，不帮你搜索、改名、归档 | [网盘经验](docs/cloud-drives.md)：扫码接入两个网盘，让 Claude 搜索、下载、按 Infuse 的规则改名（只有文档，没有代码） |

最快的体验（只装两个最常用的，不需要 Python）：

```bash
git clone https://github.com/hanyi-0918/agent-infuse.git && cd agent-infuse
./install.sh --dry-run     # 先看它会做什么
./install.sh               # 装 music-guard + keepopen（launchd 定时任务）
```

---

## 🏗️ 架构总图

![agent-infuse 架构总览](docs/images/architecture.svg)

几个组件互相独立，按需选装。两个 launchd 任务只调用系统自带命令（`pgrep`、`pmset`、`pkill`、`open`）；两个 Python 工具只用标准库（封面轮换另需 Pillow 和 ffmpeg）。

---

## 🎚️ music-guard：拖进度条不再卡 20 秒

![拖进度条时间线](docs/images/seek-timeline.svg)

**原因**（2026 年 12 月查实，Infuse 8.5 版本）：用鼠标松开进度条的那一刻，Infuse 会**同步**去问系统「音乐」App 现在在不在播放。「音乐」App 经常是被系统在后台悄悄拉起来的，程序坞里看不见，挂了几天后就不怎么回应了。Infuse 在主线程上等这个回答，直到大约 20 秒后超时。键盘快进快退不走这条路，所以不卡。

**自己确认一下**：卡的时候打开「活动监视器」搜「音乐」，退出它，立刻再拖，就不卡了。

**脚本做的事**（每 5 分钟一次，平时完全不出声）：

```text
Infuse 没开？            → 什么都不做
「音乐」没开？           → 什么都不做
「音乐」正在出声？        → 不动（只记一行日志）
否则                     → TERM；3 秒后还在 → KILL；记一行日志
```

**关键细节**：判断「音乐」在不在出声，**不能去问「音乐」本身**——它卡住时你一问也卡。脚本看的是 `pmset -g assertions`：App 真正在出声时，`coreaudiod` 会替它建一条电源断言，写着 `Created for PID: <pid>.`。

```bash
sh music-guard/music-guard.sh --dry-run   # 只说会不会关，不动手
```

可用环境变量：`MG_PLAYER`（默认 `Infuse`）、`MG_TARGET`（默认 `Music`）、`MG_GRACE`（默认 3 秒）。

---

## 🚪 keepopen：点了红叉也会自己回来

macOS 上大多数 App 点红叉只关窗口，**Infuse 点红叉是整个退出**，设置里改不了。退出后它就不会定期扫描媒体库。

`keepopen` 每天早上 06:30 检查一次：没在运行就 `open -g -j` 在后台**隐藏**打开（不抢焦点、不弹窗口）；已经开着就什么都不做。

> 习惯上的配合：想让它从眼前消失，按 **⌘H**，别点红叉。

为什么不更频繁？作者的选择是「一天一次、避开夜里的其它任务」。想改时间，编辑 `launchd/io.github.agent-infuse.keepopen.plist` 里的 `StartCalendarInterval` 后重新 `./install.sh keepopen`。

---

## 💬 danmaku_xml：任意弹幕 → Infuse 原生弹幕

![弹幕效果示意](docs/images/danmaku-demo.svg)

Infuse 8.5.11 起，会读取视频**同目录、同名**的 `.xml` 弹幕文件。这个工具把你手上已有的弹幕数据转成它最稳的格式（B 站 XML），顺便把常见的坑都处理掉。

> 只讲格式和转换。弹幕数据从哪来是你自己的事，**本仓库不含任何抓取代码**。

```bash
# 通用 JSON / JSON Lines / CSV / 弹弹play JSON / 已有的 B 站 XML 都行
python3 danmaku/danmaku_xml.py convert comments.json "剧名 S01E01.xml"

# 视频剪掉了 150 秒片头：弹幕整体提前
python3 danmaku/danmaku_xml.py convert comments.json "剧名 S01E01.xml" --offset -150

# 上传前校验
python3 danmaku/danmaku_xml.py validate "剧名 S01E01.xml"

# Infuse 要的文件名
python3 danmaku/danmaku_xml.py sidecar "/path/to/剧名 S01E01.mkv"
```

| 加工 | 规则 | 为什么 |
|---|---|---|
| 清洗 | 删 `\x00`～`\x1f` 控制字符，转义 `& < >` | 一个非法字符就会让**整份** XML 解析失败，Infuse 丢掉整集弹幕 |
| 限密度 | 每秒最多 5 条滚动 + 顶部、底部各 1 条，留点赞多的 | 名场面一秒十几二十条，会塞满显示区域 |
| 点赞标记 | 点赞**前 5%** 且 ≥10：末尾加 ` 👍N`；**前 1.5%** 且 ≥100：白色改金色 | 用百分位而不是固定数值，不同来源标出来的密度差不多 |
| 平移 | `--offset 秒`，平移后落到 0 秒前的丢掉 | 网盘版本常剪掉片头 |
| 保留 | 原有颜色、顶部 / 底部位置 | |

完整格式说明（`p` 属性 8 个字段、颜色为什么是十进制、常见错误）见 [danmaku/FORMAT.md](danmaku/FORMAT.md)，示例数据在 [danmaku/examples/](danmaku/examples/)。

---

## 🖼️ rotate_covers：Jellyfin 封面每晚换一次，头不被切

![裁切对比](docs/images/crop-demo.svg)

适合**没有官方海报**的媒体库：家庭录像、课程录屏、比赛录像、自己剪的片段。每晚：

1. **库封面**：每个库随机挑视频、试截 4 帧，丢掉太暗的，优先「有一张大小合适的人脸」的那帧，裁成 16:9，正中间写上库名（可关），上传。最近用过的视频几天内不重复。
2. **条目封面**：每部片子试截 3 帧挑最好的，裁成 16:9，同时设为封面（Primary）和背景（Backdrop），3 路并行。
3. **不碰你挑过的**：`keep_libraries`、`keep_items` 里的永远保留。

裁切规则（[`cropping.py`](jellyfin-covers/cropping.py)，纯函数，有测试）：先取能放进原图的最大 16:9 框；把**所有人脸的外接框**水平居中，脸放在框高 38% 处，头顶至少留 0.6 个脸高给头发；脸太大放不下时在「留头发」和「露出嘴」之间折中；没有人脸就从顶部往下裁。

人脸来自 [`facebox.swift`](jellyfin-covers/facebox.swift)：二十几行，调用 macOS 自带的 Vision 框架，**图片不离开本机**。

```bash
cp jellyfin-covers/config.example.toml jellyfin-covers/config.toml   # 改库名、保留列表
export JELLYFIN_API_KEY=...        # 或在配置里写 api_key_file（推荐，chmod 600）
python3 jellyfin-covers/rotate_covers.py --dry-run --preview ./preview --limit 10
open ./preview                     # 看一眼裁得对不对，再去掉 --dry-run
```

---

## 🚀 安装

### 版本要求

| 组件 | 需要 |
|---|---|
| music-guard、keepopen | macOS（作者在较新的 macOS 上用）、Infuse 8.5 版本。只用系统自带命令 |
| danmaku_xml | Python 3.9+，只用标准库，任何系统都能跑 |
| rotate_covers | Python 3.11+（`tomllib`）、[Pillow](https://pypi.org/project/Pillow/)、ffmpeg / ffprobe、本机能访问的 Jellyfin；人脸检测需要 macOS + Xcode 命令行工具（`swiftc`） |
| mirror_tree | Python 3.9+，标准库 |

### 装 launchd 任务

```bash
./install.sh --dry-run                    # 先看清楚每一步
./install.sh                              # 默认：music-guard + keepopen
./install.sh rotate-covers                # 封面轮换要显式点名（需要先配好 config.toml）
PYTHON=~/.local/share/agent-infuse-venv/bin/python ./install.sh rotate-covers   # 用装了 Pillow 的虚拟环境
./install.sh music-guard --prefix ~/opt/agent-infuse
```

安装脚本会：把脚本**复制**到 `~/.local/share/agent-infuse/`（不是链接，删掉仓库也不影响），把 `launchd/` 里的模板填好路径写进 `~/Library/LaunchAgents/`，再 `launchctl bootstrap` 加载。日志在 `~/Library/Logs/agent-infuse/`。

| 任务 | Label | 时间 |
|---|---|---|
| music-guard | `io.github.agent-infuse.music-guard` | 登录后立刻一次，之后每 5 分钟 |
| keepopen | `io.github.agent-infuse.keepopen` | 每天 06:30 |
| rotate-covers | `io.github.agent-infuse.rotate-covers` | 每天 03:40 |

### 检查与卸载

```bash
launchctl print gui/$(id -u)/io.github.agent-infuse.music-guard | head
tail -f ~/Library/Logs/agent-infuse/music-guard.log
./uninstall.sh --dry-run
./uninstall.sh                            # 会先问再删安装目录；日志保留
```

### 密钥放哪

Jellyfin API 密钥**不要**写进 `config.toml`，也不会写进 plist。二选一：

- 环境变量 `JELLYFIN_API_KEY`（手动运行时方便）；
- 一个只有你能读的文件（`chmod 600`），在配置里写 `api_key_file = "~/.config/agent-infuse/jellyfin_api_key"`（launchd 定时任务用这个）。

---

## 🙅 它不做什么

- **不抓取任何东西**。没有爬虫，不调用任何弹幕或影视资料平台的接口，没有 cookie 处理。弹幕工具只做格式转换；唯一的网络请求是 rotate_covers 访问你自己的 Jellyfin。
- **不带网盘代码**。115 和百度网盘的接入只写成了[经验文档](docs/cloud-drives.md)，用的是第三方开源工具，登录凭据留在你自己的机器上。
- **不改 Infuse 的任何文件**。不读写它的数据库和偏好设置，不注入、不破解。music-guard 关的是「音乐」App，keepopen 只是 `open`。
- **不联网刮削**。封面来自你自己视频的截帧，人脸检测在本机。
- **不动你的源文件**。影子目录只建符号链接；封面上传到 Jellyfin，视频文件一个字节都不改。
- **不碰你挑过的封面**。写进保留列表的永远不换。
- **不比较「谁更好」**。这里没有和其它播放器或工具的对比，因为作者没有做过带日期的对照实测。

---

## ⚠️ 已知限制与未验证

**只在作者的一台机器上用过**：一台较新的 Mac，Infuse 8.5 版本，Jellyfin 装在同一台机器上。别的组合没测过。

- **music-guard 是绕开，不是修复**。卡顿是 Infuse 自己的行为；如果你**正在**用「音乐」听歌，同时用鼠标拖 Infuse 的进度条，仍然可能卡。Infuse 以后改了这个行为，脚本就没用了（但也无害）。
- music-guard 靠 `pmset` 断言判断「音乐」在不在出声。苹果改了 `coreaudiod` 的断言格式，判断就会失效——失效的方向是「以为没在出声」，**可能把正在放歌的「音乐」关掉**。升级系统后建议用 `--dry-run` 对着正在放歌的「音乐」试一次。
- keepopen 默认一天只检查一次，所以白天点了红叉，要到第二天早上才回来。
- 弹幕的显示样式（区域、字号、速度、屏蔽词）是 Infuse 的设置，不在文件里，这个工具管不了。README 里的弹幕图是**示意图**，不是 Infuse 截图。
- 点赞标记的阈值（5%、1.5%）是作者按自己的观感定的，没有做过用户研究。
- rotate_covers 只处理 Jellyfin 能直接读到路径的视频（服务器和脚本在同一台机器）。远程 Jellyfin 需要你自己把路径映射过来。
- rotate_covers 每晚换封面，Jellyfin 的图片缓存会变大；脚本**不会**替你清理缓存目录。
- 人脸检测只在 macOS 上有；其它系统设 `faces.enabled = false`，退化为「挑亮度合适的一帧、从顶部裁」。
- Vision 偶尔会把非人脸（海报上的脸、玩偶）当成人脸，也会漏掉侧脸和背影。截 3～4 帧挑最好的能缓解，不能根除。
- 「继续观看」被合并的问题（见[踩坑记录](docs/pitfalls.md#4-继续观看把不想要的来源也合并进来2026-11-24-查实11-25-更正)）**没有解决**，只有绕开的办法。

---

## ☁️ 让 Claude 管 115 和百度网盘

作者的片子放在 115 和百度网盘里，由 Infuse 直接播放。搜索、改名、归档、下回本机这些事，交给终端里的 Claude 做。[docs/cloud-drives.md](docs/cloud-drives.md) 写了整套做法：

- **怎么接上**：两个盘都用手机扫码登录。115 要选一个平时不用的登录端，不然会把你浏览器或手机上的 115 挤下线。
- **怎么让 Claude 用**：包装成 `search` / `ls` / `get` 三个小命令，写成一个 skill。读、搜、下载直接做；删除、移动、改名先问。
- **为 Infuse 整理**：中外剧集怎么命名才不被认错、115 改不了扩展名、批量移动是异步的。
- **Infuse 扫网盘**：为什么一扫就是半小时，为什么扫到一半会白扫。
- **一次带日期的上传实测**：同一个 1.19 GB 文件，115 和百度的上传速度。

本仓库不含网盘代码。文档里用到的是第三方开源工具（p115client、BaiduPCS-Go），走的是网页接口，有封号风险。

---

## 📚 踩坑记录

[docs/pitfalls.md](docs/pitfalls.md) 是这个仓库最值得看的部分：每一条都是真实遇到、查到原因的。

| # | 坑 | 结论 |
|---|---|---|
| 1 | 拖进度条卡 20 秒 | 「音乐」App 不回应；关掉闲着的「音乐」 |
| 2 | 点红叉整个退出 | 写死的；⌘H + keepopen |
| 3 | 改名后还是认错 | 右键 →「更新元数据」，光「更新媒体库」不够 |
| 4 | 「继续观看」合并了不想要的来源 | Infuse 和 Jellyfin 两边都记进度；没有按来源排除的设置 |
| 5 | NTFS 移动硬盘扫不出来 | 驱动把文件夹报成文件；符号链接影子目录 |
| 6 | Jellyfin 封面黑屏、头被切 | 随机截帧 + 人脸感知裁切 |
| 7 | 弹幕不显示 / 太密 / 替换不生效 | 同名、控制字符、限密度、重新选来源 |

更多问答（怎么确认在工作、正在听歌会不会被关、能不能在 Linux 上用……）见 [docs/FAQ.md](docs/FAQ.md)。

---

## 📁 项目结构

```text
agent-infuse/
├── music-guard/music-guard.sh      # 关掉闲着的「音乐」App
├── keepopen/keepopen.sh            # Infuse 没在跑就后台打开
├── danmaku/
│   ├── danmaku_xml.py              # 通用弹幕 → B 站 XML（标准库）
│   ├── FORMAT.md                   # 格式说明
│   └── examples/                   # 示例 JSON / CSV / XML（虚构数据）
├── jellyfin-covers/
│   ├── rotate_covers.py            # 每晚换封面
│   ├── cropping.py                 # 裁切几何（纯函数）
│   ├── facebox.swift               # macOS Vision 人脸检测
│   └── config.example.toml
├── ntfs-mirror/mirror_tree.py      # 符号链接影子目录
├── launchd/                        # 三个 plist 模板
├── install.sh / uninstall.sh
├── tests/                          # pytest：裁切、弹幕、影子目录、脚本语法
└── docs/
    ├── pitfalls.md                 # 踩坑记录
    ├── cloud-drives.md             # 让 Claude 管 115 / 百度网盘的经验
    ├── FAQ.md
    ├── make_figures.py             # 用真实代码重新生成示意图
    └── images/
```

### 测试

```bash
make test        # python3 -m pytest -q（不联网、不需要 Pillow、不需要 macOS）
make lint        # sh -n、plutil -lint、py_compile
```

---

## 🤖 这个仓库是怎么做出来的

这些工具最早是作者让 AI Agent（Claude Code）帮忙维护家用影视库时，一个问题一个问题查出来的：先复现、再看日志和进程、确认原因，最后才写脚本。原始版本绑死在作者自己的机器上，这个仓库是**从零重写的通用版**，没有直接拷贝原来的文件。

整理成开源仓库时用了多个模型分工，由 Claude 主导、最后逐个文件检查：

| 部分 | 谁做的 |
|---|---|
| 四个工具的代码、踩坑记录、格式说明、中文 README、示意图脚本 | Claude |
| 架构总图、顶部大图（SVG） | Gemini |
| 安装 / 卸载脚本、launchd 模板、测试、LICENSE | Codex |
| FAQ、英文 README 初稿、第二遍个人信息检查 | DeepSeek |

---

## 🙏 致谢与许可

- [Infuse](https://firecore.com/infuse)（Firecore）：本仓库围绕它的使用体验而写。**与 Infuse / Firecore 无关**，Infuse 是 Firecore, LLC 的商标。
- [Jellyfin](https://jellyfin.org/)（GPL-2.0）：本仓库只通过它公开的 HTTP API 交互，不包含它的代码。
- [FFmpeg](https://ffmpeg.org/)：截帧。只调用命令行，不包含它的代码。
- Apple Vision 框架：本机人脸检测。
- 弹幕 XML 格式来自 bilibili 的公开格式；弹弹play JSON 格式来自 [弹弹play](https://www.dandanplay.com/) 的公开格式。本仓库与这两家都没有关系。
- [Pillow](https://python-pillow.org/)（MIT-CMU）：图片处理。

**许可**：[MIT](LICENSE)。
