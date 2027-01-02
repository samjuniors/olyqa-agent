import { expect, it } from 'vitest'

import { EMPTY_POLICY, joinHostedConnectors } from './join'

it('names this app, not the one the shared catalog was written for', () => {
  const catalog = [
    { category: 'voice', description: 'Use Wispr Flow through Hermes', name: 'Wispr Flow', slug: 'wispr_flow' },
    { category: 'notes', description: 'Notes', name: 'Notes', slug: 'notes' }
  ]

  const rows = joinHostedConnectors({ accounts: [], catalog, list: [], policy: EMPTY_POLICY })

  expect(rows.map(row => row.description)).toEqual(['Use Wispr Flow through OLYQA', 'Notes'])
})
