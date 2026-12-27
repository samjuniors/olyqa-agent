# ADR 0040: Small first install, features on demand, public distribution
Status: accepted (Steps 1 and 2 in progress)
Date / Author: 2026-12-27 / research for the owner's decision

## Context

The owner wants a small first install that can run code, build software, and use the browser and
computer. Everything else (voice first) should be offered when the user first touches it. It should
reuse tools already on the PC, create a desktop shortcut, install without the "Run anyway" warning,
have one public place to download every version, and update like a mainstream app.

Most of this exists. The plan closes gaps; it adds no new app, service or package manager.

## What exists today

Sizes are decimal MB. "Verified" means read in the code, CI logs or release on 2026-12-27.

| Need | State | Evidence |
| --- | --- | --- |
| Small Windows `.exe` | Exists, 138 MB; first launch downloads the rest | release v1.0.1, `bootstrap-runner.ts` |
| Browser and computer use on first use | Exists | `bootstrap-runner.ts` passes `-SkipBrowser -SkipComputerUse`; `browser_tool_install.py`, `cua_backend.py` |
| Voice, messaging, cloud packages on first use | Exists for Python packages | `pm/extras.py: ensure_import` |
| Reuse tools on the PC | Exists for Git, ffmpeg, ripgrep, gh; Node on macOS/Linux only | `pm/host_tools.py` |
| Ask before installing | Built in this branch (step 2) for the desktop app; the terminal already asked | `pm/consent.py`, `pm/extras.py: ensure_import` |
| ffmpeg on first use | Built in this branch (step 1); before it, always downloaded | `pm/client.py: find_tool` |
| Desktop shortcut | Turned on for the `.exe` in this branch (step 1) | `electron-builder.config.cjs: createDesktopShortcut` |
| No SmartScreen warning | **Missing.** Installer is unsigned | `docs/RELEASING.md` |
| Updates | **Partial.** The published Windows app follows the `main` branch and rebuilds on the user's PC. It does not use the release's `latest.yml` | `updater/index.ts: resolveUpdaterMechanism` |
| Standalone installer updates | **Missing.** Manual reinstall | `OLYQA_BUNDLED_UPDATES=external` |
| CLI and TUI | Exists for Windows, macOS, Linux; `INSTALL.md` shows a git clone, not the one-line installer | `scripts/install.ps1`, `install.sh` |

### Where the first-launch download goes (Windows x64)

| Part | Download MB | Needed at start? |
| --- | ---: | --- |
| ffmpeg | 169 | No: audio, video and voice only |
| Git with Bash | 58 | Yes, unless Git 2.45+ is already installed |
| Python packages (default set) | about 54 | Yes |
| Python | 49 | Yes |
| Node | 41 | Yes: terminal UI and build |
| uv, ripgrep | 20 | Yes |
| **Total** | **about 391** | |

ffmpeg alone is 43% of the download and 448 MB on disk. The Python figure is a Linux measurement,
compressed. The source clone and npm packages are extra and were not measured.

Python packages on disk, measured on Linux: core 144 MB, default set 281 MB, every feature 1,262 MB.
Trimming the default set further would save only about 20 MB of download, so it is not worth doing.

## Decision

### Step 1. Smaller install (code, no cost)

1. Make ffmpeg optional and fetch it on first audio or video use, through one shared lookup that
   replaces the separate `shutil.which("ffmpeg")` calls. An ffmpeg already on the PC is still used first.
   Expected first-launch download: about 391 → 222 MB, or about 164 MB when Git is already installed.
2. Leave the large optional Python packages (voice, wake word, Google Meet and similar), ffmpeg, the
   computer-use driver and gh out of the standalone installer, for first use. Small packages stay in. Measured in CI on 2026-12-27: 899 → 540 MB (Store MSIX 729 MB). The largest parts left on disk are the Python packages (573 MB) and Git (402 MB).
3. Turn on the desktop shortcut in the `.exe`.

### Step 2. Ask before installing (code, no cost)

One question in the desktop app, at the point every on-demand install already passes through (`pm`):
"Voice needs an extra download (size). Install now?" with **Install** and **Not now**. It covers Python
packages and tools from 5 MB up; smaller ones install without a question. Background jobs never wait for an answer; they follow the existing
`security.allow_lazy_installs` setting. A refusal leaves the feature off and everything else working.

### Step 3. Remove the SmartScreen warning (owner accounts needed)

The app cannot switch the warning off, and tricks that try are treated as malware behaviour. The
legitimate routes are:

| Route | Cost | Result | Limit |
| --- | --- | --- | --- |
| Microsoft Store (MSIX) | Reported free for individuals; ID check | Microsoft signs it; Store handles updates | Our package needs Windows 11 22H2+; review can refuse it |
| SignPath Foundation, for the `.exe` | Free for accepted open-source projects | Signed `.exe`; publisher shows as SignPath Foundation | Approval is not automatic; warnings can continue until reputation builds |
| Azure Artifact Signing | About $10/month | Signed `.exe` in our name | Individuals: USA and Canada only |
| OV certificate | About $300-500/year | Signed `.exe` in our name | Reputation still builds over time |

Do the Store first, because the MSIX already builds in CI, and apply to SignPath in parallel for the
`.exe`. Until then the release notes keep the honest "More info, Run anyway" instructions.

### Step 4. Updates people can trust

1. Now: move `main` only to a commit that is tagged and released. Installed apps follow `main`, so any
   other push there reaches every user. This is a rule, not code.
2. Next: give the standalone app in-app updates from GitHub Releases with `electron-updater`, which is
   already a dependency. Users then receive the tested build and nothing compiles on their PC. Do this
   after the `.exe` is signed, so the updater can check the publisher.
3. When that is proven, make the standalone app the main download and retire the build-on-PC route.

### Step 5. One public download page

**Do not create a second downloads repository.** Publish a small download page with GitHub Pages from this
repository, detecting the visitor's system and linking to the latest release:

| Platform | Desktop | CLI and TUI |
| --- | --- | --- |
| Windows | Store; `.exe` | PowerShell one-line install, later winget |
| macOS | Not yet: needs a paid Apple account to avoid Gatekeeper warnings | Shell one-line install, later Homebrew |
| Linux | AppImage preview | Shell one-line install |

The one-line installs run the existing scripts; test each on a clean machine before advertising it.

### Planning and research

Keep these inside OLYQA as a mode or skill set, not a separate product. A second product means a
second installer, updater, signing identity and support load, for the same agent underneath. Reconsider
if users who do not write code ask for it.

### Open app, private paid server

The owner decided on 2026-12-27 to keep this repository public and MIT-licensed. The desktop app, CLI and
TUI stay open and free. Paid value (cloud tasks, sync, team features, billing) belongs in a separate
private server repository, as `docs/security/SAMJUNIORS_HYBRID_ARCHITECTURE.md` describes. New paid features
start there, because published code cannot be taken back.

Making this repository private was considered and rejected. The app ships readable code, existing copies stay
under MIT, and every install and update reads from this repository, so it would break users and hide little.
Reconsider only for something valuable that must run inside the app and cannot run on a server.

## Strongest objections

- **"Top brands use a separate releases repository."** That mainly helps when the source is private.
  OLYQA's is public. A split would divide stars and issues, break tooling that expects releases here
  (`aro_beta_release_pack.mjs`, `aro_release_readiness.py`), and weaken the link between source and binary.
- **"First use becomes slow or fails offline."** True. The question shows the size, the failure message
  must say how to retry, and a full offline build stays possible in CI.
- **"The standalone app is bigger than the 138 MB one."** True for the first download, but the small one
  downloads and builds more afterwards. That is why Step 4 moves over only after updates are proven.

## Alternatives considered

- A new lightweight app or a rewrite of the shell: rejected. ffmpeg and optional packages are the
  avoidable size, not the shell.
- Trimming Git: rejected. The agent's Windows shell needs its Bash.
- Reusing the PC's Python: rejected. The packages are locked to one exact interpreter.

## Impact

`pm/packages.py`, ffmpeg callers, `scripts/bundles/native.py`, the desktop install prompt,
`electron-builder.config.cjs`, `INSTALL.md`, `docs/RELEASING.md`. No model tool or prompt changes, so
prompt caching is unaffected. Existing installs keep their data and tools.

Roadmap slot: Steps 1 and 2 in the next minor release; Step 3 starts with the owner's applications.

## Acceptance

- CI installs on a clean Windows runner, then runs a shell command and opens a page in the browser.
- No ffmpeg download before the first audio or video use; that first use works, and also works with a
  suitable ffmpeg already on the PC.
- **Not now** leaves chat, code, browser and computer use working.
- Installer creates the shortcut, and uninstall removes it.
- CI reports installer sizes, and the old version updates to the new one with data intact.

## Not verified

- An update from 1.0.0 to 1.0.1 on a real PC, and the one-line installers on clean machines.
- Store acceptance of the `unvirtualizedResources` capability, and whether winget accepts an unsigned `.exe`.
- Current Store registration and signing prices for the owner's country.

## Sources

- [Microsoft: code signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options)
- [Microsoft: free Store registration for individuals](https://blogs.windows.com/windowsdeveloper/2025/09/10/free-developer-registration-for-individual-developers-on-microsoft-store/)
- [SignPath Foundation terms](https://signpath.org/terms)
