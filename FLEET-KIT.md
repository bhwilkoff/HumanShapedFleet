# Fleet kit: a fleet for anyone, and fleet.humanshaped.org

## Recommendation

**Two homes.** The reusable code moves into the template as `fleet-plugin/kit/`, and the existing plugin build ships it. `HumanShapedFleet` keeps only the owner's data. A stranger's fleet has the same shape: data plus one short workflow.

- SYSTEM.md 1: "A fact, a rule, or a mechanism has one home."
- Decision 065: shared workflows live once and are called.

**A stranger's steps**, with `gh` signed in and two public apps:

1. `claude plugin install fleet --marketplace bhwilkoff/universal-app-skills#v1`
2. In Claude Code: `/fleet:new`

It wraps a Python script, so it also runs without Claude. Rejected: a "Use this template" repository, which needs hand-deleted data, hand-set Pages, and its own update path. It costs $0 while the fleet and its apps are public.

## What I measured

With the owner's data removed and one unrelated public repository listed:

- 7 of 374 Python tests fail: 5 need `plugins` in `fleet.json`, 1 expects `ear-drama`, 1 expects an app domain. All 78 page tests pass.
- Collection worked in 38 seconds. The data held only three owner values: template name, "Ben", and America/Denver.
- An app with 100 or more open pull requests did not finish in 170 seconds. There is no cap.

## Hard-coded to the owner

| Where | What |
|---|---|
| `tools/collect.py`, `live.py`, `sync_apps.py`, `digest.py`, `plugins.py`, `handoffs_due.py`, `tick_rollouts.py` | Data is found beside the code (`ROOT`) |
| `sync_apps.py` 54-57, 276, 300 | Owner's quote, his session links, template name |
| `digest.py` 210-214, `work.py` 17, `live.py` 115, `statefiles.py` 15 | Time zone, week reset, repository, "Ben" |
| `tools/local/usage_publish.py` 14 | Publishes to his repository |
| `fleet.js` 11, 660, 1559, 1620; `index.html` | Time zone, repository, "hsFleet" |
| `fleet.json` | Apps, `plugins` block, `accepted`, `week`, `owner_words` |
| `MERGE-POLICY.md`, `REVIEWER.md`, `ROLLOUTS.md` | His quotes and app names |
| Plugin `brief.py` 33, 35, 446 | Mountain Time, template name, `/humanshapedfleet` |
| Plugin `commands/upstream.md`, `plugin.json` | Template address (right for upstreaming), author |
| Template `appstore-build.yml` 64, 74; `reusable-apple-check.yml` 43; `reusable-apple-once.yml` 33-34; `reusable-retry-infra-failures.yml` 45-46 | `bhwilkoff/UniversalAppTemplate@main` |
| Template `.claude/settings.json`, skills repository | His marketplace and template (keep: they are the source) |

Device and machine facts already live outside the repositories, in `~/.humanshaped/fleet/` and `~/.device-bench.json`.

**Risk today:** a stranger's store build runs `select-xcode@main` in its signing job, so any push to the template's main can run beside their signing keys.

## Never inherited

App list, `handoffs/`, `data/`, usage readings, `digests/`, `reviews/`, `reports/`, `strategy/`, `LOOP.md`, `accepted`, rollout issues, session links, and machine files. The generator writes from an allowlist.

Off for strangers: usage publishing, and automatic merging of template syncs, which would put the owner's code in their apps unread.

## Updates

- **Page and collector:** their workflow calls `reusable-fleet.yml@v1`. It checks out the kit at `job.workflow_sha`, so code and workflow always match.
- **Local tools and guards:** the plugin, from the marketplace's `v1`. Third-party marketplaces do not auto-update by default, so `/fleet:new` offers that.
- **Apps:** `sync_apps.py`, run with their own sign-in.
- The owner stays on `main` as the canary; `v1` moves afterward (question 2).

## fleet.humanshaped.org

- **Repository:** `HumanShapedFleet`. It publishes through Actions, so the domain is a Pages setting, not a `CNAME` file.
- **DNS:** WordPress.com (`ns1` to `ns3.wordpress.com`). The name has no record today.
- **Record:** `fleet CNAME bhwilkoff.github.io.`.
- **Order:** Pages setting first, then DNS; the reverse can let someone else claim the name.
- **Visitors** see the owner's page, read-only, plus one view, `#/yours`: the two commands, a copy button, and the template link. Strangers' fleets live at their own addresses.
- **What it exposes:** app names, waiting hand-offs with their steps, hours of agent work, weekly usage percentages, failing checks, pull request titles, and low store reviews. All of it is already public at the `github.io` address. The page has no sign-in: hiding something means not publishing it.

## Licensing

- Template and skills: MIT, so the kit is too.
- `HumanShapedFleet`: no license, so nobody may reuse its code today. Moving the kit fixes that.
- **Defect:** the template redistributes `frontend-design` (Apache-2.0) and `ui-ux-pro-max` (MIT) without their license texts. `killer-ui` has none upstream.

## Work packages

One Sonnet builder each. T is the template, F is HumanShapedFleet.

| # | Build | Check that fails if wrong |
|---|---|---|
| 1 | T: add the two missing license texts | A test finds an outside skill folder with no license |
| 2 | F: tools read `FLEET_ROOT` (default: today's folder); owner constants move to `fleet.json`; time zone falls back to UTC; read at most 30 open pull requests per app and say when capped | Collect on a folder outside the code; the output holds no "bhwilkoff" except the template name; a 100-pull-request fixture makes at most 30 detail reads |
| 3 | T: `fleet-plugin/kit/` with `tools/`, `page/`, `policy/` (names and quotes removed), and `plugins.json` (today's `plugins` block). Tests go in `fleet-plugin/tests/kit/` on made-up apps; tests on real apps' notes stay in F. MERGE-POLICY's no-network question covers guards, not the kit | A scan of `kit/` for owner names, app names, session links, and `/Users/` finds none; planting one turns it red |
| 4 | T: `reusable-fleet.yml` (collect, commit, deploy) and `reusable-fleet-weekly.yml` (digest, sync plan) | Called from a scratch repository, it publishes that repository's data, not F's |
| 5 | F: replace the code with callers `@main`; keep data, history, and real-app tests | Old and new collectors, same commits and same hour, differ only in `collected_at` and `api_calls`; views match |
| 6 | T plugin: `brief.py` runs `kit/tools/live.py` with `FLEET_ROOT` set to `fleet_checkout`; uses the machine's time zone; recognizes a fleet by its `fleet.json`; usage publishing needs `publish_usage: true` | Brief in a stranger-shaped fleet lists its apps; with no config, nothing fleet-specific prints; owner's brief unchanged |
| 7 | T plugin: `kit/new_fleet.py` and `/fleet:new` (below) | Tests on a fake `gh`: a private repository is never listed; nothing is created before the yes; a rerun changes nothing |
| 8 | T: callers in the template's files use `@v1`; reusable files check out `job.workflow_sha` instead of naming `main`; the template's settings name the marketplace at `v1`; `tools/release_kit.py` moves both `v1` tags only when F's last run and T's checks passed | A test fails on any `bhwilkoff/...@main` a template copy would run; the release refuses on a red fixture; an empty config folder installs the `#v1` plugin, not main's |
| 9 | T: `tools/new_app.py` removes template-only paths from a new copy: `fleet-plugin/`, `docs/maintaining/`, `docs/research/` | Run on a fresh copy: paths gone, tests pass, no dead links; it refuses in the template itself |
| 10 | F: domain, in the order above; enforce HTTPS once the certificate exists | `https://fleet.humanshaped.org/data/fleet.json` returns 200; the old address redirects; humanshaped.org and zoom still answer |
| 11 | T page: `#/yours`, shown only when `fleet.json` has `"offer_kit": true`. Skills: `frontend-design`, `mobile-first-density-design` | Absent in a stranger's fleet; the copied text equals the tested commands |
| 12 | T and F: update `docs/FLEET.md`, SYSTEM.md 1, and the README; new decision amending 066 | The commands in the docs match the ones package 13 runs |
| 13 | Clean-room test | Below |

**Order:** 1 alone; 2, 3, 4, 5; then 6 to 9; then 13; then 11. Package 10 can go any time. Package 8 touches the Mac runner files: coordinate.

**`/fleet:new`:**

1. Check the `gh` sign-in and its `repo` and `workflow` scopes.
2. List their public repositories and ask which are apps. With fewer than two, stop and say why (FLEET.md: "Make one when you have a second app").
3. Say that the page, hand-offs, and work hours will be public, and ask yes or no.
4. Create the public repository with `fleet.json`, an empty `handoffs/`, and the caller at a random minute; turn on Pages; start the run with a 10-minute limit.
5. Set `fleet_checkout` in the local config, install the four core skill plugins, and print the address.

## Clean-room test

**On every kit change, in CI:** empty home folder, invented account name, the generator's dry run, then collect and load every view. Any owner name, address, app, or hand-off fails it.

**Live, before `v1` first moves:** a throwaway repository in the `humanshaped` organization, where the owner is an admin, with an empty Claude config folder and only the two commands. It passes when the page shows only the test apps, a changed kit arrives with no commit there, and the brief works. Then delete it.

**It cannot prove** a new GitHub account's setup, or that a person understands the steps. That takes a person.

## Decided by existing rules

- **DNS:** a session adds the record. The rule: "Use what is stored or an already signed-in connection." Not checked: that the WordPress.com connection reaches this domain.
- **Words:** labels and commands only. Any welcome sentence is the owner's to write ("No AI-written lists or copy in the product").

## The owner's answers, December 23, 2026 (these override anything above)

1. Visitors see everything the page shows today.
2. Other fleets get changes after the owner's own fleet has run them for a day without a failure.
3. "We should synthesize the lessons we have learned and the best ways to prompt for better results as teaching materials, but full prompts are likely not entirely useful except as examples for how to write prompts."
4. "We should be building it so that it works the same way it does today, you make a copy of the template and you get all of the tools and resources that will help you to build Human Shaped Software. It doesn't come with a guarentee, but our proof that the tools work across all of these apps we've built make it so that it has been fully tested. The next app we build will be further proof."

What changes:

- The way in is copying the template, not an install command. A copy enables the fleet plugin through its own settings, so the guards, brief, and `/fleet:new` are there with nothing else to install. `#/yours` points at the template.
- No outside tester gates the "Get your own" link. The clean-room test stays.
- Package 9 also keeps `docs/maintaining`'s quoted prompts out of copies.
- New package 14: teaching material in the template, the lessons learned and how to prompt for better results, with short example prompts, reaching every copy.
