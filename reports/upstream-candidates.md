# Upstream candidates, December 17, 2026

Compared from each app's remote default branch (`git show origin/<branch>:<path>`, fetched first, working trees never read) against the template's `origin/main`. Direction uses content history first (an app copy equal to an older template version is only stale, however recent its commit) and the date of the last commit that touched the skill on each side second. Only `SKILL.md` was compared. The outside authors' skills in `OUTSIDE-SKILLS.json` are excluded. The Bsky Dreams checkout sits on a feature branch, so only its `origin/main` was read.

## Counts

| App | Skills compared | Only in the app | Differ | Newer in the template (stale copy) | Real candidate |
|---|---|---|---|---|---|
| Archive Watch | 7 | 1 | 6 | 4 | 2 (newer in app 1, changed in both 1; both already generalized in the template) |
| Ear Drama | 155 | 0 | 29 | 24 | 5 (newer in app 1, changed in both 4; all small) |
| Tidbits Trivia | 184 | 12 (outside author's) | 5 | 2 | 3 (changed in both; all older than the template's) |
| Bsky Dreams | 2 regular files | 0 | 0 | 0 | 0 (its skills are symlinks to outside skills) |
| Duet Connect (CentMemo) | 162 | 0 | 29 | 23 | 6 (newer in app 2, changed in both 4; all small) |

## Skills only in an app

| App | Skill | What it teaches | Verdict |
|---|---|---|---|
| Archive Watch | `macos-creation-studio-engine` | One composition for preview and export, two-pass grade and overlay, cache-then-export for remote clips, caption-validated word timing. | Generic in substance and already upstreamed: `macos-platform-patterns` Rule 11 carries every rule. One missing line (Configuration-based API, check symbols with `swift-api-digester`) went into the pull request. The rest is Archive Watch's own spec and stays. |
| Tidbits Trivia | `callkit-voip`, `cloudkit-sync`, `codable-patterns`, `eventkit-calendar`, `homekit-matter`, `live-activities`, `mapkit-location`, `musickit-audio`, `passkit-wallet`, `pencilkit-drawing`, `photos-camera-media`, `realitykit-ar` | Apple framework how-tos. | Not the owner's: copies of the swift-ios-skills collection under shorter names, in the app's first commit. Not upstreamed; now listed in `fleet.json` as `skills_not_ours`. |

## Skills that differ

Generic = useful to any app. "Adds" says what the app's version holds that the template's lacks.

| App | Skill | Direction | Generic or app-specific | Three-line summary |
|---|---|---|---|---|
| Archive Watch | `androidtv-compose-focus` | changed in both | App-specific worked example | Adds nothing: its text is the older original, with app names and fixed doc paths. Removes the held-Select rule the template added on 2026-09-29. Nothing to merge. |
| Archive Watch | `apple-app-store-cli-submission` | newer in app by date (2026-11-22 against 2026-09-30) | Generic, already generalized | The app's text is the pre-generalization original, with cert ids and one app's bundle id. Its only recent edit (Keychain for the ASC key) is already in the template. Nothing to merge. |
| Archive Watch | `macos-native-app-shell`, `review-demo-video`, `smarttv-web-app`, `web-catalog-data-layer` | newer in the template | n/a | Stale copies of older template versions. The sync handles them. |
| Ear Drama | `store-submission-playbook` | changed in both | Generic | Adds one line: the Roku signing credentials live in the Keychain, not a file. Merged. Otherwise a stale copy. |
| Ear Drama | `cloud-appstore-submission` | newer in app | Generic | Adds one sentence: on a Mac the ASC key lives in the Keychain, use `tools/with_asc.sh`. Merged. Otherwise equal. |
| Ear Drama | `store-metrics-pipelines` | changed in both | Generic | Adds the Keychain paragraph for the ASC key; the template already has it. Nothing to merge. |
| Ear Drama | `catalog-experience-design`, `uniform-imagery-design` | changed in both | App-specific edits only | The only differences are four pointers each to Ear Drama's own design docs. Nothing to merge. |
| Ear Drama | 22 others (for example `autonomous-fleet-testing`, `ci-fleet-engineering`, `zero-cost-hosted-backend`) | newer in the template | n/a | Stale copies of older template versions. |
| Tidbits Trivia | `autonomous-fleet-testing`, `cloud-appstore-submission`, `wikipedia-fact-extraction` | changed in both by history, but the template's rewrite is later and a superset | Generic, already generalized | Older originals from June to September. Spot checks (wire against glass, `SKIP_ONBOARD`, quoted adb extras, RGBA against BGRA, session 0, the ITMS rules) all appear in the template. Nothing to merge. |
| Tidbits Trivia | `mobile-first-density-design`, `review-demo-video` | newer in the template | n/a | Stale copies. |
| Duet Connect | `claude-connector-mcp` | newer in app | Generic | Its Decision 064 corrects the template: reviewer credentials go in the directory form's Additional notes, since the account is synthetic and harmless. Merged. |
| Duet Connect | `cloud-appstore-submission`, `store-submission-playbook`, `store-metrics-pipelines` | newer in app by date | Generic | The same Keychain lines as Ear Drama, plus naming this app's items (kept out). Merged once, generically. |
| Duet Connect | `secrets-without-bookkeeping`, `zero-cost-hosted-backend` | changed in both | Generic | The app is behind: it lacks the template's ASC reader, the account-deletion guard, the policy-suite lesson, and the picture-folder lesson. Nothing to merge. |
| Duet Connect | 18 others (for example `google-meet-addon`, `web-platform-patterns`, `review-demo-video`) | newer in the template | n/a | Stale copies. |

## Merged in the pull request

Template pull request 4 (`upstream/skills-from-apps`): `store-submission-playbook`, `cloud-appstore-submission`, `claude-connector-mcp`, `macos-platform-patterns`, and a `docs/PROVENANCE.md` entry. No new skill folders: nothing generic was missing from the template.

## Could not be decided

Skill folders hold files beside `SKILL.md` (scripts, images, references). The collector compares only `SKILL.md`, so an app-only helper file inside a shared skill would not show. The live page's counts (newer in app: Archive Watch 1, Ear Drama 1, Duet Connect 2; changed in both: 1, 4, 3, 4 for Archive Watch, Ear Drama, Tidbits Trivia, Duet Connect) agree with this report. "Newer in app" by date alone is not proof of a new lesson: Archive Watch's `apple-app-store-cli-submission` reads that way and holds nothing the template lacks.
