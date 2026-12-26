# hsFleet

The owner, December 17, 2026: "I want the fleet to run by itself and allow me to understand a global view of how all of the apps are doing and what needs to be done on each one next." DESIGN.md is the design and the owner's decisions; this is how it is built.

The page is static and public: `https://fleet.humanshaped.org/`. A scheduled workflow collects the facts twice a day and publishes it.

The code is the template's `fleet-plugin/kit/`; this repository holds the data. The workflows call the template's reusable fleet workflows at `main`, and `tools/*.py` run the kit (`tools/_kit.py`). `FLEET_KIT=<path to a kit>` tries a change to it here. Other fleets follow the tag `v1`, which moves after this fleet has run a commit for a day without a failure. Five views, one `VIEWS` list in `fleet.js` (DESIGN.md section 0 is the current design):

- **Fleet** (`#/`): a summary line, For you hand-off cards grouped by Decide, Review, Do by hand, and Write, a grid with one row per app and one column per standard, a table of each app's numbers, and Next for each app with Copy prompt.
- **Agent work** (`#/work`, `#/work/2026-12-09`): every session, pull request, loop tick, and scheduled run, one week at a time.
- **Apps** (`#/apps`, `#/app/ear-drama`): one page per app with its hand-offs, standards, next items, features to consider, five weeks of work, and facts. An app with Pulse data also has pages for Downloads, Use, Search, Stability, Reviews, Social, and Sources, and one for every number (DESIGN.md section 9).
- **Pull requests** (`#/prs`) and **Template** (`#/template`): drift, upstream candidates, and Accepted on purpose.

Facts are counted or taken from GitHub, a store, or Pulse. Anything the owner is asked to do is a hand-off an agent wrote in `handoffs/<app id>.json`. Fixed sentences are written once in `fleet.js`.

## Copy prompt

**Copy prompt carries no status.** It is one fixed text (`promptFor` in `fleet.js`), the same for every app but for the name. It sends the session to its own brief, read from the repository at that moment, and to a fetch and the app's notes where there is no brief. What the page shows was true when it was collected, and it says when that was; it is for reading, not for starting work from.

## Notes the collector reads

Per app, `state_files` in `fleet.json` (default `SCRATCHPAD.md`, `AUTONOMOUS_PROGRESS.md`) and `parity` (`{file, heading}`, default `PARITY.md`, or `null`). `tools/statefiles.py` finds sections by heading or bold bullet label through one alias table (next work, owner, questions, declined), skips closed items, reads table legends by their words, and quotes the first sentence. A note a hand-off file lists under `retired` is not offered again, on the page or in a session brief, and the brief leads with the hand-off's next step. `tools/work.py` reads commits (`git log` with trailers), merged pull requests, and loop tick lines. Attribution: a bot author is automated; a merged pull request from a `fleet/` branch, or a commit with only shared files and no session link, is fleet upkeep; a Claude co-author with a `Claude-Session` link is a session; one without is "no session link"; a squash merge is credited to its pull request. Tokens are not in git, so bars show hours with an agent commit, a proxy.

## Usage

`data/usage.json` holds the owner's weekly readings, published from his Mac by `tools/local/usage_publish.py`. The header shows the latest reading that belongs to the current week (reset Wednesday 5:00 AM, America/Denver, from `fleet.json`'s `week`), with a small line of the week's readings, and "No reading yet this week" otherwise. There is no per-app token ledger.

`data/skills.json` holds counts of how often agents loaded the skills their work needed. `python3 tools/local/skill_use.py --publish` adds a reading from the owner's Mac, only with `"publish_skills": true` in `fleet.json`. It holds counts, app names, fleet agent types, and routed skill names, and no prompt, path, or session id. The weekly digest carries the latest.

## The owner's Mac as a runner

"Runner on", "runner off", and "runner status" mean `mac-runner on`, `mac-runner off` (`--now` also stops the running job), and `mac-runner status` on his Mac. It takes unsigned compile jobs, one at a time, from the fleet's repositories that opt in. The code and the rules are the template's `fleet-plugin/scripts/mac/mac_runner.py` and `fleet-plugin/README.md`, "The Mac as a runner".

## Accepted on purpose

`accepted` in `fleet.json` lists differences kept by choice: `app`, `rule`, `items`, `reason`, `since`. Matching items never show; a new item beside them still does; an entry that no longer matches anything is listed as no longer needed on the Template view.

## Add an app

Add one entry to `fleet.json`: `id`, `local_dir` (the checkout's folder), `name`, `kind` (app, template, or plugin), `repository`, `branch`, `platforms`, `platforms_basis` (a sentence saying how the platforms were found in the repository), and, when they exist, `site`, `pulse`, `version_file` (the file that holds MARKETING_VERSION), and `stores` (public identifiers only). Set `"drift": false` for an entry that is not made from the template. Leave a field out rather than guess it. Run the tests; the manifest test checks the shape.

## Run it locally

```
GITHUB_TOKEN=$(gh auth token) python3 tools/collect.py        # writes data/fleet.json
python3 tools/collect.py --dry-run --only ear-drama           # print, write nothing
python3 -m unittest discover -s tests && node --test tests/*.test.js
```

The collector uses only the Python standard library and `git`. Each source is isolated: one that cannot be read is recorded under `errors` and shown on the page, and never blanks the rest. The workflow goes red only when nothing at all could be collected.

## Pull requests and who merges them

`MERGE-POLICY.md` sets three tiers (automatic, Claude reviews, ask first then Claude merges) from the files a pull request changes, and for `.claude/settings.json` from the keys it changes, with the rule that Claude merges every one, a numbered review checklist and the rule for holding and releasing. The collector lists every open pull request in the fleet's repositories with its tier, checks, author, age, and hold state (`tools/tiers.py`), and the page shows them under Pull requests, with held ones in Needs attention. `tools/review_queue.py` prints only the pull requests that wait for a Claude review, with the commands to read each diff; `REVIEWER.md` is the weekly reviewer's prompt, and it logs one line per pull request in `reviews/LOG.md`. This repository changes no setting in any other repository and turns on no auto-merge.

## Keeping apps current with the template

The template's manifest (`tools/template_sync.json` on its main branch) names three classes of path: `synced` (copied to apps), `seeded` (made once, then the app's own), and `never`. `tools/sync_apps.py` is the one writer. For each app made from the template it lists the synced files that differ from the template's main and sorts each one: **behind** (the app holds a past version of the template's file, so it is updated), **new** (the app lacks a file the manifest adds), or **edited** (the app's copy is not any past template version, so it is the app's own work and is left alone, and is an upstream candidate). A path listed for the app in `accepted` (rule `files-behind`, `items` are paths or globs) is skipped. It then prepares the branch `fleet/template-sync` with those files and a `.template-version` stamp (the template commit and date), opens or updates one pull request titled "Template sync" whose body lists each file with a reason and links the template commit range (when it changes a file the press page is built from, it also rebuilds `press/index.html` with the app's own script), and requests no auto-merge, which GitHub only honors on a protected branch. `python3 tools/sync_apps.py --merge-ready` squash-merges each such pull request that is in the automatic tier, has every check finished and green, and is not held (MERGE-POLICY.md). A per-app `sync` setting in `fleet.json`, `add_new_files`, is false for apps that came before the template: they get updates to files they already have, and no new files. It never writes a path outside the synced class, never writes a path the merge policy does not call shared, and never force-pushes over a branch that has a commit it did not make.

```
python3 tools/sync_apps.py --dry-run                  # the plan for every app, writes nothing
python3 tools/sync_apps.py --only ear-drama,centmemo  # open or update those pull requests
```

Pushing to an app needs the owner's own `gh` sign-in (the workflow token reaches only this repository, and the fleet holds no other credential), so a session or the weekly reviewer runs the command. `.github/workflows/template-sync.yml` runs daily and computes the same plan, writes it to its run summary, and asks the collect workflow to refresh `data/fleet.json` when the template has moved. The collector runs `plan_app` for every app and stores it as `sync` (stamp, `behind_count`, the files with reasons, the edited paths, the accepted paths); the Template view shows "Current" or "Behind by N files" per app with the list, and `files-behind` is a quiet fleet-scope watch item.

## Could go upstream

For an app, each skill that differs from the template is sorted by which side moved on: **newer in the app**, **newer in the template**, **changed in both**, or **unknown**. The collector reads each repository's own history (a clone with every commit but no old file contents). An app copy that equals an older template version is only stale, even when its commit date is later; a template copy that equals an older app version means the app moved on; when neither holds, the date of the last commit that touched the skill on each side decides, and a template that is later than an app that also changed reads as changed in both. A shallow clone or a failed partial clone reads as unknown, never a guess. Skills only in an app are listed with their description line. `skills_not_ours` in `fleet.json` names skills in an app that an outside author wrote, with a `skills_not_ours_basis`. Needs attention carries one fleet-wide count, only when something is newer in an app.

## Apps that take skills from plugins

`fleet.json` names the owner's marketplace, its seven plugins, and the Apple skills' author (`plugins`). For each app the collector reads `.claude/settings.json` on the default branch. An app takes its skills from plugins when that marketplace is registered and some of its plugins are enabled; its card says so in one line (how many of the seven are on, and whether the Apple skills' author is registered). For such an app, drift counts only the skill files it still carries: app-only, or a copy that differs from the template, with direction. Nothing is "missing", and "skills far behind" does not fire. A carried copy that differs from the plugin's own version is a quiet watch item, because it shadows the plugin. An app without plugins keeps the old measure.

Each app also lists the plugins it loads (`plugins` on its entry, as `name@marketplace`), so a session does not pay for skills that app cannot use. `python3 tools/plugins.py` prints the change each app's `.claude/settings.json` needs to match its list; it writes nothing. The card counts only the plugins on the app's list.

## Store and product health

An app that publishes Pulse data lists its public JSON as `pulse_data` in `fleet.json` (Archive Watch: `https://archivewatch.org/ops/pulse.json`); `pulse` is a page of its own that renders it, if the app has one; the fleet's own apps forward theirs here. The collector fetches it over https with no credentials and keeps store states, rating, new reviews with the lowest one, crash and vitals figures, and the decide and watch items from Pulse's own rules (no author names, no revenue, no console links). The card shows a Stores line and a From Pulse list; Pulse's decide items go into Needs attention with the app's name. Data older than two days says so. An app with store identifiers and no `pulse_data` reads "No Pulse yet" and is a quiet watch item; a Pulse that cannot be read or parsed is one medium item and never blanks the card.

The same reading feeds each app's numbers (DESIGN.md section 9). `data/series/<app>.json` keeps every day ever read and is committed; `data/numbers/<app>.json` holds splits, reviews, and mentions, is published, and is never committed. `pulse_series` in `fleet.json` lists the daily series only that app has (Archive Watch's rooms, titles, and catalog), and `pulse_readers` gives its own sources plain names. When an app joins, recover its older days once from a local checkout: `FLEET_ROOT=$PWD python3 <kit>/tools/readings_backfill.py <app> <checkout>`.

## What it never does

The collector never changes, commits to, or opens a pull request in any other repository; only `tools/sync_apps.py`, run by a person with their own sign-in, does, and only for the synced class. It reads public GitHub (the API and shallow clones), holds no secrets, and shows nothing private: no revenue, no personal repositories. Drift is measured by content hash against the template's main branch; the files it compares are `.claude/skills/*/SKILL.md`, `AGENTS.md`, and the `tools/`, `docs/`, and `.github/workflows` files that exist in both.
