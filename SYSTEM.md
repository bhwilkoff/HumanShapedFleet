# One system for many apps

The design that BUILD.md's decisions ask for. BUILD.md is what the owner decided; this file is how it is built; LOOP.md is the log. Written December 22, 2026. Mechanisms are quoted from the Claude Code docs (code.claude.com: hooks, sub-agents, skills, plugins/loading, plugins/manifest-reference) as read that day. Anything not confirmed there is marked **verify**, and its work package must prove it before relying on it.

## 1. Where each thing lives

A fact, a rule, or a mechanism has one home. Every other place points to it by name and never restates it.

| Level | Holds | Never holds | Reaches a session by |
|---|---|---|---|
| **User** (`~/.claude/CLAUDE.md`, `~/.claude/settings.json`, `~/.humanshaped/fleet/`, `~/.device-lease/`, `~/.device-bench.json`) | The owner's working rules for every project; permissions; this machine's facts (bench devices, limits, where the fleet checkout is); live leases and the session registry | App facts; how-to knowledge | Loaded by Claude Code on this machine only. Private, in no repository |
| **`fleet` plugin** (new, in the owner's marketplace) | Everything that must *happen* the same way in every repository: hooks, fixed-model agents, and the commands `/fleet:brief`, `/fleet:ship`, `/fleet:cleanup`, `/fleet:upstream` | Rules as prose (a guard's refusal message is the rule's only wording outside the user file); app or machine facts | Installed once at user scope, so every folder on the machine has the same copy; cloud sessions get it through the account's plugin sync |
| **Skill plugins** (the seven existing) | How-to knowledge: lessons from shipped apps | Rules, enforcement, app facts | Same channel as the `fleet` plugin, scoped per app (section 9) |
| **Template** | The source of all plugin content (`.claude/skills/`, new `fleet-plugin/`); shared docs and tools (the `synced` class); the starting files of a new app (`seeded`) | The owner's personal rules; any one app's facts | Plugin build, sync pull requests, or copy at app creation (section 7) |
| **Fleet kit** (the template's `fleet-plugin/kit/`) | The tools that read every app (`collect.py`, `live.py`, `pathway.py`), the one that writes (`sync_apps.py`), and the page, for this fleet and anyone else's | A fleet's apps, data, or words | Reusable workflows; `tools/_kit.py` here; `/fleet:new` for a new fleet |
| **Fleet** (this repository) | The list of apps (`fleet.json`); cross-app state (hand-offs, rollouts, usage); the merge policy | Rules for working inside an app; copies of app files | The page; `live.py`, called by the session brief |
| **App** | Its own facts: `AGENTS.md` (what it is, platforms, bench keys, version file, rules true only here), state files, `DECISIONS.md`, `PARITY.md`, `PROMOTION.md`, `VERSIONS.json`, skills that exist only for it | Shared rules, shared hooks, copies of plugin skills | Read from the checkout, made current at session start |

Three consequences:

1. **Shared instructions become one synced file.** `docs/AGENT-RULES.md` in the template holds the method any builder using the template follows (the order of a change, documentation in the same change, parity, the test standard's paragraph). It is in the `synced` class with `add_missing: true`, so the existing sync carries it with no new mechanism. Each app's `CLAUDE.md` imports it; each `AGENTS.md` shrinks to app facts and one line naming it. The 70-row skill table leaves `AGENTS.md`: the listing carries triggers again.
2. **The user file and `AGENT-RULES.md` do not overlap.** The user file is how the owner wants work done on this machine (asking, devices, reporting). `AGENT-RULES.md` is the method. Cloud sessions see only the second, which is right: they run unattended and touch no device.
3. **Per-project memories keep project facts only.** A memory that restates a user-level rule is removed (backed up first). The three conflicting model memories go; the user file and the model guard govern.

## 2. Session start

The owner opens a folder and runs `claude`. Nothing else is asked of them. The `fleet` plugin's `SessionStart` hook runs `scripts/brief.py` and its standard output becomes context (docs: plain stdout on exit 0 is added to context; capped at 10,000 characters; the prompt waits for synchronous SessionStart hooks). The brief is at most 40 lines and 2,500 characters, and 8 lines when `source` is `compact`.

**Order of work, with a hard budget of 4 seconds:**

1. **Register** this session in `~/.humanshaped/fleet/sessions/<session_id>.json` (folder, branch, process, start time, model from the hook input). `SessionEnd` removes it; an entry whose process is gone is ignored. Claude Code's own `~/.claude/sessions/*.json` (read only) adds the sessions that have no entry, such as those started before the plugin; either kind in the folder stops the fast-forward. The hook input at SessionStart often names no model (observed on 2.1.356), so the first later guard or `Stop` hook records it.
2. **Fetch** `origin` if the last fetch is older than 5 minutes, with a 3-second limit, no credential prompt, and the process killed at the limit. Offline or slow is not an error: the brief says "Offline: state as of 2:10 PM" and continues from local refs. It never retries inside the hook; `/fleet:brief` reruns it on request.
3. **Make the checkout current.** Clean tree, on the default branch, and behind: fast-forward only, and say so. Dirty tree or another branch: change nothing, print "behind main by N", and read state files from `origin/<branch>` with `git show`, so the brief is never older than the last fetch.
4. **Print**, in this order, one line each unless noted:
   - Repository, branch, ahead and behind, uncommitted files, when fetched.
   - **Other sessions**: registry entries and `git worktree list` for this repository first, then other repositories by name. Two sessions in one folder is said plainly.
   - **Leases**: every live file in `~/.device-lease/` (holder, task, expiry). Mac resources appear here because the Mac harness (slot M) uses the same folder. Free bench devices are listed as free, so "unleased means yours" is visible.
   - **Usage**: the latest weekly reading and its reset time from `~/.humanshaped/fleet/usage-latest.json`.
   - **Session model**, with a note only when it is not Sonnet (section 3).
   - **Next work** (up to 5 lines): from the app's own state files at the fetched commit (in the template, never a new app's unfilled starting file), plus failing checks on the head commit, open pull requests by tier (saying when their checks failed or were not read), the owner's hand-offs, and the version pathway's next step (section 8), read from the last collection and dated, because computing it takes more GitHub calls than the brief has time for.
   - **Guard errors** since the last session, if any.

**One parser.** `tools/statefiles.py` in this repository stays the only reader of state files. The brief calls `<fleet checkout>/tools/live.py --app <id> --brief` (path from `~/.humanshaped/fleet/config.json`) inside the budget. `live.py` runs the page's rules over the local, just-fetched refs, and adds GitHub facts through REST with a 2-second limit, skipped when offline. Where there is no fleet checkout (a cloud session, a stranger using the template), the brief prints the state file's current-state section and nothing fleet-specific. Opened in this repository, the brief is `live.py --all`: every app's line from live refs.

**The page stops carrying status into sessions.** Copy prompt becomes the same fixed text for every app at every moment (it tells a session to act on its brief). The page still shows collected status, labeled with its collection time, for reading in a browser.

## 3. Models: fixed agents and the guard

The rule (BUILD.md): Sonnet runs sessions and builds; Opus designs and takes a bug that survived two fixes; Fable one at a time; a small model reads logs; a launch naming no model is blocked.

**Agents** are Markdown files in the plugin's `agents/`, named `fleet:<name>`. Docs: a definition's `model` and `effort` apply unless the launch passes its own `model`; plugin agents do not support `hooks`, `mcpServers`, or `permissionMode`; a project's `.claude/agents/` file of the same name wins, so no app defines these names.

| Agent | Model | Effort | For |
|---|---|---|---|
| `fleet:builder` | sonnet | medium | Building from a written spec; mechanical changes across files |
| `fleet:device` | sonnet | medium | A device pass under a lease, ending in evidence (section 8) |
| `fleet:reviewer` | sonnet | high | Reading a diff against MERGE-POLICY.md or a spec; no edits |
| `fleet:designer` | opus | high | Design, architecture, a plan others will build |
| `fleet:debugger` | opus | high | A bug that survived two fixes; the brief must cite both |
| `fleet:deep` | fable | high | One hard task; never launches agents itself |
| `fleet:logs` | haiku | low | Reading logs and CI output; returns a summary; no Skill tool |

**The guard** is a `PreToolUse` hook matched on `Agent` (docs: `tool_input` carries `prompt`, `description`, `subagent_type`, `model`; hooks also fire inside subagents with `agent_id` and `agent_type`). `scripts/agent_guard.py` denies with `permissionDecision: "deny"` and a reason that names the fix, when:

1. `model` is absent and `subagent_type` is not an agent whose definition fixes a model. It resolves the definition from the plugin, user, and project agent folders. `inherit` counts as no model.
2. `subagent_type` is `fork` and the session's model is not Sonnet or Haiku, because a fork always inherits. The session's model comes from the registry, written at SessionStart and updated by a `PostModelSwitch` hook (**verify** the event's input fields).
3. The resolved model is Fable and a Fable agent is live on this machine, or it is Opus and the live count is at the limit. Limits are in `~/.humanshaped/fleet/config.json` (default Fable 1, Opus 3). Live agents are counted in `~/.humanshaped/fleet/agents/`, written by `SubagentStart` and cleared by `SubagentStop`, with a time limit on stale entries (**verify** how a launch's model reaches `SubagentStart`; if it does not, the guard writes a claim keyed by `tool_use_id`).
4. The launch comes from inside `fleet:deep` or any Fable agent.

The guard cannot choose the main session's model. `~/.claude/settings.json` keeps `"model": "sonnet"`, and the brief says so when a session starts on anything else. Effort becomes a real control through the agent files; no launch sets it by hand.

**Usage limits.** A loop reads the usage file before each tick. On a limit error it schedules one tick just after the reset time and says that clock time; it never polls. This paragraph is the design; the wording lives in the `autonomous-loop-cadence` skill.

## 4. Hooks

All in the plugin's `hooks/hooks.json` (docs: a top-level `"hooks"` wrapper; scripts addressed by `${CLAUDE_PLUGIN_ROOT}`; plugin hooks merge with user and project hooks). Scripts live in `scripts/`, not `bin/`, because the account's plugin sync refuses a plugin with a `bin/` folder.

| Event, matcher | Script | Does |
|---|---|---|
| `SessionStart` | `brief.py` | Section 2 |
| `SessionEnd` | `brief.py --end` | Removes the registry entry |
| `PreToolUse`, `Agent` | `agent_guard.py` | Section 3 |
| `SubagentStart`, `SubagentStop` | `agent_guard.py --count` | Live agent count |
| `PreToolUse`, `Bash` | `device_guard.py` | Below |
| `PreToolUse`, `Bash` | `wait_guard.py` | Denies a wait with no deadline, a wait over two hours, and a server or watcher nothing ends |
| `SessionStart`; `PostToolUse` and `PostToolUseFailure`, `Bash` | `leftovers.py --start`, `--ran` | Records what each command leaves running, and which agent ran it |
| `SubagentStart`; `SubagentStop` | `leftovers.py --agent-start`, `--agent-stop` | Tells agents not to wait idle; asks once about what is still running, then stops only the processes recorded as that agent's |
| `Stop` | `leftovers.py --turn` | Names background work listed for over an hour. A hook cannot tell whether it is alive or clear it; the main session uses TaskStop |
| `SessionEnd` | `leftovers.py --end` | When Claude Code has exited, stops only the processes it recorded, five at most. Anything else that looks left is listed in the next brief. `/fleet:cleanup` does the same after a crash |
| `PreToolUse`, `Bash` | `push_guard.py` | Denies a `git push` of a commit whose local checks have not passed, in a repository that has `tools/preflight.json`. `python3 tools/preflight.py` runs them; the practice is the template's `docs/BEFORE-YOU-PUSH.md` |
| `PreToolUse`, `Bash`, `Write`, `Edit` | `ship_guard.py` | Denies a store submission or release with no ship record, and writing a record by hand (section 8) |
| `PostToolUse`, `AskUserQuestion` | `ship_guard.py --answer` | Records the owner's "Ship <version>" answer when every check holds |
| `SessionStart`; `ConfigChange` | `ship_guard.py --settings` | Remembers the hooks in the settings files; blocks a reload that would change them mid-session |

**`device_guard.py`** generalizes the one guard that exists today in a single app:

- Denies booting or creating a simulator or emulator, and an `xcodebuild` aimed at a simulator, when `config.json` says `"simulators": "never"`. That file exists only on the owner's machine, so cloud CI is unaffected.
- Denies a command that addresses a bench device (serials and identifiers from `~/.device-bench.json`) when this session holds no lease for it, and names the lease command. A personal phone listed as `"never": true` is always denied.
- Adds the matching section of the app's `docs/DEVICE-HARNESSES.md` as context before a device command, once per section per session.
- Slot M adds its rules here (window focus, Chrome profile, sound).

**Rules for every guard.** It may deny or add context and never returns `allow`. It reads standard input and local files and writes only under `~/.humanshaped/fleet/`. It uses no network. It finishes in under 200 ms. If it crashes it exits 0, logs one line, and the next brief reports it, so a broken guard never stops all work unseen. Each deny rule has a test that fails when the rule is removed. A hook's deny beats a permission allow, so the stale simulator approvals in three apps' settings stop mattering the day the plugin is installed; removing them is still the owner's pull request.

**What stays out of the plugin:** permission settings (the owner's), the Git pre-commit secret check (it is Git's, already per repository), and anything one app needs alone.

## 5. Slots filled by separate research

**Slot M: the Mac and Chrome harness.** Must provide: (a) lease names for Mac resources in `~/.device-lease/`, so the brief and the guard need no change; (b) capture of one window while it is behind others; (c) a Chrome it can drive without taking focus or blocking the owner's own Chrome; (d) a load check before heavy work; (e) a record of what was seen, in the evidence format of section 8; (f) screen recordings usable as promotion video. It plugs into `device_guard.py`, `fleet:device`, and `VERSIONS.json`.

**Slot T: the test standard.** Must provide: (a) how a test states what it measures and what would be done if it failed; (b) the proof that it can fail; (c) a checker that runs in CI and locally; (d) the order of a loop report (people-visible change first). It plugs into one paragraph of `AGENT-RULES.md`, a column of the page's standards grid, and the "built" stage of section 8.

## 6. The merge policy changes

MERGE-POLICY.md today makes every hook and every settings file the owner's. The owner has since allowed the fleet to carry safety hooks, fixed-model agents, and shared instructions after a Claude review. The amendment:

- **`fleet-plugin/**` in the template is the Claude tier, never automatic.** Added checklist questions: every deny rule has a failing-when-removed test in the same diff; no guard returns `allow`; no network call; writes stay under the state folder; an agent file's model is one of the four names.
- **`.claude/settings.json` is read by key.** A diff confined to `hooks`, `enabledPlugins`, and `extraKnownMarketplaces` is the Claude tier. A diff that touches `permissions` or any other key is asked about first, then Claude merges it. `tools/tiers.py` gains this one content rule; every other rule stays path-based.
- **Removing an app's old `.claude/hooks/` file** that the plugin replaces is the Claude tier, when the same diff removes its settings entry.
- While the owner works in Ear Drama, a session asks about each of these there first, then merges it.

## 7. How a change reaches every app, and how the template changes

| What changed | Where it is edited | Channel | When a session has it |
|---|---|---|---|
| The owner's rule | User file | None needed | Next session on this machine |
| A skill, agent, hook, or command | Template (`.claude/skills/`, `fleet-plugin/`), by pull request | Build on merge into the marketplace repository; version goes up only when content changed | Next session after the marketplace's auto-update; cloud at next session |
| A shared doc or tool, `AGENT-RULES.md` | Template, by pull request | `sync_apps.py`: one pull request per app, automatic or Claude tier | When merged; the local checkout at next session start (fast-forward) |
| Which plugins an app loads | `fleet.json` (`plugins` per app) | A generated pull request to the app's `enabledPlugins` | When merged |
| One change every app must make by hand | A rollout issue here, one box per app | Sessions tick boxes with their pull requests | Per app |
| An app's own fact | The app | None | At once |

Facts from the docs that this depends on: a plugin whose manifest pins `version` stays on the cached copy until the string changes, so the build's bump is what releases a change; auto-update is off by default for a marketplace like this one and is turned on with `autoUpdate` on its `extraKnownMarketplaces` entry; updates land on disk some minutes into a session and load at the next start or `/reload-plugins`. The build moves from daily to on-merge so the wait is minutes. Because the plugin is installed once at user scope, apps cannot hold different versions of a guard.

**How the template changes.**

1. Every template change is a pull request from a worktree branch, never a direct push from an app session. The registry shows when two sessions are in the template.
2. A lesson learned in an app goes up in the same session: `/fleet:upstream` opens the template pull request (Claude tier) and leaves the app's copy alone. The page's upstream candidates become the template's own next-work items, so they have an owner: the next template session.
3. A change to a `seeded` file reaches only new apps. If existing apps should follow, it ships with a rollout issue.
4. The template's own settings register the marketplace and enable the plugins, so a new app starts on this system and not the old one. Its `AGENTS.md` follows the same size rule as an app's.
5. GarageDoor and ACR Helper join `fleet.json` as `kind: "tool"`: the plugin already reaches them; sync updates only files they hold, plus `AGENT-RULES.md`; the standards grid shows fewer columns.

## 8. The version pathway

One path per version: **idea, built, seen on a device, test build, store, announced.** A version's stage is computed, never typed: it is the furthest stage with evidence, and every stage without it is marked, so a missing idea line hides nothing measured after it. A source that could not be read is "not measured", never an absence. Most evidence is already measurable, so it is measured and not recorded twice.

| Stage | Evidence | Read from |
|---|---|---|
| Idea | A dated line saying what and why | The app's state file or `DECISIONS.md` |
| Built | The version in `version_file` on main, build and test checks passing (data jobs do not count), slot T satisfied | Git and GitHub |
| Seen on a device | One record per platform the version ships on: device key, build, commit, date, artifact | `VERSIONS.json`, written by the harness (`fleet:device`, slot M) |
| Test build | The build exists in TestFlight or Play internal testing | Store tools already in the app |
| Store | The owner's answer to `/fleet:ship`, then submitted, in review, released | Ship record; public store lookup |
| Announced | A row in `PROMOTION.md`'s Announced table, or "not announced, on purpose" | `tools/promotion.py` |

`VERSIONS.json` in the app holds only what nothing else can show: the seen records, the written reasons, and a copy of the ship record (format: the top of `tools/pathway.py`). Agents write it and the page is public, so the page publishes only known platforms and device kinds, dates, and commits found in the repository, and links to the file for the rest. `tools/pathway.py` here computes every app's stage for the page and the brief ("1.3.13: built; not yet seen on iPhone or Apple TV").

**Gates.**

- No test build without a seen record for each platform in it, at that commit or a later one whose diff is docs only. A platform that cannot be seen needs a written reason in `VERSIONS.json`, which the page links to and does not quote.
- **Ship.** `/fleet:ship` asks the owner one multiple-choice question that names the app and version. The answer writes `~/.humanshaped/fleet/ship/<app>-<version>.json` only with no `agent_id`, an entry point other than `sdk-cli`, no timeout marker, the guard's own question word for word, and the exact "Ship <version>" label. Without a record for the version, `ship_guard.py` denies the fleet's store tools when they submit or release, and `gh workflow run` of a workflow that would (`appstore-submit.yml`, `appstore-build*.yml` when it submits, `play-release.yml` to production, `windows-store.yml` when it publishes), read with the defaults in the app's own copy. Builds, TestFlight, Play's test tracks, `git`, and the rest of `gh` are never denied. One record covers submission and release on every store for that version, and nothing after it.
- **Announce.** `/fleet:ship` also prepares the promotion kit at the store stage: release notes, real screenshots and a short video from the harness, and a press page built from facts with the owner's slots left empty and visibly marked. The stage closes only with the owner's own dated words or their "not announced, on purpose". No agent text fills a slot.

**What the ship record is.** The owner chose this on December 22, over Touch ID, knowing its limits. A typed "ship" was the first design, but `UserPromptSubmit` also fires for scheduled prompts, agent reports, and other sessions' messages, with nothing to tell them apart. The dialog stops accidents, timeouts, subagents, loops, and `-p` runs. A script acting as permission host, a hook on disk before the session began, or an agent pressing Enter in a terminal it started can still answer it, and a workflow started another way (`gh api`, a tag) is not seen. It is not proof against an agent that sets out to fake it, and nothing may describe it as such.

## 9. A shorter skill listing

Measured December 22: after the setup fix the listing is about 89,000 characters per session, and likely per subagent, with most descriptions cut to about 270 characters. The owner's 83 skills carry 68,010 characters of description (median 847; 81 are over 400). Docs: the listing always holds every name; descriptions are dropped least-used first when over `skillListingBudgetFraction`; each entry is capped by `skillListingMaxDescChars` (default 1,536); `skillOverrides` does not apply to plugin skills.

1. **Load fewer plugins per app.** `enabledPlugins` merges by key and a project's value beats the user's. Set the ten Apple topic bundles, `all-ios-skills`, `app-tv`, `app-learning`, and `app-social` to `false` at user level, and `true` in the settings of the apps that need them, generated from `fleet.json`. A web-only repository then lists no Apple skills. The old `all-ios-skills` duplicates the topic bundles by name; keep one.
2. **Write shorter descriptions at the source.** Each owner skill: at most 300 characters, the first sentence saying when to use it, then its trigger words. The inventory ("Carries...") moves into the skill body, which loads only on use. 83 skills at 300 is about 25,000 characters, down from 68,010.
3. **Fold reference skills into their parent.** Skills that say "consult after" another skill become files inside that skill, removing entries.
4. **Cap every entry** with `skillListingMaxDescChars` near 320, so other authors' skills are held to the same length, and lower the budget fraction to the smallest value at which no description is dropped.
5. **Agents that need no skills** (`fleet:logs`, `fleet:reviewer`) omit the Skill tool. **Verify** by measurement that this removes the listing from their context.

Targets, measured with the same fresh-session method as the setup report: at most 40,000 characters in an Apple app and 25,000 elsewhere, every listed skill with a description, and trigger accuracy no lower than before on a fixed set of 20 prompts (`claude plugin eval` with a Skill-tool grader).

## 10. Build list

Each package can be built alone. "Check" is a test that fails today or would fail if the work were wrong.

| # | Package | Files | Model | Check that could fail | Needs |
|---|---|---|---|---|---|
| 1 | Plugin shell and build | Template `fleet-plugin/` (manifest, empty `hooks.json`, one agent); marketplace `groups.json`, build script, on-merge workflow; user settings `autoUpdate` | Sonnet | `claude plugin validate --strict` passes; a fresh `claude -p` session lists `fleet:builder`; changing an agent file bumps the version and leaving it alone does not | None |
| 2 | Session brief | `fleet-plugin/scripts/brief.py`; here `tools/live.py`, tests | Sonnet | With `origin` set to an unroutable address the brief returns in under 4 s and says offline; with a remote one commit ahead and a clean tree the checkout fast-forwards and the first next-work line is the new commit's; with a dirty tree nothing moves and it says behind by 1; output under 2,500 characters; a second session in the folder lists the first | 1 to deliver |
| 3 | Agents and model guard | `fleet-plugin/agents/*.md`, `scripts/agent_guard.py`, tests | Sonnet; Opus reviews the guard | Fed hook input: no model on `general-purpose` is denied; `fleet:builder` passes; a second Fable is denied while one is live; `fork` from an Opus session is denied; malformed input exits 0 and logs. Live: a `claude -p` run asked to launch an unnamed agent shows the refusal | 1 to deliver |
| 4 | Device guard and bench | `fleet-plugin/scripts/device_guard.py`, tests; `~/.device-bench.json`, `config.json` (local) | Sonnet | The existing guard's cases pass unchanged; a simulator boot is denied with the config present and allowed without it; a device command is denied without a lease and allowed with one; each rule's test fails when the rule is deleted | 1 to deliver |
| 5 | Merge policy for guards | Here `MERGE-POLICY.md`, `tools/tiers.py`, tests; template mirror in `template_sync.json` | Opus writes the policy; Sonnet the code | A diff touching `permissions` is the owner's; one touching only `hooks` or `enabledPlugins` is Claude's; `fleet-plugin/` is never automatic; the mirror test still passes | None |
| 6 | Shared instructions | Template `docs/AGENT-RULES.md`, thinned `AGENTS.md`, `tools/test_agent_files.py`, sync manifest; one pull request per app | Opus splits the text; Sonnet opens the pull requests | Test fails if an `AGENTS.md` exceeds 8,000 bytes, shares a line of 60 or more characters with `AGENT-RULES.md`, or permits booting a simulator; bytes loaded at start per app are at most half of the December 22 figures | 5 |
| 7 | Shorter skill listing | Template skill descriptions and folded skills; `fleet.json` `plugins` per app; generated settings pull requests; user settings | Sonnet | Length test (300 characters, starts with when to use); fresh-session listing within the targets of section 9 with no bare names; trigger eval not below baseline | 5 for the pull requests |
| 8 | Page carries no status into sessions | `fleet.js`, tests | Sonnet | The copied prompt is byte-identical across two different data fixtures and across apps apart from the app's name | None |
| 9 | Fleet joins the system | `fleet.json` (two tools added), `tools/standards.py`; a rollout issue: remove old session hooks, stale skill copies, old lease tool copy; local checkouts made current | Sonnet | Collector dry run shows ten entries and no errors; no app holds `.claude/hooks/session-start.sh`; `sync_apps.py --dry-run` shows nothing behind; every local checkout is clean and 0 behind | 2, 4, 5, 6 |
| 10 | Version pathway | Here `tools/pathway.py`, tests, page row; `fleet-plugin/scripts/ship_guard.py`, `/fleet:ship`; `VERSIONS.json` format | Opus reviews the gate; Sonnet builds | Fixtures: no seen record gives stage "built" and the test-build gate refuses; a submission command is denied with no ship record, allowed with one, and denied again for the next version; run live, an app whose repository is ahead of its store shows the right stage | 1; slot M for automatic evidence |
| 11 | Promotion on the path | Template `docs/templates/press/`, `tools/press_page.py`; one pull request per app | Sonnet; a design skill named | A page builds from fixtures with every owner slot empty and marked; the test fails if a slot holds text with no dated owner entry; each app's `/press/` answers 200 after merge | 10 |
| 12 | Memory cleanup (local) | Project memory folders, backed up | Sonnet | A script finds no memory restating a user-file rule and none of the three conflicting model memories; the restore script is tested on a copy | None |
| M | Mac and Chrome harness | Per its research; contract in section 5 | Per research | Per research, plus: its leases appear in the brief unchanged | 4 |
| T | Test standard | Per its research; contract in section 5 | Per research | Per research, plus: the checker fails on a planted test that cannot fail | None |
| 13 | Final review | None; findings go to LOOP.md | Fable, alone | In a fresh session in every repository: the brief is current, an unnamed agent launch is refused, the listing is within target; each miss is listed | All |

Packages 1 to 8 and 12 can start now. Three steps are the owner's and are surfaced as hand-offs, not blockers: adding the `fleet` plugin to the account for cloud sessions, answering whether Ear Drama's pull requests should merge, and the pull request that removes simulator approvals from three apps' permission settings.
