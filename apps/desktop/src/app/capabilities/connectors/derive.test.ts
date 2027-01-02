import { expect, it } from 'vitest'

import { deriveCards } from './derive'
import type { BundledEntryInput, HostedConnectorInput } from './types'

const hosted = (slug: string, overrides: Partial<HostedConnectorInput> = {}): HostedConnectorInput => ({
  connected: false,
  disabledTools: [],
  enabled: true,
  inCatalog: true,
  orgLocked: false,
  slug,
  ...overrides
})

const bundled = (name: string): BundledEntryInput => ({ authType: 'oauth', connectorSlug: name, name, needsEnv: false })

const card = (rows: HostedConnectorInput[], entries: BundledEntryInput[]) =>
  deriveCards({ bundled: entries, hosted: rows, local: [] })[0]

it('offers the service’s own sign-in before the Nous gateway', () => {
  expect(card([hosted('notion')], [bundled('notion')])).toMatchObject({ residency: 'local', verb: 'install' })
})

it('leaves an app that is already connected through Nous as it is', () => {
  const connected = hosted('notion', { connected: true, connectionStatus: 'active' })
  const expired = hosted('notion', { connected: true, connectionStatus: 'expired' })

  expect(card([connected], [bundled('notion')])).toMatchObject({ residency: 'hosted', state: 'connected' })
  expect(card([expired], [bundled('notion')])).toMatchObject({ residency: 'hosted', verb: 'reconnect' })
})

it.each([
  ['an app with no direct way', [hosted('gmail')], []],
  ['Figma, which admits approved apps only', [hosted('figma')], [bundled('figma')]]
])('connects %s through Nous', (_case, rows, entries) => {
  expect(card(rows, entries)).toMatchObject({ residency: 'hosted', verb: 'connect' })
})
