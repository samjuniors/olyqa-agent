import electronUpdater from 'electron-updater'

import { type WindowsAppDeps, WindowsAppStrategy } from './windows-app'

import type { UpdaterStrategy } from './index'

/** Reads the release feed electron-builder wrote into the app (resources/app-update.yml). */
export function createWindowsAppStrategy(engine: UpdaterStrategy, deps: Omit<WindowsAppDeps, 'updater'>): WindowsAppStrategy {
  const updater = new electronUpdater.NsisUpdater()

  updater.autoDownload = false
  updater.autoInstallOnAppQuit = false
  updater.on('error', error => deps.log(`[updates] app updater: ${error.message}`))

  return new WindowsAppStrategy(engine, { ...deps, updater })
}
