// The Windows installer app: the engine updates through its checkout, but the window itself only
// through a newer installer. This adds that installer to the checkout strategy, so one "Update now" covers both.

import { existsSync } from 'node:fs'
import * as path from 'node:path'

import type { AppUpdater, UpdateInfo } from 'electron-updater'

import { applyPackagedHandoff } from './packaged-handoff'

import type { UpdaterApplyResultWire, UpdaterStatusWire, UpdaterStrategy } from './index'

export interface WindowsAppDeps {
  updater: Pick<AppUpdater, 'checkForUpdates' | 'downloadUpdate' | 'quitAndInstall' | 'on' | 'removeListener'>
  /** When this build was made (install stamp). */
  builtAt: string | null
  beforeInstall: () => Promise<void>
  onInstallFailure: () => Promise<void>
  emitProgress: (payload: { stage: string; message: string; percent: number | null }) => void
  log: (message: string) => void
}

/** Only an app our NSIS installer put in place has its uninstaller beside it; a checkout build must not install a second copy. */
export function isInstallerApp(execPath: string): boolean {
  return existsSync(path.join(path.dirname(execPath), `Uninstall ${path.basename(execPath)}`))
}

/** Preview builds are versioned 0.0.0, so a higher version alone could be an older app: it must also be a later build. */
export function isNewerApp(info: Pick<UpdateInfo, 'releaseDate'>, builtAt: string | null): boolean {
  return Boolean(builtAt) && Date.parse(info.releaseDate) > Date.parse(builtAt!)
}

export class WindowsAppStrategy implements UpdaterStrategy {
  readonly mechanism: UpdaterStrategy['mechanism']

  constructor(
    private readonly engine: UpdaterStrategy,
    private readonly deps: WindowsAppDeps
  ) {
    this.mechanism = engine.mechanism
  }

  /** The version of a newer published app, or null. A failed look never hides an engine update. */
  private async newerApp(): Promise<string | null> {
    try {
      const result = await this.deps.updater.checkForUpdates()

      return result?.isUpdateAvailable && isNewerApp(result.updateInfo, this.deps.builtAt) ? result.updateInfo.version : null
    } catch (error) {
      this.deps.log(`[updates] app release check failed: ${error instanceof Error ? error.message : String(error)}`)

      return null
    }
  }

  async check(opts?: { force?: boolean }): Promise<UpdaterStatusWire> {
    const [status, version] = await Promise.all([this.engine.check(opts), this.newerApp()])

    if (!version) {
      return status
    }

    // The app can update even when the engine's own check could not run.
    return { ...status, error: undefined, message: undefined, supported: true, updateAvailable: true, latestTag: `v${version}` }
  }

  /** The app goes first; it restarts and then offers whatever engine update is left. */
  async apply(): Promise<UpdaterApplyResultWire> {
    if (!(await this.newerApp())) {
      return this.engine.apply()
    }

    const progress = ({ percent }: { percent: number }): void =>
      this.deps.emitProgress({ stage: 'fetch', message: 'Downloading the OLYQA update.', percent })

    this.deps.updater.on('download-progress', progress)

    try {
      return await applyPackagedHandoff(
        { teardown: this.deps.beforeInstall, restore: this.deps.onInstallFailure, emitProgress: this.deps.emitProgress },
        async stop => {
          // electron-updater checks the file against the release's SHA-512 before it resolves.
          await this.deps.updater.downloadUpdate()
          await stop()
          this.deps.emitProgress({ stage: 'restart', message: 'Restarting OLYQA to install the update.', percent: 100 })
          // Silent, into the same folder, then reopen.
          this.deps.updater.quitAndInstall(true, true)

          return { ok: true, handedOff: true, mechanism: this.mechanism }
        }
      )
    } finally {
      this.deps.updater.removeListener('download-progress', progress)
    }
  }
}
