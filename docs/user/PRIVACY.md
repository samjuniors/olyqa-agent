# OLYQA Privacy

**Last updated**: December 30, 2026

## 1. Our Commitment: Local-First & Zero Telemetry
OLYQA is designed as a developer tool that respects your privacy and proprietary code. We operate on a strict **Zero Outbound Telemetry** principle (ADR 0012).

### What We DO NOT Collect:
- **No telemetry**: We do not collect product analytics, clickstream data, engagement metrics, or screen recordings.
- **No usage pings**: Opening, using, or closing OLYQA sends zero tracking packets across the network.
- **No background crash uploads**: Crashes write logs to your local device only.

---

## 2. Where Data Goes
Your prompts, files and sessions leave your machine only through the services you set up, the tasks you run, or a report you choose to share. OLYQA also makes requests that carry none of that content, such as update checks, model lists and component downloads. The main cases:
1. **Model API Calls**: When you send prompts to a cloud AI model (such as OpenAI, Anthropic, or Google Gemini), your prompt and file context are sent directly to that provider using the API credentials you provided. OLYQA operates as a direct client and does not proxy or intermediate your model requests.
2. **Web Search & Fetch**: When you or the agent performs a web search or browses a website, queries are sent directly to the search provider or target web server.
3. **Software Updates**: When update checking is enabled, OLYQA checks for release manifests on our distribution repository. Only version metadata is retrieved; no user identifiers are sent. The Microsoft Store edition is updated by the Store, under Microsoft's own privacy terms.
4. **Services you connect**: If you connect a service such as GitHub, a messaging app, a remote machine or an MCP server, OLYQA sends it what the task needs. Disconnect it in OLYQA to stop.
5. **Component downloads**: Some features download a component from its publisher when you first use them, such as a browser or voice input. The publisher sees a normal download request.

Each of these services handles your data under its own privacy policy.

---

## 3. Data Storage & Security
- All conversations, subagent work-graphs, settings, and memory are stored locally in your user profile directory (`~/.olyqa`, or `%LOCALAPPDATA%\olyqa` on Windows).
- On Windows, API keys are encrypted for your Windows account. On macOS and Linux they are stored in `~/.olyqa/.env`, protected by file permissions.
- You can clear all local data at any time by deleting that folder.

---

## 4. Diagnostics & Support
If you encounter a defect and wish to file an issue:
- You may export a session or setup summary manually. Exports are not encrypted.
- `olyqa sessions export --redact` masks the secrets it recognizes. Masking can miss things, so check the file yourself.
- Nothing is shared until you choose to share it.
- If you choose to upload a debug report, OLYQA masks the API keys, tokens and passwords it recognizes and sends the report to a public paste service (paste.rs, or dpaste.com if that fails). Recent messages, your display name, file paths and other personal data in the logs are not masked. Anyone with the link can read the report until it expires, and others may archive it. `olyqa debug share --local` shows the report without uploading it.

---

## 5. Contact and Reporting AI Content
OLYQA's answers are created by the AI model you choose. To report inappropriate AI content, or to ask a privacy question, [open an issue](https://github.com/samjuniors/olyqa-agent/issues/new/choose). Issues are public, so leave out personal data and keys.
