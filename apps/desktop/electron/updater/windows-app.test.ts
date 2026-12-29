import { expect, it, vi } from 'vitest'

import { WindowsAppStrategy } from './windows-app'

const BUILT = '2026-12-29T03:45:12.258Z'

function setup(releaseDate: string, check?: () => Promise<never>) {
  const calls: string[] = []

  const engine = {
    mechanism: 'windows-handoff' as const,
    check: async () => ({ supported: true, updateAvailable: false, behind: 0 }),
    apply: async () => {
      calls.push('engine')

      return { ok: true }
    }
  }

  const updater = {
    checkForUpdates: check ?? (async () => ({ isUpdateAvailable: true, updateInfo: { releaseDate, version: '1.0.2' } })),
    downloadUpdate: async () => {
      calls.push('download')

      return []
    },
    quitAndInstall: (...args: boolean[]) => void calls.push(`install ${args.join()}`),
    on: vi.fn(),
    removeListener: vi.fn()
  }

  const strategy = new WindowsAppStrategy(engine, {
    beforeInstall: async () => void calls.push('stop'),
    builtAt: BUILT,
    emitProgress: vi.fn(),
    log: vi.fn(),
    onInstallFailure: async () => void calls.push('restore'),
    updater: updater as never
  })

  return { calls, strategy, updater }
}

it('offers a newer app and installs it silently, stopping the engine only after the download', async () => {
  const { calls, strategy } = setup('2026-12-30T00:00:00.000Z')

  expect(await strategy.check()).toMatchObject({ latestTag: 'v1.0.2', updateAvailable: true })
  expect(await strategy.apply()).toMatchObject({ handedOff: true })
  expect(calls).toEqual(['download', 'stop', 'install true,true'])
})

it('a preview build is not "updated" to an older release, and an unreachable feed leaves the engine update working', async () => {
  for (const { calls, strategy } of [
    setup('2026-12-26T06:43:13.000Z'),
    setup('', () => Promise.reject(new Error('offline')))
  ]) {
    expect((await strategy.check()).updateAvailable).toBe(false)
    await strategy.apply()
    expect(calls).toEqual(['engine'])
  }
})

it('a failed download keeps the running app and its engine', async () => {
  const { calls, strategy, updater } = setup('2026-12-30T00:00:00.000Z')
  updater.downloadUpdate = () => Promise.reject(new Error('sha512 mismatch'))

  await expect(strategy.apply()).rejects.toThrow('sha512 mismatch')
  expect(calls).toEqual([])
})
