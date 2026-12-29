import { execFileSync } from 'node:child_process'
import * as fs from 'node:fs'
import * as path from 'node:path'

import { setupMockBackend, waitForAppReady } from './fixtures'
import { answerFolderDialog } from './folder-dialog'
import { expect, test } from './test'

test('a code task names its folder, branch and worktree, and opens the side panel on one Terminal tab', async () => {
  const repo = test.info().outputPath('shop-api')

  const git = (...args: string[]) =>
    execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@example.com', ...args], { cwd: repo })

  fs.mkdirSync(repo, { recursive: true })
  git('init', '-b', 'main')
  fs.writeFileSync(path.join(repo, 'README.md'), '# Shop\n')
  git('add', '.')
  git('commit', '-m', 'init')
  git('worktree', 'add', '-b', 'feature/login', '../shop-login')

  const fixture = await setupMockBackend()

  try {
    const { app, page } = fixture
    await waitForAppReady(fixture, 120_000)
    await answerFolderDialog(app, repo)
    const row = page.locator('.aro-chiprow').first()

    await page.locator('[data-aro-project-control]').first().click()
    await page.getByRole('menuitem', { name: 'Open a folder' }).click()
    await expect(row).toContainText('shop-api')
    const runsOn = page.locator('[data-aro-runs-on]').first()

    await runsOn.click()
    await expect(page.getByRole('menuitem', { name: 'Branch main' })).toBeVisible()
    await expect(page.getByRole('menuitemcheckbox', { name: 'Worktree' })).not.toBeChecked()
    await page.getByRole('menuitem', { name: 'Branch main' }).click()
    await page.screenshot({ path: test.info().outputPath('runs-on.png') })
    await page.getByRole('menuitem', { name: 'feature/login' }).click()
    await expect(row).toContainText('shop-login')

    await runsOn.click()
    await expect(page.getByRole('menuitem', { name: 'Branch feature/login' })).toBeVisible()
    await expect(page.getByRole('menuitemcheckbox', { name: 'Worktree' })).toBeChecked()
    await page.keyboard.press('Escape')

    await page.locator('[data-aro-panel-toggle]').first().click()
    await expect(page.locator('[data-workspace-tab]')).toHaveCount(1)
    await expect(page.locator('[data-workspace-tab="terminal"]')).toBeVisible()
  } finally {
    await fixture.cleanup()
  }
})
