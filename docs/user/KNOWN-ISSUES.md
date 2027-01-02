# Known issues

Known limitations of OLYQA, with workarounds. Report anything else on [GitHub Issues](https://github.com/samjuniors/olyqa-agent/issues).

## Install and data

- **`olyqa update` can stall if the OLYQA folder is on a branch you made yourself.** The project history was replaced on 23 and 31 December 2026, and comparing the old history with the new one never finishes. Press Ctrl+C, run `git checkout main` in the OLYQA folder, then update again. Your branch is kept.
- **Versions up to 1.0.4 don't find newer ones by themselves.** OLYQA moved to a new GitHub repository on 31 December 2026, and those versions look at the old one. Download the Windows or Linux app from the [Releases page](https://github.com/samjuniors/olyqa-agent/releases) and install it over the old one, or run the install command from [INSTALL.md](../../INSTALL.md) again. Your chats, API keys and settings stay. ChatGPT asks you to sign in once more, and Claude needs an API key.
- **The withdrawn 1.0.0 Windows installer can't complete a new installation.** Use 1.0.1 or later instead.
- **OLYQA uses `~/.olyqa`, not `~/.hermes`.** OLYQA never reads an existing Hermes Agent install. To use data from the first beta, set `ARO_HOME` to the old folder or copy its contents into `~/.olyqa`.
- **Some internal names still say Hermes,** for example the `hermes-gateway` service name and some environment variables (`HERMES_*`). They work as expected and will be renamed over time.

## Models and sign-ins

- **A Claude plan can't be used in OLYQA.** Anthropic only allows its plan sign-in in its own apps. Use an API key from the [Anthropic Console](https://platform.claude.com/settings/keys), which is billed per use.
- **A ChatGPT plan doesn't cover image generation or fast mode in OLYQA.** Add an OpenAI API key for those. OLYQA can't show your plan's limits either; see [ChatGPT settings](https://chatgpt.com/settings/usage).
- **The ChatGPT sign-in needs a browser on the computer that runs OLYQA.** Over SSH, use the tunnel line that `olyqa model` prints.

## Connectors

- **Some popular apps connect through Nous Research, not directly.** On the **Plugins** page, **Connect** goes through Nous, a separate company, for Gmail, Google Calendar, Google Drive, Slack, Outlook and other Microsoft 365 apps, and Figma. You need a free Nous account, and Nous keeps your sign-in to that app and passes on what OLYQA asks for. OLYQA says so and asks first.

## Keys and safety

- **Encrypted API keys on Windows only open on the same Windows account and PC.** After restoring a backup on another PC, enter your keys again. Programs running under your own account can still read them, so use keys with spending limits. To keep keys in plain `.env` instead, set `ARO_SECRET_STORAGE=plaintext`.
- **The command guard is a safety net, not a sandbox.** Review what you approve, and run untrusted code in a container or VM.
- **One-shot mode (`olyqa -z`) skips approval prompts.** Run it only where the agent is allowed to act.

## Desktop app

- **The Windows installer for the desktop app is not code-signed yet.** SmartScreen warns when you run it: choose **More info**, then **Run anyway**, and only download it from the GitHub release page.
- **OLYQA Cloud sign-in is not included.**
