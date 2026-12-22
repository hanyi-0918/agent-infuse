<p align="center"><img src="docs/images/banner.svg" alt="agent-infuse: filling a few gaps for Infuse on Mac" width="100%"></p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/platform-macOS-lightgrey.svg" alt="macOS">
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB.svg" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/shell-POSIX%20sh-89e051.svg" alt="POSIX sh">
  <img src="https://img.shields.io/badge/unofficial-not%20affiliated%20with%20Infuse%20%2F%20Firecore-orange.svg" alt="unofficial — not affiliated with Infuse / Firecore">
  <img src="https://img.shields.io/badge/lang-English-red.svg" alt="English">
</p>

<p align="center">
  <a href="README.md">中文</a> · <a href="README.en.md">English</a>
</p>

<p align="center"><b>A few local utilities that fix the most annoying day-to-day things about Infuse (macOS).</b><br>
Everything runs on your own Mac — no online scraping, and no fetching code at all.</p>

<table align="center">
  <tr>
    <td align="center"><b>🎚️ music-guard</b><br/><sub>No more 20-second freeze when scrubbing</sub></td>
    <td align="center"><b>🚪 keepopen</b><br/><sub>Comes back even after you click the red X</sub></td>
    <td align="center"><b>💬 danmaku_xml</b><br/><sub>Any danmaku → Infuse native danmaku</sub></td>
    <td align="center"><b>🖼️ rotate_covers</b><br/><sub>Jellyfin covers rotate nightly, heads don't get cropped</sub></td>
  </tr>
</table>

> **Disclaimer**: this is a personal, third-party tool with **no relationship to Infuse or Firecore**, and it is not endorsed by them. Infuse is a product and trademark of Firecore, LLC.

---

## 🤔 Do these get you stuck too

- 😫 **You want to scrub to the good part and the picture freezes for 20 seconds.** The cursor spins and nothing is clickable; yet keyboard seek is perfectly smooth. Switching sources, disabling danmaku (bullet comments), changing networks — none of it helps.
- 😫 **You casually click the red X and Infuse quits entirely.** The next day, the shows you put in your cloud drive don't show up on the home screen, because it wasn't running and never scanned.
- 😫 **You finally got a danmaku file, and Infuse won't accept it.** Wrong format, or the filename is off by one character, or there's an invisible control character mixed in — and the whole thing won't display.
- 😫 **Danmaku turns into mush at the best moments.** Twenty comments a second, text stacked on top of each other, nothing legible.
- 😫 **Jellyfin's auto-generated covers are all black screens and transition frames.** Pick one manually and Infuse crops from the exact center — the person's head is gone.
- 😫 **You rename the file and Infuse still identifies it as the old title.** Clicking "Update Media Library" doesn't help.
- 😫 **Your videos live on 115 and Baidu Netdisk, and organizing them is all manual clicking.** Every new download needs renaming episode by episode and filing; finding one file means digging through both drives.

**This repo traces each problem to its root cause, turns the ones solvable by script into scripts, and writes the rest into the [pitfalls log](docs/pitfalls.md) (Chinese).**

---

## 🧠 Understand in 30 seconds

| You hit | Cause (verified) | What this does |
|---|---|---|
| Dragging the seek bar freezes for ~20 s | On release, Infuse synchronously asks the system "Music" app for its playback state; "Music" gets quietly launched by the system in the background, and after sitting idle for days it stops responding, so Infuse's main thread just waits | [`music-guard`](music-guard/music-guard.sh): while Infuse is running, every 5 minutes close the **idle** "Music" app |
| Clicking the red X quits the app, and it stops auto-scanning | Hard-coded Infuse behavior; no setting to change it | [`keepopen`](keepopen/keepopen.sh): check once a day; if not running, open it hidden in the background |
| Danmaku won't show / too dense | Filename, format, control characters; source density too high | [`danmaku_xml.py`](danmaku/danmaku_xml.py): generic JSON/CSV → bilibili XML, with cleaning, density capping, like markers, and validation |
| Jellyfin covers black, heads cropped | Only one frame grabbed at import; center-crop on display | [`rotate_covers.py`](jellyfin-covers/rotate_covers.py): grab random frames and pick the best, find faces with macOS Vision, crop to 16:9 keeping the head |
| Jellyfin can't see an NTFS external drive | Third-party NTFS driver reports folders as files | [`mirror_tree.py`](ntfs-mirror/mirror_tree.py): build a symlink shadow directory on the local machine |
| Videos on 115 / Baidu Netdisk need manual organizing | Infuse only plays; it doesn't search, rename or file things for you | [Cloud-drive notes](docs/cloud-drives.md) (Chinese): QR-login both drives and let Claude search, download and rename to Infuse's rules (docs only, no code) |

The quickest way to try it (installs just the two most-used tools, no Python needed):

```bash
git clone https://github.com/hanyi-0918/agent-infuse.git && cd agent-infuse
./install.sh --dry-run     # see what it will do first
./install.sh               # install music-guard + keepopen (launchd scheduled jobs)
```

---

## 🏗️ Architecture overview

![agent-infuse architecture overview](docs/images/architecture.svg)

The components are independent of each other; install only what you need. The two launchd jobs call only built-in system commands (`pgrep`, `pmset`, `pkill`, `open`); the two Python tools use only the standard library (cover rotation additionally needs Pillow and ffmpeg).

---

## 🎚️ music-guard: no more 20-second freeze when scrubbing

![Seek timeline](docs/images/seek-timeline.svg)

**Cause** (verified December 2026, Infuse 8.5): the moment you release the seek bar with the mouse, Infuse **synchronously** asks the system "Music" app whether it's currently playing. The "Music" app is often launched quietly in the background by the system — invisible in the Dock — and after hanging around for a few days it stops responding. Infuse waits for this answer on its main thread until it times out after about 20 seconds. Keyboard seek (forward/back) doesn't take this path, so it doesn't freeze.

**Confirm it yourself**: when it freezes, open Activity Monitor, search for "Music", quit it, and scrub again right away — no more freeze.

**What the script does** (every 5 minutes, completely silent normally):

```text
Infuse not running?      → do nothing
"Music" not running?     → do nothing
"Music" playing audio?   → leave it alone (log one line)
otherwise                → TERM; still there after 3 s → KILL; log one line
```

**Key detail**: to tell whether "Music" is playing audio, you **must not ask "Music" itself** — when it's stuck, asking it hangs you too. The script looks at `pmset -g assertions`: when an app is actually playing audio, `coreaudiod` creates a power assertion on its behalf that says `Created for PID: <pid>.`

```bash
sh music-guard/music-guard.sh --dry-run   # only says whether it would close it, takes no action
```

Available environment variables: `MG_PLAYER` (default `Infuse`), `MG_TARGET` (default `Music`), `MG_GRACE` (default 3 seconds).

---

## 🚪 keepopen: comes back even after you click the red X

On macOS, clicking the red X on most apps only closes the window — **for Infuse it quits the entire app**, and there's no setting to change it. Once quit, it stops scanning your library on schedule.

`keepopen` checks once a day at 06:30: if not running, it uses `open -g -j` to open Infuse **hidden** in the background (no focus stealing, no window popping up); if already running, it does nothing.

> Pairing with a habit: to make it disappear from sight, press **⌘H** — don't click the red X.

Why not more often? The author chose "once a day, avoiding other overnight tasks". To change the time, edit `StartCalendarInterval` in `launchd/io.github.agent-infuse.keepopen.plist` and re-run `./install.sh keepopen`.

---

## 💬 danmaku_xml: any danmaku → Infuse native danmaku

![Danmaku effect (illustration)](docs/images/danmaku-demo.svg)

Since Infuse 8.5.11, Infuse reads an `.xml` danmaku file with the **same name in the same directory** as the video. This tool converts the danmaku data you already have into the format it handles most reliably (bilibili XML), and cleans up the common pitfalls along the way.

> Only format and conversion. Where your danmaku data comes from is your business — **this repo contains no fetching code**.

```bash
# Generic JSON / JSON Lines / CSV / dandanplay JSON / existing bilibili XML all work
python3 danmaku/danmaku_xml.py convert comments.json "Show S01E01.xml"

# Video had a 150-second intro cut: shift all danmaku earlier
python3 danmaku/danmaku_xml.py convert comments.json "Show S01E01.xml" --offset -150

# Validate before uploading
python3 danmaku/danmaku_xml.py validate "Show S01E01.xml"

# The filename Infuse expects
python3 danmaku/danmaku_xml.py sidecar "/path/to/Show S01E01.mkv"
```

| Operation | Rule | Why |
|---|---|---|
| Cleaning | Remove `\x00`–`\x1f` control characters, escape `& < >` | One illegal character makes the **entire** XML fail to parse, and Infuse drops the whole episode's danmaku |
| Density cap | At most 5 scrolling per second, plus 1 top and 1 bottom, keeping the most-liked | A big scene can hit ten to twenty a second, filling the display area |
| Like marker | Top **5%** likes and ≥10: append ` 👍N`; top **1.5%** and ≥100: white → gold | Percentiles instead of fixed values keep the marked density similar across sources |
| Offset | `--offset <seconds>`; entries shifted before 0 s are dropped | Cloud-drive versions often have the intro cut |
| Preserve | Original color, top/bottom position | |

For the full format spec (the 8 fields of the `p` attribute, why colors are decimal, common mistakes), see [danmaku/FORMAT.md](danmaku/FORMAT.md) (Chinese); sample data is in [danmaku/examples/](danmaku/examples/).

---

## 🖼️ rotate_covers: Jellyfin covers rotate once a night, heads don't get cropped

![Cropping comparison](docs/images/crop-demo.svg)

For libraries with **no official posters**: home videos, lecture recordings, match recordings, clips you cut yourself. Each night:

1. **Library cover**: for each library, pick a random video and grab 4 candidate frames, drop ones that are too dark, prefer the frame with "a suitably-sized face", crop to 16:9, write the library name in the center (can be turned off), upload. Videos used recently aren't repeated for a few days.
2. **Item cover**: grab 3 candidate frames per title and pick the best, crop to 16:9, set it as both the cover (Primary) and background (Backdrop), 3-way parallel.
3. **Never touches your picks**: everything in `keep_libraries` and `keep_items` is preserved forever.

Cropping rules ([`cropping.py`](jellyfin-covers/cropping.py), pure functions with tests): first take the largest 16:9 box that fits in the source; horizontally center the **bounding box of all faces**, place the face at 38% of the box height, leave at least 0.6 face-heights above the head for hair; if the face is too big to fit, compromise between "keeping the hair" and "showing the mouth"; with no face, crop from the top down.

Faces come from [`facebox.swift`](jellyfin-covers/facebox.swift): twenty-odd lines calling the Vision framework built into macOS — **images never leave your machine**.

```bash
cp jellyfin-covers/config.example.toml jellyfin-covers/config.toml   # edit library names, keep lists
export JELLYFIN_API_KEY=...        # or put api_key_file in the config (recommended, chmod 600)
python3 jellyfin-covers/rotate_covers.py --dry-run --preview ./preview --limit 10
open ./preview                     # check the crops look right, then drop --dry-run
```

---

## 🚀 Installation

### Requirements

| Component | Needs |
|---|---|
| music-guard, keepopen | macOS (author runs a recent macOS), Infuse 8.5. Built-in commands only |
| danmaku_xml | Python 3.9+, standard library only, runs on any system |
| rotate_covers | Python 3.11+ (`tomllib`), [Pillow](https://pypi.org/project/Pillow/), ffmpeg / ffprobe, a Jellyfin reachable from this machine; face detection needs macOS + Xcode command line tools (`swiftc`) |
| mirror_tree | Python 3.9+, standard library |

### Install the launchd jobs

```bash
./install.sh --dry-run                    # look at each step first
./install.sh                              # default: music-guard + keepopen
./install.sh rotate-covers                # cover rotation must be named explicitly (needs config.toml set up first)
PYTHON=~/.local/share/agent-infuse-venv/bin/python ./install.sh rotate-covers   # use a virtualenv that has Pillow
./install.sh music-guard --prefix ~/opt/agent-infuse
```

The install script: **copies** the scripts to `~/.local/share/agent-infuse/` (not symlinks — deleting the repo has no effect), fills in the paths in the `launchd/` templates and writes them into `~/Library/LaunchAgents/`, then loads them with `launchctl bootstrap`. Logs go to `~/Library/Logs/agent-infuse/`.

| Job | Label | Schedule |
|---|---|---|
| music-guard | `io.github.agent-infuse.music-guard` | once right after login, then every 5 minutes |
| keepopen | `io.github.agent-infuse.keepopen` | daily 06:30 |
| rotate-covers | `io.github.agent-infuse.rotate-covers` | daily 03:40 |

### Check and uninstall

```bash
launchctl print gui/$(id -u)/io.github.agent-infuse.music-guard | head
tail -f ~/Library/Logs/agent-infuse/music-guard.log
./uninstall.sh --dry-run
./uninstall.sh                            # asks before deleting the install dir; logs are kept
```

### Where to put the key

The Jellyfin API key should **not** go into `config.toml`, and it never goes into a plist. Pick one:

- environment variable `JELLYFIN_API_KEY` (handy for manual runs);
- a file only you can read (`chmod 600`), referenced in the config as `api_key_file = "~/.config/agent-infuse/jellyfin_api_key"` (used by the launchd scheduled job).

---

## 🙅 What it doesn't do

- **Fetches nothing.** No scrapers, no calls to any danmaku or movie-metadata platform API, no cookie handling. The danmaku tool only does format conversion; the only network request is rotate_covers talking to your own Jellyfin.
- **No cloud-drive code.** Connecting 115 and Baidu Netdisk is written up only as [notes](docs/cloud-drives.md) (Chinese). They use third-party open-source tools, and the login credentials stay on your own machine.
- **Changes none of Infuse's files.** Doesn't read or write its database or preferences, no injection, no cracking. music-guard closes the "Music" app; keepopen just runs `open`.
- **No online scraping.** Covers come from frames of your own videos, and face detection runs locally.
- **Doesn't touch your source files.** The shadow directory only creates symlinks; covers are uploaded to Jellyfin, and video files are not changed by a single byte.
- **Doesn't touch the covers you picked.** Anything in the keep lists is never replaced.
- **Doesn't compare "which is better".** There are no comparisons with other players or tools, because the author hasn't done dated, controlled measurements.

---

## ⚠️ Known limitations and untested cases

**Only used on the author's single machine**: a recent Mac, Infuse 8.5, Jellyfin on the same machine. No other combination has been tested.

- **music-guard is a workaround, not a fix.** The freeze is Infuse's own behavior; if you're **currently** listening to music in "Music" while dragging Infuse's seek bar with the mouse, it can still freeze. If Infuse changes this behavior later, the script becomes useless (but also harmless).
- music-guard relies on `pmset` assertions to tell whether "Music" is playing audio. If Apple changes the `coreaudiod` assertion format, the detection fails — and it fails toward "thinks it's not playing", which **could close "Music" while it's playing a song**. After a system upgrade, try `--dry-run` against a playing "Music".
- keepopen checks only once a day by default, so if you click the red X during the day it won't come back until the next morning.
- Danmaku display style (area, font size, speed, filter words) is an Infuse setting, not part of the file — this tool can't control it. The danmaku image in this README is an **illustration**, not an Infuse screenshot.
- The like-marker thresholds (5%, 1.5%) are set by the author's own taste, with no user research behind them.
- rotate_covers only handles videos whose paths Jellyfin can read directly (server and script on the same machine). For a remote Jellyfin you need to map the paths yourself.
- rotate_covers changes covers nightly, so Jellyfin's image cache grows; the script will **not** clean the cache directory for you.
- Face detection is macOS-only; on other systems set `faces.enabled = false`, and it degrades to "pick a frame with suitable brightness and crop from the top".
- Vision occasionally mistakes non-faces (faces on posters, dolls) for faces, and misses profiles and backs. Grabbing 3–4 frames and picking the best mitigates this but doesn't eliminate it.
- The "Continue Watching" merging problem (see [pitfalls log](docs/pitfalls.md#4-继续观看把不想要的来源也合并进来2026-11-24-查实11-25-更正) (Chinese)) is **not solved** — there are only workarounds.

---

## ☁️ Letting Claude manage 115 and Baidu Netdisk

The author's videos live on 115 and Baidu Netdisk (two Chinese cloud drives), and Infuse plays them directly. Searching, renaming, filing and downloading back to the Mac are handed to Claude in the terminal. [docs/cloud-drives.md](docs/cloud-drives.md) (Chinese) covers the whole setup:

- **Connecting**: QR-code login for both drives. On 115, pick a login client type you never use, or it will kick your browser or phone session offline.
- **Making Claude use it**: wrap it as three small commands (`search` / `ls` / `get`) inside a skill. Reading, searching and downloading run directly; deleting, moving and renaming ask first.
- **Organizing for Infuse**: naming episodes so Infuse doesn't mismatch them, 115 not being able to change file extensions, batch moves being asynchronous.
- **Infuse scanning cloud drives**: why a scan takes half an hour, and why it can throw away a half-finished scan.
- **One dated upload test**: the same 1.19 GB file uploaded to 115 and to Baidu.

This repo contains no cloud-drive code. The notes use third-party open-source tools (p115client, BaiduPCS-Go) that go through the drives' web APIs, which carries a risk of account bans.

---

## 📚 Pitfalls log

[docs/pitfalls.md](docs/pitfalls.md) (Chinese) is the most worthwhile part of this repo: every entry is something really encountered, with the cause traced.

| # | Pitfall | Conclusion |
|---|---|---|
| 1 | Scrubbing freezes for 20 s | "Music" app not responding; close the idle "Music" |
| 2 | Red X quits the whole app | hard-coded; ⌘H + keepopen |
| 3 | Still misidentified after renaming | right-click → "Update Metadata"; "Update Media Library" alone isn't enough |
| 4 | "Continue Watching" merges unwanted sources | both Infuse and Jellyfin track progress; no per-source exclusion setting |
| 5 | NTFS external drive won't scan | driver reports folders as files; symlink shadow directory |
| 6 | Jellyfin covers black, heads cropped | random frame grab + face-aware cropping |
| 7 | Danmaku won't show / too dense / replacement doesn't take effect | same name, control characters, density cap, re-select the source |

More Q&A (how to check it's working, whether music you're playing gets killed, Linux support…) in [docs/FAQ.md](docs/FAQ.md) (Chinese).

---

## 📁 Project structure

```text
agent-infuse/
├── music-guard/music-guard.sh      # close the idle "Music" app
├── keepopen/keepopen.sh            # open Infuse in the background if not running
├── danmaku/
│   ├── danmaku_xml.py              # generic danmaku → bilibili XML (standard library)
│   ├── FORMAT.md                   # format spec
│   └── examples/                   # sample JSON / CSV / XML (fictional data)
├── jellyfin-covers/
│   ├── rotate_covers.py            # rotate covers nightly
│   ├── cropping.py                 # crop geometry (pure functions)
│   ├── facebox.swift               # macOS Vision face detection
│   └── config.example.toml
├── ntfs-mirror/mirror_tree.py      # symlink shadow directory
├── launchd/                        # three plist templates
├── install.sh / uninstall.sh
├── tests/                          # pytest: cropping, danmaku, shadow directory, script syntax
└── docs/
    ├── pitfalls.md                 # pitfalls log
    ├── cloud-drives.md             # notes on letting Claude manage 115 / Baidu Netdisk
    ├── FAQ.md
    ├── make_figures.py             # regenerate the figures with the real code
    └── images/
```

### Tests

```bash
make test        # python3 -m pytest -q (no network, no Pillow, no macOS needed)
make lint        # sh -n, plutil -lint, py_compile
```

---

## 🤖 How this repo was made

These tools started as problems the author had an AI agent (Claude Code) chase down, one by one, while maintaining a home media library: first reproduce, then check logs and processes, confirm the cause, and only then write a script. The original version was hard-wired to the author's own machine; this repo is a **general-purpose rewrite from scratch**, not a direct copy of those files.

Turning it into an open-source repo used several models dividing the work, with Claude leading and doing a final file-by-file review:

| Part | Who did it |
|---|---|
| The four tools' code, pitfalls log, format spec, Chinese README, figure scripts | Claude |
| Architecture overview, top banner (SVG) | Gemini |
| Install/uninstall scripts, launchd templates, tests, LICENSE | Codex |
| FAQ, English README first draft, second-pass personal-info check | DeepSeek |

---

## 🙏 Acknowledgments and license

- [Infuse](https://firecore.com/infuse) (Firecore): this repo is written around its user experience. **Not affiliated with Infuse / Firecore**; Infuse is a trademark of Firecore, LLC.
- [Jellyfin](https://jellyfin.org/) (GPL-2.0): this repo only talks to its public HTTP API and contains none of its code.
- [FFmpeg](https://ffmpeg.org/): frame extraction. Invoked only via the command line; contains none of its code.
- Apple Vision framework: local face detection.
- The danmaku XML format comes from bilibili's public format; the dandanplay JSON format comes from [dandanplay](https://www.dandanplay.com/)'s public format. This repo is affiliated with neither.
- [Pillow](https://python-pillow.org/) (MIT-CMU): image processing.

**License**: [MIT](LICENSE).
