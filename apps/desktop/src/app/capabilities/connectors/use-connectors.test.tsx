// @vitest-environment jsdom
import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type * as HermesApi from '@/hermes'
import { queryClient } from '@/lib/query-client'

import type * as ConnectorRpc from './data/rpc'

const getHermesConfigRecord = vi.fn()
const getMcpCatalog = vi.fn()
const installMcpCatalogEntry = vi.fn()
const testMcpServer = vi.fn()
const connectAccountConnectors = vi.fn()
const completeMcpDesktopOAuth = vi.fn()
const notifyError = vi.fn()

vi.mock('@/hermes', async importOriginal => ({
  ...(await importOriginal<typeof HermesApi>()),
  getHermesConfigRecord: () => getHermesConfigRecord(),
  getMcpCatalog: () => getMcpCatalog(),
  getUsageAnalytics: () => Promise.resolve({ tools: [] }),
  installMcpCatalogEntry: (...args: unknown[]) => installMcpCatalogEntry(...args),
  testMcpServer: (name: string) => testMcpServer(name)
}))

vi.mock('@/lib/mcp-dashboard-oauth', () => ({
  completeMcpDesktopOAuth: (...args: unknown[]) => completeMcpDesktopOAuth(...args)
}))

vi.mock('@/store/notifications', () => ({
  notify: vi.fn(),
  notifyError: (...args: unknown[]) => notifyError(...args),
  readableError: (error: unknown) => ({ message: String(error) })
}))

const row = (connector: string) => ({
  connected: false,
  connection_status: null,
  connector,
  enabled: true,
  gateway_disabled_tools: [],
  status_reason: null
})

const app = (slug: string, name: string) => ({ category: 'work', description: name, name, slug })

vi.mock('./data/rpc', async importOriginal => ({
  ...(await importOriginal<typeof ConnectorRpc>()),
  connectAccountConnectors: (...args: unknown[]) => connectAccountConnectors(...args),
  connectorAccounts: () => Promise.resolve({ accounts: [] }),
  connectorCatalog: () => Promise.resolve({ connectors: [app('notion', 'Notion'), app('gmail', 'Gmail')] }),
  connectorPolicy: () => Promise.resolve({ layers: [] }),
  connectorTools: () => Promise.resolve({ tools: [] }),
  listConnectors: () => Promise.resolve({ available: true, connectors: [row('notion'), row('gmail')] }),
  listMcpServers: () => Promise.resolve({ servers: [] }),
  mcpServerStatus: () => Promise.resolve({ servers: [] })
}))

const { useConnectors } = await import('./use-connectors')

const notion = {
  auth_type: 'oauth',
  connector_slug: 'notion',
  description: 'Pages',
  installed: false,
  name: 'notion',
  required_env: [],
  transport: 'http',
  url: 'https://mcp.notion.com/mcp'
}

function Harness() {
  const connectors = useConnectors({ gateway: null, profile: 'default' })

  return (
    <>
      {connectors.cards.map(card => (
        <button key={card.slug} onClick={() => connectors.runVerb(card)} type="button">
          {`${card.name}: ${card.verb ?? card.state}`}
        </button>
      ))}
      {connectors.dialogs}
    </>
  )
}

const renderHarness = () =>
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <Harness />
      </MemoryRouter>
    </QueryClientProvider>
  )

beforeEach(() => {
  getHermesConfigRecord.mockResolvedValue({ mcp_servers: {} })
  getMcpCatalog.mockResolvedValue({ diagnostics: [], entries: [notion] })
  testMcpServer.mockResolvedValue({ error: '401', ok: false, tools: [] })
  installMcpCatalogEntry.mockImplementation(async () => {
    getHermesConfigRecord.mockResolvedValue({ mcp_servers: { notion: { auth: 'oauth', url: notion.url } } })

    return { background: false, ok: true }
  })
  connectAccountConnectors.mockResolvedValue({ deadline_at: 0, op_id: 'op', seq: 1, settled: false, targets: [] })
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
  queryClient.clear()
  window.localStorage.clear()
})

it('adds a direct connector and opens its own sign-in in one click', async () => {
  let finish: (flow: unknown) => void = () => undefined
  completeMcpDesktopOAuth.mockReturnValue(new Promise(resolve => (finish = resolve)))
  renderHarness()

  fireEvent.click(await screen.findByText('Notion: install'))

  await waitFor(() =>
    expect(completeMcpDesktopOAuth).toHaveBeenCalledWith(expect.objectContaining({ serverName: 'notion' }))
  )
  expect(installMcpCatalogEntry.mock.calls[0]?.[0]).toBe('notion')
  // The new server is not probed while its sign-in is open: that would offer a second sign-in.
  expect(await screen.findByText('Notion: stopWaiting')).toBeTruthy()
  expect(testMcpServer).not.toHaveBeenCalled()

  finish({ tools: [] })

  expect(await screen.findByText('Notion: connected')).toBeTruthy()
  expect(connectAccountConnectors).not.toHaveBeenCalled()

  // The sign-in writes back the server that was installed, address included.
  const [[, config]] = queryClient.getQueriesData<{ mcp_servers: object }>({ queryKey: ['hermes-config-record'] })
  expect(config?.mcp_servers).toEqual({ notion: { auth: 'oauth', url: notion.url } })
})

it('lets the user stop waiting for a sign-in and start it again', async () => {
  let finish: (error: Error) => void = () => undefined
  completeMcpDesktopOAuth.mockReturnValueOnce(new Promise((_resolve, reject) => (finish = reject)))
  renderHarness()

  fireEvent.click(await screen.findByText('Notion: install'))
  expect(await screen.findByText('Finish the sign-in in your browser.')).toBeTruthy()
  const { cancelled } = completeMcpDesktopOAuth.mock.calls[0]![0] as { cancelled: () => boolean }
  expect(cancelled()).toBe(false)

  fireEvent.click(screen.getByText('Notion: stopWaiting'))
  expect(cancelled()).toBe(true)
  finish(new Error('OAuth cancelled by user'))

  completeMcpDesktopOAuth.mockResolvedValueOnce({ tools: [] })
  fireEvent.click(await screen.findByText('Notion: authenticate'))

  expect(await screen.findByText('Notion: connected')).toBeTruthy()
  expect(notifyError).not.toHaveBeenCalled()
})

it('says a connector goes through Nous, and opens nothing until the user agrees', async () => {
  renderHarness()

  fireEvent.click(await screen.findByText('Gmail: connect'))
  expect(await screen.findByText('Connect Gmail through Nous?')).toBeTruthy()
  fireEvent.click(screen.getByText('Cancel'))
  await waitFor(() => expect(screen.queryByText('Connect Gmail through Nous?')).toBeNull())
  expect(connectAccountConnectors).not.toHaveBeenCalled()

  fireEvent.click(screen.getByText('Gmail: connect'))
  fireEvent.click(await screen.findByText('Continue with Nous'))

  await waitFor(() => expect(connectAccountConnectors).toHaveBeenCalledWith('default', ['gmail'], false))
})
