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

## What it never does

It never changes, commits to, or opens a pull request in any other repository. It reads public GitHub (the API and shallow clones), holds no secrets, and shows nothing private: no revenue, no personal repositories. Drift is measured by content hash against the template's main branch; the files it compares are `.claude/skills/*/SKILL.md`, `AGENTS.md`, and the `tools/`, `docs/`, and `.github/workflows` files that exist in both.
