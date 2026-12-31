import { execFile } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'
import { promisify } from 'node:util'

import { buildDesktopBackendEnv } from '../backend-env'
import { ARO_RUNTIME_REPOSITORY } from '../bootstrap-runner'
import { execGit } from '../no-console-git'
import { resolveInstallationLauncher } from '../updater-process'
import { hiddenWindowsChildOptions } from '../windows-child-options'

import type { UpdaterStatusWire } from './index'

export interface SourceUpdate extends UpdaterStatusWire {}

export interface SourceUpdateProbe {
  python: string | null
  git: string
  updateRoot: string
  hermesHome: string
  branch?: string
  channel?: 'main' | 'stable' | 'canary'
  force?: boolean
  cachePath?: string
  branchConfigPath?: string
}

const execute: typeof execFile.__promisify__ = promisify(execFile)

export function sourceUpdateEnvironment(updateRoot: string, hermesHome: string): NodeJS.ProcessEnv {
  const env: NodeJS.ProcessEnv = {
    ...process.env,
    ...buildDesktopBackendEnv(),
    HERMES_HOME: hermesHome,
    HERMES_INSTALL_ROOT: updateRoot
  }

  delete env.HERMES_RUNTIME_DIR

  return env
}

const FORMER_ORIGIN = /^https:\/\/github\.com\/samjuniors\/(?:olyqa|aro)(?:\.git)?\/?$/i

/**
 * The project moved to a new repository on 31 December 2026 and the old address no longer answers.
 * An engine installed before that can't learn the new one from its own update, so the app sets it.
 */
export async function followMovedRepository(git: string, root: string): Promise<boolean> {
  const origin = await execGit(git, ['-C', root, 'config', '--get', 'remote.origin.url'])

  if (!FORMER_ORIGIN.test(origin.stdout.trim())) {
    return false
  }

  const moved = `https://github.com/${ARO_RUNTIME_REPOSITORY}.git`

  return (await execGit(git, ['-C', root, 'remote', 'set-url', 'origin', moved])).code === 0
}

/** Python owns config identity and publication checks; this bridge only transports them. */
export async function readSourceUpdate(probe: SourceUpdateProbe): Promise<SourceUpdate | null> {
  // The install launcher boots PM's committed Python and dependency generation.
  // A PATH Python can import this checkout yet lack its selected dependencies.
  const managed = existsSync(path.join(probe.updateRoot, 'pm'))

  const launcher = managed
    ? resolveInstallationLauncher(probe.updateRoot, process.platform === 'win32', probe.hermesHome)
    : null

  if (managed && !launcher) {
    throw new Error('The source installation launcher is missing; repair this installation before checking updates.')
  }

  if (!managed && !probe.python) {
    throw new Error('No Python interpreter is available to check the source update channel.')
  }

  const args: string[] = [
    ...(managed
      ? ['--run-module', 'hermes_cli.source_check']
      : [
          '-c',
          // Inspect the target checkout's callable, not stderr strings or an editable
          // install elsewhere on sys.path. Exceptions inside a present probe propagate.
          'from pathlib import Path; import runpy; p = next((c for c in (Path("aro_cli/source_check.py"), Path("hermes_cli/source_check.py")) if c.is_file()), None); entry = runpy.run_path(str(p)).get("main") if p else None; entry() if callable(entry) else print("null")'
        ]),
    '--install-root',
    probe.updateRoot,
    '--home',
    probe.hermesHome,
    '--git',
    probe.git,
    ...(probe.branch ? ['--branch', probe.branch] : []),
    ...(probe.channel ? ['--channel', probe.channel] : []),
    ...(probe.force ? ['--force'] : []),
    ...(probe.cachePath ? ['--cache-path', probe.cachePath] : []),
    ...(probe.branchConfigPath ? ['--branch-config-path', probe.branchConfigPath] : [])
  ]

  const command: string = (managed ? launcher : probe.python)!
  const viaCmd: boolean = process.platform === 'win32' && /\.cmd$/i.test(command)

  // Node refuses direct .cmd execFile; shell:true interpolates untrusted branch
  // and path arguments. Keep cmd.exe's one unavoidable parse fail-closed.
  if (viaCmd && [command, ...args].some((value: string): boolean => /["%&|<>^\r\n]/.test(value))) {
    throw new Error('The source check contains an unsafe Windows command argument.')
  }

  const result: { stdout: string; stderr: string } = await execute(
    viaCmd ? (process.env.ComSpec ?? 'cmd.exe') : command,
    viaCmd
      ? ['/d', '/v:off', '/s', '/c', `""${command}" ${args.map((arg: string): string => `"${arg}"`).join(' ')}"`]
      : args,
    hiddenWindowsChildOptions({
      cwd: probe.updateRoot,
      env: sourceUpdateEnvironment(probe.updateRoot, probe.hermesHome),
      encoding: 'utf8',
      timeout: 360000,
      maxBuffer: 1024 * 1024,
      windowsVerbatimArguments: viaCmd
    })
  )

  const selection: SourceUpdate | null = JSON.parse(result.stdout) as SourceUpdate | null

  if (selection === null) {
    return null
  }

  if (typeof selection.supported !== 'boolean') {
    throw new Error('The source update check returned an invalid status.')
  }

  // The Python banner uses -1 for an available update with no exact count.
  if (selection.behind === -1) {
    selection.behind = null
  }

  return selection
}
