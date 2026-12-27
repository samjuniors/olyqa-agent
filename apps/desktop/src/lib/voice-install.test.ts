import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { en } from '@/i18n/en'
import { $confirmRequest, runConfirm, settleConfirm } from '@/store/confirm'

import { ensureVoiceInput, resetVoiceInstallForTests } from './voice-install'

const getSttInstall = vi.fn()
const installStt = vi.fn()

vi.mock('@/hermes', () => ({
  getSttInstall: (...args: unknown[]) => getSttInstall(...args),
  installStt: (...args: unknown[]) => installStt(...args)
}))

const owner = { connectionId: null, profile: 'default' }
const ask = () => ensureVoiceInput(owner, en.notifications.voice)

describe('ensureVoiceInput', () => {
  beforeEach(() => {
    getSttInstall.mockReset().mockResolvedValue({ megabytes: 86, needed: true })
    installStt.mockReset().mockResolvedValue({ ok: true })
    resetVoiceInstallForTests()
  })

  afterEach(() => settleConfirm(false))

  it('asks with the size, installs on yes, and does not ask again', async () => {
    const answer = ask()
    await vi.waitFor(() => expect($confirmRequest.get()).not.toBeNull())
    const pending = $confirmRequest.get()!
    expect(pending.description).toContain('86 MB')
    expect(installStt).not.toHaveBeenCalled()

    await runConfirm(pending)
    settleConfirm(true, pending)
    expect(await answer).toBe(true)
    expect(installStt).toHaveBeenCalledWith(owner)
    expect(await ask()).toBe(true)
    expect(getSttInstall).toHaveBeenCalledTimes(1)
  })

  it('installs nothing on "Not now" and asks again next time', async () => {
    for (const _ of [1, 2]) {
      const answer = ask()
      await vi.waitFor(() => expect($confirmRequest.get()).not.toBeNull())
      settleConfirm(false)
      expect(await answer).toBe(false)
    }

    expect(installStt).not.toHaveBeenCalled()
    expect(getSttInstall).toHaveBeenCalledTimes(2)
  })

  it('never blocks the mic when the backend cannot answer', async () => {
    getSttInstall.mockRejectedValue(new Error('404'))
    expect(await ask()).toBe(true)
    expect($confirmRequest.get()).toBeNull()
  })
})
