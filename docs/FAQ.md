# 常见问题（FAQ）

> 本仓库是个人做的第三方工具，**和 Infuse、Firecore 没有任何关系**，也没有得到它们的认可。Infuse 是 Firecore, LLC 的产品和商标。

## 安装与运行

### 装了之后怎么确认 music-guard 在工作？

用 `launchctl` 查看任务状态：

```bash
launchctl print gui/$(id -u)/io.github.agent-infuse.music-guard | head
tail -f ~/Library/Logs/agent-infuse/music-guard.log
```

任务安排是「登录后立刻跑一次，之后每 5 分钟一次」。平时完全不出声：Infuse 没开、「音乐」没开、或「音乐」正在出声时它什么都不动（后者只记一行日志）。如果 `launchctl print` 看不到这个 Label，多半是没装成功，重新跑一次 `./install.sh`。

### 能在 Linux 上用吗？

要看具体组件：

- **music-guard、keepopen**：不行。它们是 macOS 的 launchd 定时任务，只用系统自带命令（作者在较新的 macOS 上用）。
- **danmaku_xml**：可以。Python 3.9+，只用标准库，任何系统都能跑。
- **mirror_tree**：可以。Python 3.9+，标准库。
- **rotate_covers**：部分可以。Python 3.11+（`tomllib`）、Pillow、ffmpeg/ffprobe、本机能访问的 Jellyfin；但人脸检测只在 macOS 上有，其它系统需设 `faces.enabled = false`，退化为「挑亮度合适的一帧、从顶部裁」。

### 装完可以删掉 git 仓库吗？怎么卸载？

可以删。安装脚本是把脚本**复制**到 `~/.local/share/agent-infuse/`（不是链接），删掉仓库不影响已装的任务。卸载用：

```bash
./uninstall.sh --dry-run   # 先看它会做什么
./uninstall.sh             # 会先问再删安装目录；日志保留
```

### 装 rotate-covers 时提示「没有 Pillow」，可我明明 pip install 过？

定时任务用 `python -I` 运行（隔离模式，不读当前目录和环境变量里的模块），这种模式会**忽略** `pip install --user` 装到用户目录的包。用一个虚拟环境：

```bash
python3 -m venv ~/.local/share/agent-infuse-venv
~/.local/share/agent-infuse-venv/bin/pip install Pillow
PYTHON=~/.local/share/agent-infuse-venv/bin/python ./install.sh rotate-covers
```

## music-guard

### 我正在用音乐 App 听歌，会被关掉吗？

正常不会。脚本判断「音乐」在不在出声，**不是**去问「音乐」本身，而是看 `pmset -g assertions`：App 真正出声时，`coreaudiod` 会替它建一条电源断言，写着 `Created for PID: <pid>.`。有这条就放过，只记一行日志。

不过要注意：这个判断依赖苹果的断言格式，苹果以后改了 `coreaudiod` 的格式，判断就会失效，失效方向是「以为没在出声」——**可能把正在放歌的「音乐」关掉**。README 建议升级系统后用 `--dry-run` 对着正在放歌的「音乐」试一次。

### 为什么不直接修复 Infuse，而是去关「音乐」？

因为卡顿是 Infuse 自己的行为，脚本只是绕开，不是修复。它不改 Infuse 的任何文件。副作用是：如果**正在**用「音乐」听歌，同时用鼠标拖 Infuse 的进度条，仍然可能卡；如果 Infuse 以后改了这个行为，脚本就没用了（但也无害）。

## keepopen

### 我白天点了红叉，为什么它不马上回来？

keepopen 默认**每天只检查一次**，在早上 06:30。所以白天点了红叉，要到第二天早上才回来。这是作者的选择——「一天一次、避开夜里的其它任务」。习惯上的配合是：想让它从眼前消失，按 **⌘H**（隐藏），别点红叉。

### 能不能改得更频繁？它打开 Infuse 会抢焦点、弹窗口吗？

可以。编辑 `launchd/io.github.agent-infuse.keepopen.plist`，然后重新 `./install.sh keepopen`：

- 一天几个固定时间：把 `StartCalendarInterval` 从一个字典改成**字典数组**，每个字典一个 `Hour` / `Minute`（这是 launchd 的标准写法，见 `man launchd.plist`）。
- 每隔一段时间：删掉 `StartCalendarInterval`，换成 `StartInterval`（秒），比如 `1800` 是每半小时。

作者自己用一天一次，是为了避开夜里的其它任务；改频繁一点没有副作用，脚本发现 Infuse 已经开着就什么都不做。至于打开方式：它是 `open -g -j` 在后台**隐藏**打开，不抢焦点、不弹窗口；已经开着就什么都不做。

## 弹幕

### 弹幕时间整体差几秒怎么办？

网盘上的版本常常剪掉了片头，导致弹幕整体偏后。用 `--offset` 整体平移，例如提前 150 秒：

```bash
python3 danmaku/danmaku_xml.py convert comments.json "剧名 S01E01.xml" --offset -150
```

平移后落到 0 秒之前的弹幕会被丢掉。

### 放了 XML，Infuse 为什么不显示？

常见有三个原因：

- **文件名不对**：Infuse 只找和视频**同目录、同名**、扩展名为 `.xml` 的文件（`剧名 S01E01.mkv` ↔ `剧名 S01E01.xml`）。用 `danmaku_xml.py sidecar <视频>` 会打印它要的名字。
- **整份都没显示**：原文里混了 `\x00`、`\x08` 这类控制字符，XML 解析失败，Infuse 会丢掉整个文件。转换时会清洗，上传前用 `danmaku_xml.py validate` 或 `xmllint --noout` 查一遍。
- **太密，字叠成一片**：来源密度太高（名场面一秒十几二十条）。转换时会限密度（默认每秒滚动 5 条、顶部底部各 1 条，留点赞多的）。

另外，弹幕的显示样式（区域、字号、速度、密度、屏蔽词）是 Infuse 自己的设置，不在 XML 文件里，这个工具管不了。

### 替换了 XML，播放的还是旧弹幕？

在播放器 ⚙️ → 弹幕里**重新选一次那个 XML 来源**，或者重新打开视频。

## 封面轮换

### rotate_covers 会不会覆盖我手动换的封面？

会，除非你把它写进保留列表。它**每晚**换封面，手动挑的封面只保留到当晚。想一直保留的，写进配置的 `keep_libraries` / `keep_items`，这些永远不换。

### 人脸检测在哪做？图片会上传吗？

在本机做，图片**不离开本机**。人脸检测来自 `facebox.swift`（二十几行），调用 macOS 自带的 Vision 框架。注意两点：Vision 偶尔会把非人脸（海报上的脸、玩偶）当成人脸，也会漏掉侧脸和背影；截 3～4 帧挑最好的能缓解，不能根除。

### 远程 Jellyfin 能用吗？

rotate_covers 只处理 Jellyfin **能直接读到路径**的视频（即服务器和脚本在同一台机器）。远程 Jellyfin 需要你自己把路径映射过来。

## 安全与隐私

### 为什么不直接修改 Infuse 的设置文件？

这个仓库明确不做这件事：**不读写 Infuse 的数据库和偏好设置，不注入、不破解**。music-guard 关的是「音乐」App，keepopen 只是 `open`。

理由很简单：Infuse 的数据库和偏好设置是它的私有格式，存在 App 的沙盒容器里，没有公开文档。App 运行时去改，可能把数据写坏；App 一升级，格式可能就变了。卡顿和「点红叉退出」都能在 Infuse **外面**绕开，就没必要冒这个险。作者查问题时只把数据库**复制一份**出来读，从不改原文件。

### 会联网抓弹幕或刮削海报吗？

不会。**不抓取任何东西**：没有爬虫，不调用任何弹幕或影视资料平台的接口，没有 cookie 处理，弹幕工具只做格式转换（唯一的网络请求是 rotate_covers 访问你自己的 Jellyfin）；弹幕数据从哪来是你自己的事，本仓库不含任何抓取代码。**不联网刮削**：封面来自你自己视频的截帧，人脸检测在本机。

### Jellyfin API 密钥放哪比较安全？

密钥**不要**写进 `config.toml`，也不会写进 plist。二选一：

- 环境变量 `JELLYFIN_API_KEY`（手动运行时方便）；
- 一个只有你能读的文件（`chmod 600`），在配置里写 `api_key_file = "~/.config/agent-infuse/jellyfin_api_key"`（launchd 定时任务用这个）。

### 仓库里有网盘的代码吗？我的 115 / 百度登录安全吗？

没有。115 和百度网盘的接入只写成了经验文档 [cloud-drives.md](cloud-drives.md)，用的是第三方开源工具（p115client、BaiduPCS-Go），要你自己装、自己扫码登录。登录凭据只存在你自己机器上一个权限为 `600` 的文件里，不经过本仓库的任何代码。这些工具走的是网盘的网页接口，不是官方开放平台，有被限速、封号的风险，请求频率要放低。
