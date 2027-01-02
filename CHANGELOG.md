# Changelog

This file records notable, user-facing changes to OLYQA.

## [Unreleased]

## [1.0.5] — 2027-01-02

See the [1.0.5 release notes](docs/releases/v1.0.5.md).

- OLYQA moved to a new GitHub repository, `samjuniors/olyqa-agent`. Versions up to 1.0.4 look for updates in the old one, so install 1.0.5 once by hand, over the old one. After that, **Update now** works again, and your chats, keys and settings stay.
- **Claude works by API key only.** Anthropic doesn't let other apps use a Claude plan (Pro, Max, Team or Enterprise), so OLYQA no longer offers that sign-in and removes the one it had saved. Claude Code's own sign-in and your API keys stay.
- **Sign in to ChatGPT again.** OLYQA now uses OpenAI's Sign in with ChatGPT under its own name, and removes the older sign-in. On a ChatGPT plan, OLYQA no longer offers image generation, fast mode or your plan's limits, and it no longer imports the Codex CLI's sign-in. Image generation and fast mode work with an OpenAI API key.
- Desktop: on the **Plugins** page, the skills, connectors and plugins you added show a green tick, and a row no longer disappears when you add it. **Connect** opens the app's own sign-in where OLYQA has one, such as Notion or Linear, and you can stop a sign-in and try again. Apps that connect only through Nous Research, such as Gmail and Slack, say **Through Nous** and ask you first.
- Desktop: with no model connected, the model button opens the same short list of choices as the first run. The model menu opens upward, and **Effort** opens inside it.
- Desktop: the left sidebar shows your token use, for the open chat, the last 7 days and the last 30 days, with an estimated cost. **Usage & Costs** shows the same totals, and its spend bar is right.
- Desktop: scrollbars react to the mouse. Hovering your message no longer covers its text, tables no longer break words in the middle, and labels fit in small windows.
- OLYQA's name replaces the old one in connector descriptions, approval prompts, skill details and plugin setup. Tab completion works for the `olyqa` command; if you set it up before, run `olyqa completion` again.
- New installs keep the engine in a folder named `olyqa-agent` inside the OLYQA home. An install you already have stays in its `hermes-agent` folder and keeps updating, backing up and uninstalling as before.
- The app and the Python package now include OLYQA's LICENSE and NOTICE files. The About page no longer repeats the credit line; it stays in those files and the README.
- Fixed the About page showing the old version after **Update now** replaced the app, until the engine update that follows it was done.
- Three built-in skills have new names: `olyqa-agent`, `olyqa-agent-skill-authoring` and `inspecting-olyqa-desktop-dom`. A copy you edited is kept under its old name, one you deleted or turned off stays that way, and scheduled tasks that use an old name keep working. Their guides now give the right folders and commands.
- Desktop: cleared the last old names shown on empty panes, in the code font preview and in the archive skill message.
- Fixed an update whose download was cut off leaving files missing from the engine folder. OLYQA now puts them back, and the next update starts clean.
- `/fast` now also works with Claude Fable 5.2 and Claude Mythos 5.2 on the Claude API, and their cost is counted at the right price.

## [1.0.4] — 2026-12-30

See the [1.0.4 release notes](docs/releases/v1.0.4.md). 1.0.2 and 1.0.3 were tagged but not released; their changes are included here.

- Fixed a Windows app update starting a messaging gateway you never turned on, and leaving it running after OLYQA was closed.
- The engine's own code uses the `aro_*` module names. Add-ons that import the old `hermes_*` names keep working inside OLYQA. A separate script that imports a removed name, such as `hermes_state_wal`, must use the `aro_*` name or import `hermes_state` first.
- Fixed the Windows installer refusing a first install with "Choose a new or empty folder for OLYQA".
- Fixed the Windows installer showing an old, broken progress page and then waiting on it forever after it had finished.
- The Windows installer has one consistent look on every screen, can be dragged, and is readable in dark mode.
- Desktop on Windows: **Update now** also updates the app window, in place, when a newer release is out. You no longer download the installer again. This starts with the first version that includes it.
- Desktop: an update icon appears in the top corner while an update is waiting. Click it to see what's new and update.
- Desktop: your GitHub repositories appear only after you connect GitHub in OLYQA, even if the GitHub CLI is already signed in on the computer. **Connectors** has a **Disconnect** button. Repositories that OLYQA merely found on the disk are no longer listed in the folder picker; use **Open a folder**.
- Desktop: **Branch** and **Worktree** for a new task are now under "Runs on", and the model menu numbers its models so you can press 1 to 5 to pick one.
- Desktop: picking a GitHub repository in the composer starts the task at once, on a new branch from the latest default branch. It no longer asks for a folder; OLYQA keeps its own copy in `olyqa-repos` in your home folder.
- Desktop: **Connectors** has a GitHub card that signs in with a one-time code in the browser. It needs the GitHub CLI (`gh`); without it, the agent offers to install it.
- Desktop: **Cloud** under "Runs on" now works in a GitHub Codespace on your own GitHub account, with nothing copied to your computer. Choose **Cloud**, then pick a repository in the folder menu, and OLYQA starts its codespace, installs itself there and makes a new branch for the task. The first time in each codespace OLYQA asks for a model there, unless your model key is saved as a [Codespaces secret](https://github.com/settings/codespaces). It uses your account's codespace hours, and GitHub stops it after two quiet hours. The old choice opened a sign-in OLYQA does not offer.
- Fixed SSH connections not finding OLYQA on Linux and macOS machines set up with the 1.0 installer.
- Fixed "Set up GitHub" adding a command that no longer exists.
- Fixed the standalone Windows app staying on "Starting OLYQA" on a PC that never had OLYQA before.
- Fixed `python` failing in the agent's terminal in the standalone Windows app.
- Fixed the desktop app never offering computer use to the agent until its driver was installed by hand. The first use now asks to download it.
- Fixed a task not starting on Windows and macOS when the GitHub repository has a branch named `olyqa`. Task branches are now named `olyqa-task-…`.
- Fixed help and error messages that told you to run `hermes …` or edit `~/.hermes/…`. They now name the `olyqa` command and the `~/.olyqa` folder.
- Fixed the Command Center in the desktop app showing a wrong version, no session count and the messaging gateway as stopped.
- Desktop: removed the "Open in Cursor / VS Code / Windsurf / Zed" button from the status bar. It said an editor was opening, but nothing opened.
- Desktop: removed two settings that changed nothing: "Preferred Git merge strategy" and "Ambient Space Layer".
- Telegram setup no longer offers a QR code option that could not work. Use a token from @BotFather.
- OLYQA Cloud, which is not available yet, is no longer offered as a model provider or connection.

## [1.0.1] — 2026-12-26

See the [1.0.1 release notes](docs/releases/v1.0.1.md).

- Supported platforms are now stated in the README and docs: the command line and terminal UI on Windows, macOS and Linux, and the desktop app on Windows (unsigned) with a Linux preview. Web and mobile apps are planned.
- Desktop: the right sidebar has a single Threads and Context tab row, and project details moved into Context.
- Desktop: the agent's reasoning is collapsed by default and opens on click. Files read and commands run stay visible.
- Desktop: refreshed the chat panel and sidebar layout, and fixed the setup logo, title bar mark and overlapping hints.
- Desktop: the chat shows what the agent is doing, with a separate motion for thinking, running commands, searching and writing, and an icon for each kind of step.
- Desktop: code projects show the branch's pull request and its checks above the composer.
- Desktop: in code projects the agent writes its task list before it starts, and the composer suggests a next message.
- Terminal UI: redesigned with neutral colours and a `/theme` picker that previews themes live, each in light and dark. The old look is the `classic` theme.
- Setup no longer asks to collect and send usage data.
- Terminal UI: press `a` on a past session in the session picker to archive it, as the desktop app already allows.
- Security: the desktop app moved from Electron 40, which no longer gets security fixes, to Electron 44, and Python and JavaScript packages with known vulnerabilities were updated.
- Command line: `olyqa connectors` lists, connects and removes Nous account connectors, which only the desktop app could manage before.
- Fixed project chats losing their folder in the sidebar and composer.
- Fixed new Nous free accounts starting on a model that is no longer available.
- Fixed a crash when several agents sent their first request at the same time.
- Fixed quitting the desktop app sometimes leaving a background agent process running.
- New installs keep their data in `~/.olyqa` (`%LOCALAPPDATA%\olyqa` on Windows). Updating the desktop app in place keeps using an earlier `~/.aro` (`%LOCALAPPDATA%\aro`). The command-line installer copies your settings, keys, sessions, memories, skills and profiles from there once and leaves it untouched.

## [1.0.0] — 2026-12-22

The first stable OLYQA release. Its Windows installer was withdrawn and replaced by 1.0.1.

- Released the OLYQA CLI and full-screen terminal UI.
- Published the native Windows desktop application and x64 installer.
- Added broad hosted-model provider support and OpenAI-compatible local model endpoints.
- Added approval modes, read-only planning, checkpointed edits, and isolated Git worktrees.
- Included MCP client/server connectivity and Agent Client Protocol support.
- Included skills, plugins, hooks, scheduled jobs, session management, profiles, and developer automation workflows.
- Improved local credential handling and sensitive-value masking in supported workflows.
- Documented installer signing status and checksum verification for Windows users.

See the [1.0.0 release notes](docs/releases/v1.0.0.md).

## Earlier pre-release history

- [v1.0.0-beta.3](docs/releases/v1.0.0-beta.3.md) — historical Windows desktop pre-release.
- [v1.0.0-beta.2](docs/releases/v1.0.0-beta.2.md) — historical CLI and terminal UI pre-release.

These beta notes are retained as historical records and are superseded by 1.0.0.
