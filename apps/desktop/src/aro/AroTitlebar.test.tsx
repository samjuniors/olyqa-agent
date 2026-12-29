import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it } from 'vitest'

import { group } from '@/components/pane-shell/tree/model'
import { $layoutTree } from '@/components/pane-shell/tree/store'
import { $updateOverlayOpen, $updateStatus } from '@/store/updates'

import { AroTitlebar } from './AroTitlebar'

afterEach(() => {
  cleanup()
  $layoutTree.set(null)
  $updateStatus.set(null)
  $updateOverlayOpen.set(false)
})

const show = (path: string, active = 'workspace') => {
  $layoutTree.set(group(['workspace', 'session-tile:b'], { active }))

  render(
    <MemoryRouter initialEntries={[path]}>
      <AroTitlebar />
    </MemoryRouter>
  )

  return screen.queryByLabelText('Toggle side panel') !== null
}

it.each([
  ['a chat, whose header brings its own toggle', '/', 'workspace', false],
  ['another chat tab in front', '/', 'session-tile:b', true],
  ['a page beside the panel', '/artifacts', 'workspace', true]
])('keeps the side panel usable on %s', (_, path, active, ownToggle) => {
  expect(show(path, active)).toBe(ownToggle)
})

it('shows an update button only while an update waits, and it opens the update window', () => {
  show('/')
  expect(screen.queryByLabelText('Update ready')).toBeNull()

  act(() => $updateStatus.set({ behind: 0, latestTag: 'v9.9.9', supported: true, updateAvailable: true } as never))
  fireEvent.click(screen.getByLabelText('Update ready'))
  expect($updateOverlayOpen.get()).toBe(true)

  act(() => $updateStatus.set({ behind: 0, supported: true } as never))
  expect(screen.queryByLabelText('Update ready')).toBeNull()
})
