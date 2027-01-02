import { useStore } from '@nanostores/react'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'

import { SETTINGS_ROUTE } from '@/app/routes'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { getUsageAnalytics } from '@/hermes'
import { useI18n } from '@/i18n'
import { Coins } from '@/lib/icons'
import { queryClient } from '@/lib/query-client'
import { $busy, $currentUsage, $selectedStoredSessionId, $sessions, sessionMatchesStoredId } from '@/store/session'
import type { AnalyticsResponse } from '@/types/hermes'

import { formatCostUsd, formatTokensCount } from './cost-hud'

interface UsageTotal {
  cost: number
  tokens: number
}

/** Last 7 calendar days, today included, out of the 30-day answer. `day` is the local day a chat started. */
export function lastSevenDays(daily: AnalyticsResponse['daily'], now = new Date()): UsageTotal {
  const first = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 6)
  const from = [first.getFullYear(), first.getMonth() + 1, first.getDate()].map(n => String(n).padStart(2, '0')).join('-')

  return daily
    .filter(row => row.day >= from)
    .reduce(
      (sum, row) => ({
        cost: sum.cost + row.estimated_cost,
        tokens: sum.tokens + (row.input_tokens || 0) + (row.output_tokens || 0)
      }),
      { cost: 0, tokens: 0 }
    )
}

function useUsageHistory() {
  const busy = useStore($busy)

  const { data, isError, refetch } = useQuery(
    { queryFn: () => getUsageAnalytics(30), queryKey: ['usage-totals'] },
    queryClient
  )

  // A finished reply is the only thing that changes these numbers while the app is open.
  useEffect(() => {
    if (!busy) {
      void refetch()
    }
  }, [busy, refetch])

  return {
    failed: isError && !data,
    month: data && {
      cost: data.totals.total_estimated_cost,
      tokens: (data.totals.total_input ?? 0) + (data.totals.total_output ?? 0)
    },
    week: data && lastSevenDays(data.daily)
  }
}

/** The open chat. Live counters restart when a chat is reopened, so its saved totals stand in until they pass them. */
export function useChatUsage() {
  const live = useStore($currentUsage)
  const storedId = useStore($selectedStoredSessionId)
  const saved = useStore($sessions).find(session => storedId !== null && sessionMatchesStoredId(session, storedId))
  const resumed = (saved?.input_tokens ?? 0) + (saved?.output_tokens ?? 0) > live.input + live.output

  return {
    cost: Math.max(live.cost_usd ?? 0, saved?.actual_cost_usd ?? saved?.estimated_cost_usd ?? 0),
    input: resumed ? (saved?.input_tokens ?? 0) : live.input,
    output: resumed ? (saved?.output_tokens ?? 0) : live.output
  }
}

/** Tokens and estimated cost: this chat, the last 7 days, the last 30. */
export function UsageTotals() {
  const { t } = useI18n()
  const copy = t.aroUsage
  const { failed, month, week } = useUsageHistory()
  const chat = useChatUsage()
  const chatTokens = chat.input + chat.output

  const rows = [
    ...(chatTokens > 0 ? [{ label: copy.thisChat, total: { cost: chat.cost, tokens: chatTokens } }] : []),
    { label: copy.week, total: week },
    { label: copy.month, total: month }
  ]

  return (
    <div className="flex flex-col gap-2 text-aro-sm">
      <dl className="flex flex-col gap-1.5">
        {rows.map(({ label, total }) => (
          <div className="flex items-baseline gap-1.5" key={label}>
            <dt className="min-w-0 flex-1 truncate text-(--ui-text-secondary)">{label}</dt>
            <dd className="tabular-nums text-foreground">{total ? copy.tokens(formatTokensCount(total.tokens)) : '…'}</dd>
            <dd className="min-w-10 text-end tabular-nums text-(--ui-text-tertiary)">
              {total && total.cost > 0 ? formatCostUsd(total.cost) : ''}
            </dd>
          </div>
        ))}
      </dl>
      <p className="text-aro-xs text-(--ui-text-tertiary)">{failed ? copy.unavailable : copy.estimate}</p>
    </div>
  )
}

/** The sidebar row above the account card: tokens used this week, the breakdown one click away. */
export function SidebarUsage() {
  const { t } = useI18n()
  const navigate = useNavigate()
  const { week } = useUsageHistory()
  const [open, setOpen] = useState(false)

  return (
    <Popover onOpenChange={setOpen} open={open}>
      <PopoverTrigger asChild>
        <button className="aro-usage-button" type="button">
          <Coins aria-hidden="true" size={16} />
          <span>{t.aroUsage.title}</span>
          {week && <span className="aro-usage-week">{t.aroUsage.weekShort(formatTokensCount(week.tokens))}</span>}
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" aria-label={t.aroUsage.title} className="w-(--radix-popover-trigger-width) min-w-60 p-3" side="top">
        <UsageTotals />
        <Button
          className="mt-2"
          onClick={() => {
            setOpen(false)
            navigate(`${SETTINGS_ROUTE}?tab=billing&bview=usage`)
          }}
          size="xs"
          variant="textStrong"
        >
          {t.aroUsage.details}
        </Button>
      </PopoverContent>
    </Popover>
  )
}
