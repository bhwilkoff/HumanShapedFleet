# hsFleet

One page for every Human Shaped app: when each last changed, whether its workflows pass, what is open, what version it is on, and how far its skills, tools, docs, and workflows have drifted from the template. A short Needs attention list sits at the top, made by a rules table in `fleet.js`.

The page is static and public: `https://bhwilkoff.github.io/HumanShapedFleet/`. A scheduled workflow collects the facts twice a day (6:17 AM and 6:17 PM UTC) and publishes it.

## Add an app

Add one entry to `fleet.json`: `id`, `name`, `kind` (app, template, or plugin), `repository`, `branch`, `platforms`, `platforms_basis` (a sentence saying how the platforms were found in the repository), and, when they exist, `site`, `pulse`, `version_file` (the file that holds MARKETING_VERSION), and `stores` (public identifiers only). Set `"drift": false` for an entry that is not made from the template. Leave a field out rather than guess it. Run the tests; the manifest test checks the shape.

## Run it locally

```
GITHUB_TOKEN=$(gh auth token) python3 tools/collect.py        # writes data/fleet.json
python3 tools/collect.py --dry-run --only ear-drama           # print, write nothing
python3 -m http.server 8000                                   # then open the page
python3 -m unittest discover -s tests && node --test tests/rules.test.js
```

The collector uses only the Python standard library and `git`. Each source is isolated: one that cannot be read is recorded under `errors` and shown on the page, and never blanks the rest. The workflow goes red only when nothing at all could be collected.

## Pull requests and who merges them

`MERGE-POLICY.md` sets three tiers (automatic, Claude reviews, yours) from the files a pull request changes, with a numbered review checklist and the rule for holding and releasing. The collector lists every open pull request in the fleet's repositories with its tier, checks, author, age, and hold state (`tools/tiers.py`), and the page shows them under Pull requests, with held ones in Needs attention. `tools/review_queue.py` prints only the pull requests that wait for a Claude review, with the commands to read each diff; `REVIEWER.md` is the weekly reviewer's prompt, and it logs one line per pull request in `reviews/LOG.md`. This repository changes no setting in any other repository and turns on no auto-merge.

## Could go upstream

For an app, each skill that differs from the template is sorted by which side moved on: **newer in the app**, **newer in the template**, **changed in both**, or **unknown**. The collector reads each repository's own history (a clone with every commit but no old file contents). An app copy that equals an older template version is only stale, even when its commit date is later; a template copy that equals an older app version means the app moved on; when neither holds, the date of the last commit that touched the skill on each side decides, and a template that is later than an app that also changed reads as changed in both. A shallow clone or a failed partial clone reads as unknown, never a guess. Skills only in an app are listed with their description line. `skills_not_ours` in `fleet.json` names skills in an app that an outside author wrote, with a `skills_not_ours_basis`. Needs attention carries one fleet-wide count, only when something is newer in an app.

## Apps that take skills from plugins

`fleet.json` names the owner's marketplace, its seven plugins, and the Apple skills' author (`plugins`). For each app the collector reads `.claude/settings.json` on the default branch. An app takes its skills from plugins when that marketplace is registered and some of its plugins are enabled; its card says so in one line (how many of the seven are on, and whether the Apple skills' author is registered). For such an app, drift counts only the skill files it still carries: app-only, or a copy that differs from the template, with direction. Nothing is "missing", and "skills far behind" does not fire. A carried copy that differs from the plugin's own version is a quiet watch item, because it shadows the plugin. An app without plugins keeps the old measure.

## Store and product health

An app that publishes Pulse data lists its public JSON as `pulse_data` in `fleet.json` (Archive Watch: `https://archivewatch.org/ops/pulse.json`); `pulse` is the page that renders it. The collector fetches it over https with no credentials and keeps store states, rating, new reviews with the lowest one, crash and vitals figures, and the decide and watch items from Pulse's own rules (no author names, no revenue, no console links). The card shows a Stores line and a From Pulse list; Pulse's decide items go into Needs attention with the app's name. Data older than two days says so. An app with store identifiers and no `pulse_data` reads "No Pulse yet" and is a quiet watch item; a Pulse that cannot be read or parsed is one medium item and never blanks the card. Ear Drama and CentMemo carry the Pulse code but it is dormant, so they publish no data yet.

## What it never does

It never changes, commits to, or opens a pull request in any other repository. It reads public GitHub (the API and shallow clones), holds no secrets, and shows nothing private: no revenue, no personal repositories. Drift is measured by content hash against the template's main branch; the files it compares are `.claude/skills/*/SKILL.md`, `AGENTS.md`, and the `tools/`, `docs/`, and `.github/workflows` files that exist in both.
