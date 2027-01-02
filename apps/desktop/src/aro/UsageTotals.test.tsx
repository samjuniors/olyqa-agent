import { cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'

import { queryClient } from '@/lib/query-client'
import { $currentUsage, $selectedStoredSessionId, $sessions } from '@/store/session'
import type { AnalyticsDailyEntry, SessionInfo } from '@/types/hermes'

import { lastSevenDays, SidebarUsage, useChatUsage } from './UsageTotals'

const day = (name: string, tokens: number) =>
  ({ day: name, estimated_cost: 0.5, input_tokens: tokens, output_tokens: 0 }) as AnalyticsDailyEntry

afterEach(() => {
  cleanup()
  queryClient.clear()
  $sessions.set([])
  $selectedStoredSessionId.set(null)
  vi.unstubAllGlobals()
})

it('counts today and the six days before it', () => {
  const daily = [day('2026-12-26', 100), day('2026-12-27', 10), day('2027-01-02', 5)]

  expect(lastSevenDays(daily, new Date(2027, 0, 2, 23, 59))).toEqual({ cost: 1, tokens: 15 })
})

it('shows this week in the sidebar and every period one click away', async () => {
  const today = new Date()
  const key = [today.getFullYear(), today.getMonth() + 1, today.getDate()].map(n => String(n).padStart(2, '0')).join('-')

  vi.stubGlobal('hermesDesktop', {
    api: async () => ({
      daily: [day(key, 1500)],
      totals: { total_estimated_cost: 2, total_input: 9000, total_output: 1000 }
    })
  })
  $currentUsage.set({ calls: 1, cost_usd: 0.04, input: 300, output: 12, total: 99_999 })

  render(
    <MemoryRouter>
      <SidebarUsage />
    </MemoryRouter>
  )
  fireEvent.click(await screen.findByRole('button', { name: /1\.5k in 7 days/ }))

  expect(screen.getByText('312 tokens')).toBeTruthy()
  expect(screen.getByText('1.5k tokens')).toBeTruthy()
  expect(screen.getByText('10.0k tokens')).toBeTruthy()
})

it('keeps what a reopened chat had already used', () => {
  $sessions.set([{ estimated_cost_usd: 0.08, id: 'a', input_tokens: 12_400, output_tokens: 3_100 } as SessionInfo])
  $selectedStoredSessionId.set('a')
  $currentUsage.set({ calls: 0, input: 0, output: 0, total: 0 })

  expect(renderHook(useChatUsage).result.current).toEqual({ cost: 0.08, input: 12_400, output: 3_100 })
})
