# Publish OLYQA in the Microsoft Store

For the release owner, using a free individual account. Checked against Microsoft Store Policies 7.20 (effective 22 October 2026).

Microsoft signs the package after review, so no certificate is needed. The Store build needs Windows 11 22H2 or later.

## Main risk: a restricted capability

The package declares `unvirtualizedResources` so that the Store app and a separately installed `olyqa` command share `%LOCALAPPDATA%\olyqa`. Microsoft describes this capability as [not intended for apps like OLYQA](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/app-capability-declarations), so review may refuse it. If it does, the fix is a code change: drop the capability for the Store build, after which the Store app keeps its own data folder. Nothing is lost by asking first.

## 1. Create the account

1. Go to [storedeveloper.microsoft.com](https://storedeveloper.microsoft.com). Only this entry point is free; others show the old paid flow.
2. Choose **Get started for free**, then **Individual developer**.
3. Sign in with a personal Microsoft account, then verify your identity with a government ID and a selfie.
4. Check the country before you confirm it. It cannot be changed later.

## 2. Reserve the name

In Partner Center, open **Apps and games > New product > MSIX or PWA app** and reserve **OLYQA Agent**. The package uses exactly this name. If it is taken, change the name in `apps/desktop/product-identity.cjs` before building.

## 3. Connect the identity

Open **Product identity** in Partner Center and copy three values. They are public identifiers, not secrets.

```powershell
gh variable set OLYQA_STORE_IDENTITY_NAME --body "<Package/Identity/Name>"
```

```powershell
gh variable set OLYQA_STORE_PUBLISHER --body "<Package/Identity/Publisher, starts with CN=>"
```

```powershell
gh variable set OLYQA_STORE_PUBLISHER_DISPLAY_NAME --body "<Package/Properties/PublisherDisplayName>"
```

Without them the package carries placeholders and the Store refuses it.

## 4. Build the package

After the release tag is pushed:

```powershell
gh workflow run windows-standalone-installer.yml --ref OLYQA -f tag=vX.Y.Z
```

Download the `olyqa-windows-standalone-without-chromium` artifact from the run. Upload `OLYQA-Store-X.Y.Z-x64.msix` from it. Do not upload the `.exe`.

The Store shows a package version such as `2026.8716.1947.0`. That is the build time, so a later build always has a higher number. The app itself shows `X.Y.Z`.

## 5. Fill in the submission

### Pricing and properties

| Field | Value |
| --- | --- |
| Price | Free |
| Category | Developer tools |
| Privacy policy URL | `https://github.com/samjuniors/olyqa-agent/blob/OLYQA/docs/user/PRIVACY.md` |
| Website | `https://github.com/samjuniors/olyqa-agent` |
| Support contact | `https://github.com/samjuniors/olyqa-agent/issues` |
| Live generative AI | Yes |
| Collects or transmits personal information | Yes: prompts and files go to the model provider the user chooses |

### Age rating

Answer the questionnaire for what the app can do, not for its audience. It is not a game. It creates text with AI from user input, it can open web pages, and it sends content to services the user connects. It has no gambling, no ads and no built-in chat between users.

### Submission options

Reason for `runFullTrust`:

> OLYQA Agent is a Win32 desktop app (Electron) packaged as MSIX. It runs developer tools such as Git, Python and Node, and commands the user approves, in the user's own project folders.

Reason for `unvirtualizedResources`:

> OLYQA has a desktop app and a command-line tool that share one data folder, %LOCALAPPDATA%\olyqa, holding the user's settings, sessions and tools. The command-line tool can be installed outside the Store. With write virtualization on, the two would see different data, and a session started in one would be missing in the other. The app writes only its own data there. The privacy policy tells users which folder to delete to remove all data after uninstalling.

### Notes for certification

> OLYQA Agent is a coding assistant. It needs an AI model, so please test with your own API key for any supported provider, or with a local model server such as Ollama (no key or account needed). OLYQA has no account of its own.
>
> Some features download a component from its publisher on first use, after asking the user when the download is large: for example the browser (Chromium), voice input and ffmpeg. These add nothing beyond the features in the description.
>
> The agent runs commands on the PC only as part of the user's task, and asks before risky ones.
>
> To report AI output, use the help item in the profile menu (bottom left), which opens the GitHub issues page, or the support link in the listing.

If you can, add a test API key with a low spending limit. A reviewer who cannot get an answer from the app may fail it. Type it into Partner Center only, never into this repository.

## 6. Store listing (English)

**Short description**

> A local-first AI coding agent for your PC. Describe a task, and OLYQA reads your code, edits files, runs tests and shows you what changed. Use your own model provider or a local model.

**Description**

> OLYQA Agent needs an AI model to work: an API key from a model provider (the provider may charge you), or a local model server such as Ollama or LM Studio.
>
> OLYQA is a software-development agent that works in your own projects. You describe a task in plain language. OLYQA reads the code, edits files, runs commands and tests, and shows you what it changed.
>
> USE ANY MODEL
> Connect your own account with Anthropic, OpenAI, Google Gemini, OpenRouter and many other providers, or run a local model. Switch at any time.
>
> LOCAL-FIRST
> Sessions, memory and settings stay on your PC. OLYQA collects no telemetry. Your prompts and the files the agent reads go directly to the model provider you choose.
>
> YOU STAY IN CONTROL
> OLYQA asks before it runs a risky command. Plan mode lets it explore and write a plan without changing anything. File edits are checkpointed so you can roll back.
>
> OPEN SOURCE
> OLYQA is MIT licensed. Read the code, report a problem or contribute on GitHub.
>
> GENERATIVE AI
> OLYQA uses live generative AI. Answers and code are created by the model you choose and can be wrong, so review changes before you rely on them. To report inappropriate AI content, use the support link on this page.

**Product features** (one per line)

- Reads, edits and tests code in your own projects
- Works with your own model provider or a local model
- Asks before running risky commands
- Plan mode explores without changing files
- Roll back file edits from checkpoints
- Connects to MCP servers
- Skills, plugins and scheduled tasks
- No telemetry

**Search terms:** AI coding agent, code assistant, developer tools, local AI, Ollama

Leave **What's new** empty on the first submission.

### Screenshots

Take at least four in the installed app, at 1366 x 768 or larger, as PNG. Do not use the images under `apps/desktop/e2e`: they show test data and an old name. Show a demo project with no keys, emails or private paths.

1. A finished task with the changed files
2. The approval card for a command
3. The model menu
4. Settings > Providers

## 7. Test, then publish

1. Publish first to a private audience, or use a package flight. A sideloaded package does not prove that Store install and updates work.
2. Install from the Store on a clean PC. Check first run, one real task, an update and uninstall.
3. Make it public only after that.
4. Then update `README.md`, `INSTALL.md` and the release notes with the Store link.

If certification fails, the report names the policy. Fix that point and submit again.
