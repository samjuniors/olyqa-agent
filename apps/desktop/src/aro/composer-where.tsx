import { useStore } from '@nanostores/react'
import { useEffect, useMemo, useState } from 'react'
import { useInRouterContext, useNavigate } from 'react-router'

import { useLocalDeviceSwitch } from '@/app/chat/sidebar/local-device-switch'
import { filterToSessionBearingProjects } from '@/app/chat/sidebar/project-filter'
import { SETTINGS_ROUTE } from '@/app/routes'
import { $openingCloud, startCloudTask } from '@/aro/cloud-task'
import { $githubLinked, $githubRepos, connectGithub, type GithubRepos } from '@/aro/github-connect'
import {
  IconBook,
  IconBranch,
  IconCheck,
  IconCloud,
  IconExternal,
  IconFolder,
  IconFolderOpen,
  IconGit,
  IconLaptop,
  IconPlus,
  IconRefresh,
  IconTerminal
} from '@/aro/Icons'
import { $cloudChosen, $newTaskFolder, startTaskInFolder } from '@/aro/new-task-folder'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSearch,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger
} from '@/components/ui/dropdown-menu'
import type { HermesGitBranch } from '@/global'
import { useI18n } from '@/i18n'
import { sortConnectionsForDisplay } from '@/lib/connection-display'
import { isDesktopFsRemoteMode } from '@/lib/desktop-fs'
import { samePath } from '@/lib/same-path'
import { refreshRepoStatus, registerRepoStatusCwd, repoStatusForCwd, repoWorktreesForCwd } from '@/store/coding-status'
import { $newConnectionKind } from '@/store/connection-registry-state'
import { $activeConnectionId, $connectionsRegistry, selectConnection } from '@/store/connections'
import { notifyError } from '@/store/notifications'
import {
  $projects,
  $projectTree,
  listRepoBranches,
  openProjectCreate,
  pickProjectFolder,
  startWorkInRepo,
  switchBranchInRepo
} from '@/store/projects'

interface Place {
  git: boolean
  label: string
  last: number
  path: string
}

const RECENT = 5
const leaf = (path: string) => path.replace(/[/\\]+$/, '').split(/[/\\]/).pop() || path

/** A task that already started: its folder and branch are fixed. */
const isLive = (sessionId?: null | string) => Boolean(sessionId && !sessionId.startsWith('draft_'))

/** Folders you opened or worked in, newest first. Repos a disk scan merely found are not your choice, so they stay out. */
function usePlaces(): Place[] {
  const tree = useStore($projectTree)
  const projects = useStore($projects)

  return useMemo(() => {
    const out: Place[] = []

    const add = (place: Place) => {
      if (place.path && !out.some(p => samePath(p.path, place.path))) {
        out.push(place)
      }
    }

    for (const node of filterToSessionBearingProjects(tree)) {
      if (!node.archived && !node.isNoProject && node.path) {
        add({ git: Boolean(node.isAuto || node.repos.length), label: node.label, last: node.lastActive ?? 0, path: node.path })
      }
    }

    for (const p of projects) {
      const path = p.primary_path || p.folders?.[0]?.path || ''

      if (!p.archived && path) {
        add({ git: false, label: p.name || leaf(path), last: 0, path })
      }
    }

    return out.sort((a, b) => b.last - a.last)
  }, [tree, projects])
}

type GithubRepo = GithubRepos['repos'][number]

/** The repository list: everything the GitHub account can reach, then repos already on this computer. `cloud`: GitHub only. */
function RepositoryRows({
  cloud = false,
  local = [],
  onGithub,
  row
}: {
  cloud?: boolean
  local?: Place[]
  onGithub: (repo: GithubRepo) => void
  row?: (place: Place) => React.ReactNode
}) {
  const { t } = useI18n()
  const c = t.aroComposer
  const linked = useStore($githubLinked)
  const listed = useStore($githubRepos)
  const github = linked ? listed : { ready: false, repos: [] }
  const [query, setQuery] = useState('')
  const [failed, setFailed] = useState(false)
  // Tasks on another machine need the repo there; a copy made here would be out of their reach.
  const listGithub = isDesktopFsRemoteMode() && !cloud ? undefined : window.hermesDesktop?.githubRepos

  const load = () => {
    if (listGithub) {
      setFailed(false)
      $githubRepos.set(null)
      listGithub().then($githubRepos.set, error => {
        setFailed(true)
        notifyError(error, c.whereRepoFailed)
      })
    }
  }

  useEffect(() => {
    if (linked && !$githubRepos.get()?.ready) {
      load()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- ask once per open, and again once connected
  }, [linked])

  const q = query.trim().toLowerCase()
  const remote = github?.repos.filter(r => r.name.toLowerCase().includes(q)) ?? []
  const short = (name: string) => name.split('/').pop() ?? name
  // The bare name, unless two owners share it.
  const repoLabel = (name: string) => ((github?.repos.filter(r => short(r.name) === short(name)).length ?? 0) > 1 ? name : short(name))

  // OLYQA's own copy of a listed GitHub repository is that repository, not a second one.
  const mine = local.filter(
    p => p.label.toLowerCase().includes(q) && !remote.some(r => p.path.replace(/\\/g, '/').endsWith(`/olyqa-repos/${r.name}`))
  )

  return (
    <>
      <DropdownMenuSearch aria-label={c.whereSearchRepos} onValueChange={setQuery} placeholder={c.whereSearchRepos} value={query} />
      <div className="aro-where-list">
        {remote.map(repo => (
          <DropdownMenuItem className="aro-where-row" key={repo.name} onSelect={() => onGithub(repo)} title={repo.name}>
            <span className="min-w-0 flex-1 truncate">{repoLabel(repo.name)}</span>
          </DropdownMenuItem>
        ))}
        {listGithub && !github && !failed && <DropdownMenuItem className="aro-where-row" disabled>{c.whereLoading}</DropdownMenuItem>}
        {listGithub && github?.ready && !remote.length && <DropdownMenuItem className="aro-where-row" disabled>{c.whereNone}</DropdownMenuItem>}
        {listGithub && github && !github.ready && (
          <DropdownMenuItem
            className="aro-where-row"
            onSelect={() => void connectGithub()}
          >
            <IconBook size={15} />
            <span>{c.whereConnectGithub}</span>
          </DropdownMenuItem>
        )}
        {mine.length > 0 && <DropdownMenuLabel className="aro-where-head">{c.whereOnComputer}</DropdownMenuLabel>}
        {row && mine.map(row)}
      </div>
      <DropdownMenuSeparator />
      {listGithub && linked && (
        <DropdownMenuItem
          className="aro-where-row"
          onSelect={event => {
            event.preventDefault()
            load()
          }}
        >
          <IconRefresh size={15} />
          <span>{c.whereRefresh}</span>
        </DropdownMenuItem>
      )}
      {cloud ? (
        <DropdownMenuItem
          className="aro-where-row"
          onSelect={() => void window.hermesDesktop?.openExternal?.('https://github.com/codespaces')}
        >
          <IconExternal size={15} />
          <span>{c.runsCloudManage}</span>
        </DropdownMenuItem>
      ) : (
        <DropdownMenuItem className="aro-where-row" onSelect={() => openProjectCreate()}>
          <IconPlus size={15} />
          <span>{c.whereClone}</span>
        </DropdownMenuItem>
      )}
      {github?.ready && (
        <DropdownMenuItem
          className="aro-where-row"
          onSelect={() => void window.hermesDesktop?.openExternal?.('https://github.com/settings/applications')}
        >
          <IconExternal size={15} />
          <span>{c.whereGithubAccess}</span>
        </DropdownMenuItem>
      )}
    </>
  )
}

/** Claude-style "where" chip under the composer: the task's folder, and a menu to pick another. */
export function AroProjectPicker({ cwd, disabled, sessionId }: { cwd?: null | string; disabled: boolean; sessionId?: null | string }) {
  const { t } = useI18n()
  const places = usePlaces()
  const draftFolder = useStore($newTaskFolder)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [opening, setOpening] = useState('')
  const live = isLive(sessionId)
  const cloudChosen = useStore($cloudChosen) && !live
  // On GitHub's machine only a GitHub repository can be opened, never a folder of this computer.
  const cloud = useInCodespace() || cloudChosen
  const folder = live ? cwd?.trim() || '' : cloudChosen ? '' : draftFolder
  // A task on its own branch runs in a worktree inside the repo; name the repo, the branch has its own chip.
  const home = folder.replace(/[/\\]\.worktrees[/\\][^/\\]+[/\\]?$/, '')
  const current = home ? places.find(p => samePath(p.path, home)) : undefined
  const label = opening || current?.label || (home ? leaf(home) : cloud ? t.aroComposer.whereChooseRepo : t.aroComposer.whereChoose)
  const Glyph = current?.git ? IconBranch : IconFolder

  const chip = (
    <span className="aro-where-label" title={folder || undefined}>
      <Glyph size={15} />
      <span className="max-w-[14rem] truncate">{label}</span>
    </span>
  )

  // A running task stays in its folder; the chip just says where.
  if (live) {
    return (
      <span className="aro-where-chip" data-aro-project-control="" data-aro-project-selected={folder ? '' : undefined}>
        {chip}
      </span>
    )
  }

  // `target` is a GitHub clone URL or a folder. Main readies a fresh branch in OLYQA's own copy of a GitHub
  // repository, and answers null for every other folder, which the task then uses as it is.
  const choose = async (target: string, name = '') => {
    setOpen(false)
    setOpening(name && t.aroComposer.whereOpening(name))

    try {
      const github = isDesktopFsRemoteMode() ? null : await window.hermesDesktop?.openGithubRepo?.(target)

      await startTaskInFolder(github?.repoPath ?? target, github?.path)
    } catch (error) {
      notifyError(error, name ? t.aroComposer.whereOpenFailed(name) : t.aroComposer.whereChoose)
    } finally {
      setOpening('')
    }
  }

  const row = (place: Place) => (
    <DropdownMenuItem className="aro-where-row" key={place.path} onSelect={() => void choose(place.path)} title={place.path}>
      {place.git ? <IconBranch size={15} /> : <IconFolder size={15} />}
      <span className="min-w-0 flex-1 truncate">{place.label}</span>
      {home && samePath(place.path, home) ? <IconCheck className="aro-where-check" size={14} /> : null}
    </DropdownMenuItem>
  )

  const q = query.trim().toLowerCase()
  const found = q ? places.filter(p => p.label.toLowerCase().includes(q) || p.path.toLowerCase().includes(q)) : []
  const folders = places.filter(p => !p.git)
  const repos = places.filter(p => p.git)
  const none = <DropdownMenuItem className="aro-where-row" disabled>{t.aroComposer.whereNone}</DropdownMenuItem>

  return (
    <DropdownMenu
      onOpenChange={next => {
        setOpen(next)
        setQuery('')
      }}
      open={open}
    >
      <DropdownMenuTrigger asChild>
        <button
          aria-label={`${cloud ? t.aroComposer.whereChooseRepo : t.aroComposer.whereChoose}: ${label}`}
          className="aro-where-chip"
          data-aro-project-control=""
          data-aro-project-selected={folder ? '' : undefined}
          disabled={disabled || Boolean(opening)}
          type="button"
        >
          {chip}
          <svg aria-hidden="true" className="aro-model-caret" height="12" viewBox="0 0 12 12" width="12">
            <path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeLinecap="round" strokeWidth="1.4" />
          </svg>
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="aro-where-menu" side="bottom" sideOffset={6}>
        {!cloud && <DropdownMenuSearch onValueChange={setQuery} placeholder={t.aroComposer.whereSearchPlaces} value={query} />}
        {cloud ? (
          <RepositoryRows cloud onGithub={repo => void startCloudTask(repo.name)} />
        ) : q ? (
          found.length ? found.map(row) : none
        ) : (
          <>
            <DropdownMenuLabel className="aro-where-head">{t.aroComposer.whereRecent}</DropdownMenuLabel>
            {places.length ? places.slice(0, RECENT).map(row) : none}
            <DropdownMenuSeparator />
            <DropdownMenuSub>
              <DropdownMenuSubTrigger className="aro-where-row">
                <IconFolder size={15} />
                <span className="flex-1">{t.aroComposer.whereFolders}</span>
              </DropdownMenuSubTrigger>
              <DropdownMenuSubContent className="aro-where-menu">{folders.length ? folders.map(row) : none}</DropdownMenuSubContent>
            </DropdownMenuSub>
            <DropdownMenuSub>
              <DropdownMenuSubTrigger className="aro-where-row">
                <IconBranch size={15} />
                <span className="flex-1">{t.aroComposer.whereRepos}</span>
              </DropdownMenuSubTrigger>
              <DropdownMenuSubContent className="aro-where-menu">
                <RepositoryRows local={repos} onGithub={repo => void choose(repo.url, repo.name)} row={row} />
              </DropdownMenuSubContent>
            </DropdownMenuSub>
            <DropdownMenuItem
              className="aro-where-row"
              onSelect={() =>
                void pickProjectFolder().then(dir => {
                  if (dir?.trim()) {
                    void choose(dir.trim())
                  }
                })
              }
            >
              <IconFolderOpen size={15} />
              <span>{t.aroComposer.whereOpen}</span>
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/** A codespace is saved as an SSH connection; `electron/github-codespace.ts` names its host. */
const isCodespace = (c?: { host?: string }) => Boolean(c?.host?.startsWith('olyqa-cs-'))

function useInCodespace(): boolean {
  const registry = useStore($connectionsRegistry)
  const activeId = useStore($activeConnectionId)

  return isCodespace(registry?.connections.find(c => c.id === activeId))
}

const KIND_ICON = { cloud: IconCloud, local: IconLaptop, remote: IconCloud, ssh: IconTerminal } as const

/** "Runs on": this computer, or a saved remote / SSH / cloud OLYQA. */
export function AroRunsOn({ disabled, sessionId }: { disabled: boolean; sessionId?: null | string }) {
  return useInRouterContext() ? <RunsOnMenu disabled={disabled} live={isLive(sessionId)} /> : null
}

/** Branch and Worktree for the next task. Nothing outside a Git repository. */
function BranchRows({ folder }: { folder: string }) {
  const { t } = useI18n()
  const c = t.aroComposer
  const status = useStore(repoStatusForCwd(folder))
  const worktrees = useStore(repoWorktreesForCwd(folder))
  const [branches, setBranches] = useState<HermesGitBranch[] | null>(null)
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const main = worktrees.find(w => w.isMain)?.path || folder
  const inWorktree = !samePath(main, folder)

  useEffect(() => registerRepoStatusCwd(folder), [folder])

  if (!status?.branch) {
    return null
  }

  const run = (change: () => Promise<void>) => {
    setBusy(true)
    void change()
      .catch(error => notifyError(error, c.runsBranchFailed))
      .finally(() => setBusy(false))
  }

  const checkout = (branch: HermesGitBranch) =>
    run(async () => {
      // Git allows a branch in one folder only: work where it already is.
      if (branch.worktreePath) {
        await startTaskInFolder(main, branch.worktreePath)
      } else {
        await switchBranchInRepo(folder, branch.name)
        await refreshRepoStatus(folder)
      }
    })

  const toggleWorktree = () =>
    run(async () => {
      if (inWorktree) {
        return startTaskInFolder(main)
      }

      const name = `task-${Date.now().toString(36)}`
      const tree = await startWorkInRepo(main, { base: status.branch ?? undefined, branch: `olyqa-${name}`, name })

      if (tree) {
        await startTaskInFolder(main, tree.path)
      }
    })

  const q = query.trim().toLowerCase()
  const found = branches?.filter(b => b.name.toLowerCase().includes(q))

  return (
    <>
      <DropdownMenuSeparator />
      <DropdownMenuSub
        onOpenChange={open => {
          if (open) {
            setQuery('')
            listRepoBranches(folder).then(setBranches, error => {
              setBranches([])
              notifyError(error, c.runsBranchFailed)
            })
          }
        }}
      >
        <DropdownMenuSubTrigger className="aro-where-row">
          <IconGit size={15} />
          <span className="flex-1">{c.runsBranch}</span>
          <span className="max-w-[9rem] truncate text-aro-ink-3">{status.branch}</span>
        </DropdownMenuSubTrigger>
        <DropdownMenuSubContent className="aro-where-menu">
          <DropdownMenuSearch onValueChange={setQuery} placeholder={c.whereSearch} value={query} />
          <div className="aro-where-list">
            {found?.map(branch => (
              <DropdownMenuItem
                className="aro-where-row"
                disabled={busy}
                key={branch.name}
                onSelect={() => branch.name !== status.branch && checkout(branch)}
                title={branch.name}
              >
                <span className="min-w-0 flex-1 truncate">{branch.name}</span>
                {branch.name === status.branch ? <IconCheck className="aro-where-check" size={14} /> : null}
              </DropdownMenuItem>
            ))}
            {!found?.length && <DropdownMenuItem className="aro-where-row" disabled>{found ? c.whereNone : c.whereLoading}</DropdownMenuItem>}
          </div>
        </DropdownMenuSubContent>
      </DropdownMenuSub>
      <DropdownMenuItem
        aria-checked={inWorktree}
        className="aro-where-row"
        disabled={busy}
        onSelect={event => {
          event.preventDefault()
          toggleWorktree()
        }}
        role="menuitemcheckbox"
      >
        <IconBranch size={15} />
        <span className="flex-1">{c.runsWorktree}</span>
        <span aria-hidden="true" className="aro-where-switch" data-on={inWorktree ? '' : undefined} />
      </DropdownMenuItem>
    </>
  )
}

function RunsOnMenu({ disabled, live }: { disabled: boolean; live: boolean }) {
  const { t } = useI18n()
  const navigate = useNavigate()
  const registry = useStore($connectionsRegistry)
  const activeId = useStore($activeConnectionId)
  const { dialog, request } = useLocalDeviceSwitch()
  const connections = useMemo(() => sortConnectionsForDisplay(registry?.connections ?? []), [registry?.connections])
  const active = connections.find(c => c.id === activeId)
  const kind = active?.kind ?? 'local'
  const cloudChosen = useStore($cloudChosen) && !live
  const inCloud = isCodespace(active) || cloudChosen
  const opening = useStore($openingCloud)
  const folder = useStore($newTaskFolder)
  const Glyph = opening || inCloud ? IconCloud : (KIND_ICON[kind] ?? IconLaptop)
  const kindLabel = opening ? t.aroComposer.whereOpening(opening) : inCloud ? t.aroComposer.runsCloud : kind === 'local' ? t.settings.connections.kindLocal : active?.label || t.settings.connections.kindRemote
  const manage = () => navigate(`${SETTINGS_ROUTE}?tab=gateway&page=devices`)

  const addSsh = () => {
    $newConnectionKind.set('ssh')
    manage()
  }

  const choose = async (id: string) => {
    const connection = connections.find(c => c.id === id)
    $cloudChosen.set(false)

    if (!connection || id === activeId) {
      return
    }

    if (connection.kind === 'local' && !(await request({ connectionId: id, label: connection.label, replaceCenter: true }))) {
      return
    }

    await selectConnection(id).catch(error => notifyError(error, t.profiles.switchConnectionFailed(connection.label)))
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button aria-label={`${t.aroComposer.runsOn}: ${kindLabel}`} className="aro-where-chip" data-aro-runs-on="" disabled={disabled || Boolean(opening)} type="button">
            <span className="aro-where-label">
              <Glyph size={15} />
              <span className="max-w-[10rem] truncate">{kindLabel}</span>
            </span>
            <svg aria-hidden="true" className="aro-model-caret" height="12" viewBox="0 0 12 12" width="12">
              <path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeLinecap="round" strokeWidth="1.4" />
            </svg>
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="aro-where-menu" side="bottom" sideOffset={6}>
          <DropdownMenuLabel className="aro-where-head">{t.aroComposer.runsOn}</DropdownMenuLabel>
          {/* Codespaces are saved connections too; the Cloud row stands for all of them. */}
          {(connections.length ? connections.filter(c => !isCodespace(c)) : [{ id: '', kind: 'local' as const, label: t.settings.connections.kindLocal }]).map(c => {
            const Icon = KIND_ICON[c.kind] ?? IconLaptop
            // Until a connection is published, the task runs here.
            const chosen = !inCloud && (active ? c.id === activeId : c.kind === 'local')

            return (
              <DropdownMenuItem className="aro-where-row" key={c.id || 'local'} onSelect={() => void choose(c.id)}>
                <Icon size={15} />
                <span className="min-w-0 flex-1 truncate">{c.kind === 'local' ? t.settings.connections.kindLocal : c.label}</span>
                {chosen ? <IconCheck className="aro-where-check" size={14} /> : null}
              </DropdownMenuItem>
            )
          })}
          {window.hermesDesktop?.openCodespace && (!live || inCloud) && (
            <DropdownMenuItem className="aro-where-row" onSelect={() => !live && $cloudChosen.set(!isCodespace(active))}>
              <IconCloud size={15} />
              <span className="flex-1">{t.aroComposer.runsCloud}</span>
              {inCloud ? <IconCheck className="aro-where-check" size={14} /> : null}
            </DropdownMenuItem>
          )}
          <DropdownMenuItem className="aro-where-row" onSelect={addSsh}>
            <IconPlus size={15} />
            <span>{t.aroComposer.runsAddSsh}</span>
          </DropdownMenuItem>
          <DropdownMenuItem className="aro-where-row" onSelect={() => manage()}>
            <IconTerminal size={15} />
            <span>{t.aroComposer.runsOther}</span>
          </DropdownMenuItem>
          {!live && folder && !cloudChosen ? <BranchRows folder={folder} /> : null}
        </DropdownMenuContent>
      </DropdownMenu>
      {dialog}
    </>
  )
}
