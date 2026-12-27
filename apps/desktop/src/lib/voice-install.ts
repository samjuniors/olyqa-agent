import { getSttInstall, installStt, type ResolvedOwner } from '@/hermes'
import type { Translations } from '@/i18n'
import { confirm } from '@/store/confirm'

type VoiceInstallCopy = Translations['notifications']['voice']

/** Owners whose voice input is known to be ready, so the mic opens without another round trip. */
const ready = new Set<string>()

/**
 * Before the mic opens: if voice input still needs its download, ask. True means go ahead.
 * A backend that cannot say (older, or not up yet) is not a reason to block the mic.
 */
export async function ensureVoiceInput(owner: ResolvedOwner, copy: VoiceInstallCopy): Promise<boolean> {
  const key = `${owner.connectionId ?? ''}::${owner.profile ?? ''}`

  if (ready.has(key)) {
    return true
  }

  let status: Awaited<ReturnType<typeof getSttInstall>> | null = null

  try {
    status = await getSttInstall(owner)
  } catch {
    // Older backend, or not up yet: recording reports its own errors.
  }

  if (!status?.needed) {
    if (status) {
      ready.add(key)
    }

    return true
  }

  return confirm({
    title: copy.installTitle,
    description: copy.installBody(status.megabytes),
    confirmLabel: copy.install,
    busyLabel: copy.installing,
    cancelLabel: copy.notNow,
    onConfirm: async () => {
      await installStt(owner)
      ready.add(key)
    }
  })
}

/** Test seam. */
export function resetVoiceInstallForTests() {
  ready.clear()
}
