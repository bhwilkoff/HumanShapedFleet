# hsFleet loop

The owner, December 17, 2026: "let's just make a loop to fully realize this
fleet project." The plan and the owner's decisions:
`UniversalAppTemplate/docs/research/fleet-plan.md`. Each entry below is state
found, work done, state left.

## Queue

- [x] Phases 1 and 2: the page and the drift measure (live December 17).
- [x] (a) Page fix-ups: older-layout wording, whitespace-only differences, store identifiers shown, platform lists checked, the page viewed at phone and desktop sizes.
- [x] (b1) Outside skills: a watch that opens a reviewed pull request in the template when an outside source changes; the page says the plugin holds all 83 of the owner's skills.
- [x] (b1b) Apple framework skills leave the template (decision 8): copies removed, the author's marketplace registered, the watch's pull request for that source closed; review the other sources' pull requests.
- [x] (m) Merge policy: MERGE-POLICY.md, the Pull requests section, the review queue tool, auto-merge allowed on six repositories (decision 13), and the weekly cloud reviewer (Mondays 9:00 AM Mountain). Still to measure: its usage against the under-1-percent limit.
- [x] (b2) Upstream candidates: skills only in an app or newer there, listed on the page; generic ones upstreamed to the template.
- [x] (b3) Apps take the owner's skills from the plugin (Ear Drama first), keeping outside skills as reviewed copies.
- [x] (c) Store and product health on the page (Archive Watch publishes Pulse; the other apps read No Pulse yet).
- [x] (d) Template version stamp, sync channel (tools/template_sync.json in the template; tools/sync_apps.py here), and AGENTS.md in every app.
- [x] (e) Reusable workflows: secrets-check, retry-infra-failures, and workflow-health live in the template and four apps call them; build and release workflows are later candidates (the template's docs/maintaining/REUSABLE-WORKFLOWS.md).
- [x] (f) Rollouts as issues.
- [x] (g) Changelog, showcase, support pages, post drafts.
- [x] (h) Weekly digest.
- [x] (i) A next action for every app, from its scratchpad, parity gaps, store state, and open work (decision 9).
- [x] (j) Agent work per app per week: commits, pull requests, and loops (decision 9).
- [x] (k) The week's attention: which apps have had work and which are due, to spread each week's allowance (decision 9).

## Waiting on the owner

- Nothing now. (The owner added the Apple framework skills to his account on December 17; a cloud probe confirmed they load.)

## Ticks

- **Tick 1, December 17, 2026, 1:10 PM.** Found: page live, data collected with no errors, 8 Needs attention items, plugin packages 83 of 173 template skills. Did: started this log and a builder on item (a). Left: (a) in progress.
- **Tick 2, December 17, 2026, 1:45 PM.** Found: (a) built and live; I looked at the dark desktop screenshot: Needs attention, Worth watching, and cards with store links read well. The plugin's 90 'missing' skills are outside authors' skills left out on purpose. Asked the owner how outside skills should reach apps; answer recorded in the plan (decision 6). Did: split (b) into b1 to b3 and started a builder on b1. Left: b1 in progress.
- **Tick 3, December 17, 2026, 2:25 PM.** Found: b1 built and its tests pass; first check: swift-ios-skills 12 commits ahead (82 skills changed, 14 new), ui-ux-pro-max 208 ahead and modified here, frontend-design 1 file, app-store-screenshots 94 ahead, killer-ui current. The watch could not open a pull request (a repository setting). Asked the owner two questions; answers are decisions 7 to 9 in the plan. Did: turned on the setting for the template at the owner's word, re-ran the watch, added items b1b, i, j, k. Left: b1b starting.
- **Tick 3b, December 17, 2026, 2:50 PM.** The owner asked that Claude review and merge so he is not the merge button. Decisions 10 and 11 recorded; item (m) added ahead of b2. b1b builder still running.
- **Tick 4, December 17, 2026, 3:20 PM.** Found: the 86 Apple skill copies are gone from the template (89 skill folders left), the author's marketplace is registered in its settings, tests pass, pull request 1 closed. Reviewed pull request 2 (frontend-design, one text file, Apache-2.0) against the checklist and merged it. Held pull request 3 (app-store-screenshots became a 167-file web application); the owner chose to install it from its author (decision 12). Did: started a builder on that removal and on item (m). Left: (m) in progress. Not verified: the author's plugins loading in a fresh clone and in cloud runs.
- **Tick 5, December 17, 2026, 4:35 PM.** Found: (m) built; 32 Python and 19 node tests pass; the screenshots skill copy is gone from the template and its author publishes no plugin, so the manual install route is recorded; no pull requests open anywhere. Did: allowed auto-merge on six repositories at the owner's word, created the weekly reviewer as a cloud task with no connectors, and ran it once on an empty queue to check it. Left: read that run's log next tick; b2 starting.
- **Tick 6, December 17, 2026, 5:05 PM.** Found: b2 live (direction of each difference, Could go upstream); nearly every difference is a stale app copy; reviewed and merged template pull request 4 (four small lessons). The reviewer's cloud test run worked: nine turns, 39 seconds, empty queue; fixed its date and untracked the cache files; its task now reads REVIEWER.md from the repository. Asked the owner about skills in apps; decision 14: Claude first, apps take the plugin, template keeps files. Did: started a builder on the Ear Drama pull request (b3), not to be merged until plugin skills are seen loading in a cloud session. Left: b3 in progress; usage of the reviewer still to be judged over real weeks.
- **Tick 7, December 17, 2026, 6:05 PM.** Found: Ear Drama pull request 2 ready. Cloud probe (one-time task on the template): the owner's seven plugins load in cloud sessions, synced from his claude.ai account; a marketplace declared only in repository settings does not load there. Did: reviewed and merged Ear Drama 2 (360 skill files removed, 5 kept for their own text, 3 outside copies kept; no app code); installed the six missing plugins for the user on this Mac at the owner's word. Could not add the Apple skills to the claude.ai account: the browser tool refuses the Plugins page. Left: the same pull request for CentMemo, Tidbits Trivia, Archive Watch, Bsky Dreams, and the Human Shaped branch.
- **Tick 8, December 17, 2026, 6:50 PM.** Found: the owner added the Apple skills to his claude.ai account; a second cloud probe sees all-ios-skills and his own plugins. Pull requests ready for CentMemo, Tidbits Trivia, and Bsky Dreams; the builder stopped on Archive Watch because two of its skills are the originals and hold more than the template. Did: reviewed and merged CentMemo 1, Bsky Dreams 128, and Tidbits Trivia 1 (skills, plugin registration, and wording only). Started a builder to fold Archive Watch's original text into the template, then prepare its pull request. Left: Archive Watch; then confirm drift falls on the page; then item c.
- **Tick 9, December 17, 2026, 7:25 PM.** Found: template pull request 5 (three small rules from Archive Watch's originals; the earlier '94 lines' was mostly already in the template) and Archive Watch pull request 10. Did: reviewed and merged both. Five apps now take skills from plugins. The Human Shaped site branch still carries a .claude/skills folder. Started a builder on the page's drift model for plugin-based apps, the site branch, and item (c). Left: (c) in progress.
- **Tick 10, December 17, 2026, 8:15 PM.** Found: five apps take skills from plugins and the page still counted removed copies as missing. Did: the page now reads each app's settings, says in one line that it takes plugins, counts only carried files (with direction), adds a quiet shadows rule, and reads Archive Watch's published Pulse for stores, rating, reviews, and vitals; other store apps read No Pulse yet; opened Human Shaped site pull request 6 (not merged). Left: Ear Drama and CentMemo Pulse are dormant; their data would need credentials the owner sets.
- **Tick 10, December 17, 2026, 8:10 PM.** Found: (c) live; I looked at the page: Needs attention leads with Archive Watch's failing Social post workflow (a real failure today at 12:30 PM after two green runs), then 4 plugin skills behind the template (the daily sync will close it), then 1 upstream candidate; the plugin-based skills line reads well; Worth watching has 11 quiet items and is noisy. Reviewed and merged the site-branch pull request 6 (plugin registration, one stale copy removed, no Zoom file). ORDER CHANGE: items i, j, and k come next, before d to h, because they are what the owner asked the dashboard to be. Did: started an Opus designer on the action-oriented page (i, j, k, and quieting the noise). Left: design in progress.
- **Tick 11, December 17, 2026, 9:00 PM.** Found: DESIGN.md (449 lines) and two mockups; I looked at the desktop one: Needs you, Next for each app with quoted lines and Copy prompt, Agent work this week, noise off the first screen. Asked the owner three questions; answers are at the end of DESIGN.md: usage must come from a source the fleet can read (research started with the Claude Code guide agent), the owner starts sessions from Copy prompt, and Needs you shows only verified items (a new verification step, with a first pass by the loop). Left: usage research running; then the builder on DESIGN.md's steps; then the verification pull requests per app.
- **Tick 12, December 17, 2026, 9:40 PM. LOOP PAUSED: the session's usage limit was reached.** Found: no API returns a Pro or Max subscription's usage; the status line's rate_limits fields are the one documented source. The owner chose: capture it and show it on the fleet page; no tokens-per-app ledger for now. Did: tools/local/usage_capture.py and usage_publish.py with 6 tests; installed on the owner's Mac (the status line command now pipes through the capture script, unchanged output; a SessionEnd hook publishes to data/usage.json through the gh API; backup at ~/.claude/settings.json.before-hsfleet). NOT DONE: the page does not read data/usage.json yet; DESIGN.md is not built (Now view, Next for each app, Agent work, the week); the Needs-you verification pass has not run; items d to h. No subagent is running. To resume: run /loop with the last prompt, starting at 'BUILD DESIGN.md'.
- **Tick 13, December 17, 2026, 3:45 PM. LOOP RESUMED.** Found: the usage capture works in a live session (19.0 percent of the week, resets December 23); first reading published to data/usage.json. Did: started a Sonnet builder on DESIGN.md's build steps, including the usage figure on the page. Left: build in progress; then the Needs-you verification pass.
- **Tick 14, December 17, 2026, 4:20 PM.** Found: DESIGN.md built and live (100 Python and 46 node tests; five views). I looked at the Now view: 19 percent of the week in the header; Needs you says nothing is waiting and that 65 notes in 4 apps are unverified; Next for each app is quoted from the apps' files with Copy prompt; Agent work separates fleet upkeep. Not seen: Copy prompt pressed in a real browser. This tick was heavy (one long builder). Did: started the Needs-you verification pass. Left: verification pull requests per app.
- **Tick 14b, December 17, 2026, 4:30 PM.** The owner: "You don't have to baby my usage... Do not slow down. I will buy more usage or use a reset if I need to." The 60 percent pause and the one-builder limit are removed; independent items run in parallel. Started item (d) alongside the verification pass.
- **Tick 15, December 17, 2026, 5:10 PM.** Found: three `fleet/agents-md` pull requests and four `fleet/verify-owner-notes` pull requests. Did: checked every line of each old CLAUDE.md against the new files (only titles, the skills intro, and import lines differ) and merged Archive Watch 12, Tidbits Trivia 2, Bsky Dreams 129; read the verification pull requests (notes files only; store facts match Pulse) and merged Ear Drama 3, CentMemo 2, Archive Watch 11, and the site branch's 7. Verified TRUE items: Ear Drama 2, CentMemo 2, Archive Watch 2, Human Shaped 5; could not verify: 10 items listed in those pull requests. The collector misreads wrapped lines, a table header, and CLOSED notes: to fix once the sync builder is out of the fleet repo. Started a builder on reusable workflows (e). Left: sync builder (B) still running; confirm Needs you on the live page after the collector run.
- **Tick 16, December 17, 2026, 5:45 PM.** Found: reusable workflows built; the template's own runs passed. Did: read the app callers (schedules, permissions, and inputs kept), merged Ear Drama 4, CentMemo 3, Archive Watch 13, Tidbits Trivia 3; dispatched one caller in CentMemo and one in Ear Drama to see them run from an app. The owner's decisions 15 and 16 recorded (shared behind, separate in front; promotion is a strategy); an Opus strategist is writing strategy/PUBLIC-SURFACES.md and strategy/PROMOTION.md. Left: sync builder (B) and the strategist still running; collector note-parsing fix queued behind (B).
- **Tick 17, December 17, 2026, 6:20 PM.** Found: the sync channel built (268 synced files, 126 seeded, 232 never; app edits are never overwritten); CentMemo's first sync merged; Ear Drama's was refused auto-merge because GitHub's auto-merge needs branch protection. One caller each in CentMemo and Ear Drama ran green from the app. Did: merged Ear Drama's sync pull request 5 (green). Decided without a settings change: the sync tool merges ready pull requests itself (`--merge-ready`) and the weekly reviewer runs it; apps that came before the template get updates only, never 50 new docs. Started a builder on those fixes, the owner-notes parser, and the real sync for Archive Watch, Tidbits Trivia, and Bsky Dreams. Left: that builder and the strategist running.
- **Tick 17b, December 17, 2026, 5:05 PM.** Found: the collector misread wrapped notes, table headers, and CLOSED notes. Did: fixed the parser with fixtures from the apps' real files; Needs you now lists the eleven verified items (plus one open owner pull request in Tidbits Trivia) and counts 13 unverified notes (Human Shaped 2, Archive Watch 7, Ear Drama 2, CentMemo 2). Added `sync_apps.py --merge-ready` (merged Archive Watch 14, Tidbits Trivia 4, Bsky Dreams 130 after their checks), the per-app `sync.add_new_files` setting, and two sync steps at the top of REVIEWER.md. Left: the weekly reviewer's first run with the new steps is unobserved.
- **Tick 18, December 17, 2026, 7:40 PM.** Found: the fleet fixes builder done (153 Python and 50 node tests pass); Needs you on the live page lists exactly the eleven verified items plus Tidbits Trivia pull request 5 (looked at v2-now-1280-dark.png myself); sync merged in Archive Watch (14), Tidbits Trivia (4), and Bsky Dreams (130) by `--merge-ready`; the strategist's two documents committed with the owner's eight answers at their ends. Did: merged promotion notes in Ear Drama (7), Tidbits Trivia (6), and Bsky Dreams (132); left the public-pages pull requests open for the owner (Ear Drama 6, Tidbits Trivia 5, Bsky Dreams 131). Left: Archive Watch's three pull requests in flight; next are public-surface checks and the unannounced-release item on the page, rollouts as issues, the weekly digest, and promotion notes for CentMemo and Human Shaped.
  - **Waiting on the owner:** mail forwarding for support@archivewatch.org, support@eardrama.org, and support@tidbitstrivia.com (no MX records; DNS at WordPress.com) and support@bskydreams.com (Google mail); reading and merging the public-pages pull requests; the store answers each lists (Tidbits Trivia's Play Data safety first); Ear Drama's App Store support URL and `tools/asc_listing.py`, its DMCA agent record, and the takedown retention statement sent to App Review; the web login storage in Bsky Dreams and its hardcoded Klipy key; his own one line, paragraph, and who each app is for in every PROMOTION.md; the Ear Drama announcement in his words.
  - **Not yet observed:** the weekly reviewer running its new sync steps in a cloud session; Copy prompt pressed in a real browser.
- **Tick 19, December 17, 2026, 8:50 PM.** Found: public-page facts, releases not yet announced, rollouts (issue 1, ROLLOUTS.md, tools/tick_rollouts.py), and the weekly digest (digests/2026-W51.md) built and pushed; I looked at the Template view at 1280 and Ear Drama's page at 390 and read the digest: all read correctly. Merged: Archive Watch 16 (posting scope) and 17, CentMemo 5, site 8 (promotion notes). Open for the owner: public pages Archive Watch 15, Ear Drama 6, Tidbits Trivia 5, Bsky Dreams 131; maker line CentMemo 6 and site 9 (agent-written sentences on public pages, so his to read). Stopped here because the session's usage limit was reached.
  - **Done in tick 20:** the collector keeps an address read from a page only when it is a role address on the app's own domain; any other is recorded as a personal address, on another domain or on this domain, with a count and the pages that show it, and never its text or a hash of it. `tests/test_no_personal_addresses.py` fails on any other address in a tracked file. Old commits still hold the earlier addresses; history was not rewritten, which is the owner's decision. Still to confirm: collect run 50192521164 deployed the 390 table fix.
  - **Left to build:** upstream the fleet system to the template as docs and a skill; fix CentMemo's failing tools/test_agent_files.py through the sync; final summary.
  - **Not yet observed:** the weekly reviewer's new steps in a cloud session; digest.yml on its schedule; Copy prompt in a real browser; whether support@bskydreams.com exists at Google.
- **Tick 20, December 17, 2026, 9:45 PM.** Found: personal addresses no longer stored or shown (tools/surfaces.py keeps only role addresses on an app's own domain; tests/test_no_personal_addresses.py scans every tracked file and runs in the collect and digest workflows; the scanner found none in the live data); I looked at Archive Watch's page at 1280 and it reads correctly. Copy prompt was pressed in headless Chrome with clipboard permission and the clipboard held the prompt text. The fleet system is in the template (docs/FLEET.md, the app-fleet-stewardship skill, Decision 066, commit fc518d860; AGENTS.md at 23,971 bytes; the skill is in the app-method plugin). Did: ran the sync for real: CentMemo pull request 7 (the apple.md fix for its failing test) opened, passed its checks, and was merged by `--merge-ready`; started a collect run and one real run of the weekly reviewer. Left: read the reviewer's run log; final summary.
  - **Known and left:** 34 older commits here still contain the personal addresses (already public on the apps' own sites); history is not rewritten unless the owner asks. In the template, test_workflow_health needs a yaml module this Mac lacks, and one case of test_pulse_render.mjs fails on main; neither was looked into.
- **Tick 21, December 17, 2026, 9:45 PM. The loop is finished.** Found: the weekly reviewer's first real cloud run (9:16 PM) ran the sync but failed at merge-ready and the rollout tick, because cloud sessions block GitHub's GraphQL endpoint and `gh pr` and `gh issue` use it; its log push was also refused. Did: every fleet tool now reads and writes through REST (tools/ghrest.py; tests/test_no_graphql.py forbids the GraphQL subcommands; a failed read says "could not check" and is never an empty queue); REVIEWER.md pushes with `git push origin HEAD:main`. Reran the reviewer once (9:34 PM, 90 seconds): sync, merge-ready, rollout tick, review queue, and the log push all worked in the cloud; reviews/LOG.md holds its line. Left: nothing queued.
  - **Never observed:** a real merge made from the cloud (no sync pull request was open during the rerun; merges from this Mac work); digest.yml on its Monday schedule; Copy prompt in the owner's own browser (pressed in headless Chrome only); the Worth watching "personal address" line on a live page.
  - **Waiting on the owner:** mail forwarding for the support address on archivewatch.org, eardrama.org, and tidbitstrivia.com (no MX; DNS at WordPress.com) and the address at bskydreams.com (Google mail); public-pages pull requests Archive Watch 15, Ear Drama 6, Tidbits Trivia 5, Bsky Dreams 131; maker-line pull requests CentMemo 6 and UniversalAppTemplate 9 (base site); the store answers those list; DMCA agent records for Ear Drama and Archive Watch; Ear Drama's takedown-retention statement to App Review; Bsky Dreams' web login storage and Klipy key; whether CentMemo's Connectors Directory submission was sent; whether Facebook posting should pause; his own words in each PROMOTION.md; the Ear Drama announcement; whether to rewrite this repository's history to remove old addresses (recommended: no).

## After the loop: support addresses live (December 18, 2026, 7:45 AM)

Ben: "Here are all of the emails I've set up, so you should be good to
move forward with this shift for support."

- Checked first: all four domains now answer with Google mail records.
- Merged the public-pages pull requests: Ear Drama 6, Tidbits Trivia 5,
  Bsky Dreams 131, and Archive Watch 15.
- Archive Watch 15 conflicted in `support.html`, because main had its own
  Support page rewrite from December 17. Main's page was kept as written;
  only its contact address changed.
- Verified by fetching the live pages: every support, privacy, terms,
  takedown, refund, and delete-account page on the four sites shows the
  app's own support address and no personal address.
- Never observed: a message arriving at any of the four addresses.
- Still waiting on the owner: the store answers and records listed in
  tick 21, and the two maker-line pull requests.

## After the loop: listings and documents match the one address (December 18, 2026, 9:40 AM)

Ben: "We are trying to get everything synced up across all of our apps.
Why wouldn't we change the app submissions and the other documentation
to match our unified approach?"

- **Repositories, merged:** Archive Watch 18, Ear Drama 8, Bsky Dreams
  133, and Tidbits Trivia 7 (listing sources, submission guides, shipped
  config, in-app contact links, and tool User-Agent contacts). Tidbits
  Trivia's Windows snapshot check failed once on an unrelated test and
  passed on a rerun. CentMemo needed nothing.
- **Left as written:** records of what was already sent, lines naming
  which account owns a console, and other services' data.
- **Google Play, changed and read back through the API:** the contact email
  for Archive Watch and Tidbits Trivia; the contact email and website for
  Ear Drama (both were empty).
- **App Store Connect, nothing changed:** no app has an editable version,
  and Archive Watch's Mac version is waiting for review. What rides each
  next release: the App Review contact email (all four store apps), the
  support URL (Ear Drama, Bsky Dreams), and the privacy policy URL
  (Archive Watch, which redirects correctly today; Bsky Dreams, a missing
  closing slash).
- **Template:** the store playbook's shared pre-flight now carries the
  one-contact-address rule (commit f31cfe092).
- **Promotion notes:** the stale "not merged, no mail" status rows are
  corrected in all four apps.
- **Never observed:** a message arriving at any support address; the new
  email on a public Play page; any changed client file running on a device.
- **Waiting on the owner, by hand in a console:** Play's privacy policy URL
  and public contact phone (Archive Watch, Tidbits Trivia, Ear Drama);
  Partner Center contact fields (Tidbits Trivia); Samsung Seller Office
  support and privacy lines (Archive Watch); the Google sign-in consent
  screen's contact address (Archive Watch); the `VAPID_SUBJECT` repository
  secret and the Lemon Squeezy store's support address (Tidbits Trivia).

## After the loop: Play Console, and the rest recorded (December 18, 2026, 10:20 AM)

Ben: "I've opened up the play console for you to make changes there. I
think the other changes aren't as important to make, but let's document
them for future work."

- Read in Play Console: the privacy policy URL already matched for
  Archive Watch and Tidbits Trivia. Ear Drama's was empty; it is now saved
  as https://eardrama.org/privacy/ and waits in Publishing overview, which
  will not send anything for review until the app's dashboard setup steps
  are complete.
- Archive Watch and Tidbits Trivia both show "Changes in review", which is
  the contact email change from earlier today.
- Not changed: the public contact phone on Archive Watch and Tidbits Trivia.
- Rollout 1 (one support address per app) is ticked and closed.
- Rollout 2 holds everything left for future work, one box per app.
- Found along the way: Play lists one policy issue for Tidbits Trivia
  (Google Play Billing Library 8.0.0 or later; updates are rejected until
  then). It is noted in rollout 2.

## The page rebuilt for a person (December 18 to 21, 2026)

Ben, December 18: "almost none of the information is designed for (or is
understandable) by a human. Each page is just a list of things that have
happened at some point for each of the repositories. ... In no way does
this view help to simplify or create consistency across all of my apps."

- **Cause:** the page quoted agents' shorthand from loop logs as if each
  fragment were an action, and no screen compared the apps on one list.
  DESIGN.md section 0 records the corrected rules.
- **Built:** the first screen is now a grid (a row per app, a column per
  standard, eight standards), then For you, then Next for each app.
  `tools/standards.py` and `tools/handoffs.py` feed it.
- **Hand-offs:** `handoffs/<app>.json`, one per app. About 150 old notes
  were read against their repositories; 51 are written hand-offs (29 not
  optional), 7 wait on others, and the rest were retired with the reason.
  Jobs that repeat across apps show as one card; decisions list choices.
- **Verified by looking:** the live Fleet view at 1280 in dark, after a
  real collection. The builder also read the light, phone, For you, and
  app-page views before they went live.
- **Never observed:** the page in the owner's own browser; keyboard use of
  the grid; Copy prompt on the new rows; a hand-off dropping when its pull
  request closes; the phone layout on a real phone.
- **Known gaps:** five apps show Health as not measured because they have
  no Pulse; hand-off files go stale unless each session updates them (the
  Copy prompt now asks for that, and the weekly reviewer does not yet);
  the weekly usage line still shows a reading from December 18.

## The documented work (December 21, 2026)

Ben: "Can you continue the work on the fleet with all documented tasks and
updates?"

- **Merged:** Archive Watch 20 (film titles can no longer break the daily
  social post; a data deletion page; one missing post record restored),
  Bsky Dreams 135 (main matches the live 1.51), Tidbits Trivia 9 and
  CentMemo 8 and 9 (account deletion ends Sign in with Apple).
- **Done live:** Play's internal and closed testing tracks for Tidbits
  Trivia now carry 1.10.0. CentMemo has its own Sign in with Apple key,
  its server secrets are set, and `delete-account` is deployed.
- **Fleet:** `tools/handoffs_due.py` finds hand-offs whose source changed;
  the Monday reviewer rereads up to ten of them.
- **Not yet observed:** a real Apple account deleted; the next scheduled
  social post; Play clearing its billing warning; the reviewer running its
  new step.
- **Left alone:** Ear Drama (the owner is working there) and everything on
  Zoom (in review).

## The cohesive-system build, day one (December 22, 2026)

Decisions: BUILD.md. Design and build list: SYSTEM.md. State at 11:55 AM Mountain.

- **Done:** owner's skills show descriptions again (undo: `~/.claude/backups/setup-2026-12-22/restore.sh`); `~/.claude/CLAUDE.md` written; merge policy for guards (fleet 4, template 10); Copy prompt carries no status (fleet 3); live state reader (fleet 5, 6); Mac harness (template 12); plugin publish gate (skills 1).
- **Open:** template 11 (fleet plugin, in final check); template 13 (test standard, fixing review defects); fleet 7 (version pathway, fixing).
- **Not installed yet:** the fleet plugin, `~/.device-bench.json`, `~/.humanshaped/fleet/config.json` (drafts were in a session scratchpad). Install only after template 11 passes.
- **Not yet observed:** the Mac window tool and browser wrapper since their fixes; anything on a real device.
- **Next packages:** 6 (shared instructions), 7 (shorter skill listing), 9, 11, 12 (needs the owner's yes: it removes memories), ship guard, test deletions per app.
- **Scripts that name the Duo directly, do not run until fixed:** Ear Drama `read_bench.py`, Duet-Connect `wallet_tour.py`.

### Later on December 22

- **Installed:** the `fleet` plugin at user scope (brief, model guard, device guard). Restore: `~/.claude/backups/fleet-2026-12-22/restore.sh`. Kill switch: `touch ~/.humanshaped/fleet/guards-off`.
- **Merged:** version pathway (fleet 7); shared instructions (template 16, 17, 18 and the app pull requests); shorter skill descriptions and per-app plugin lists (template 14, fleet 8); Human Shaped tests (template 15); Bsky Dreams tests (136); the test standard (template 13).
- **Listing, measured:** Archive Watch 89,020 to 66,327 characters, GarageDoor to 52,943. The targets (40,000 and 25,000) are missed.
- **Memory notes:** 56 removed and 18 edited, backed up. 12 about models and pacing wait for the owner.
- **To ask about, then Claude merges:** Ear Drama 10, 11, 13, 14 and its shared-instructions pull request; Archive Watch 23.
- **Never observed:** the Mac window tool and browser wrapper since their fixes; anything on a device; the Bsky Dreams UI tests whose checks changed (they need a signed-in account and post to it); humanshaped.org after the merge.
- **Open:** ship guard and `/fleet:ship` (package 10, second half); package 9 (old hooks and stale checkouts, GarageDoor and ACR Helper in `fleet.json`); package 11 (press pages); about 170 Human Shaped tests that match source text; Ear Drama's and Archive Watch's test cleanup.

### Evening, December 22

- **Merged:** Apple jobs build once per change (template 29 and all five Apple apps; each showed a main run that skipped the Mac jobs). Leftover cleanup and its wait guard. Press pages for six apps. Old session hook retired from the template (30). Template sync to every app.
- **Final review (package 13):** the brief arrived in 1 to 2 seconds in nine folders and an unnamed launch was refused. Misses, and what happened:
  - Sync broke four press pages: fixed, and the sync now rebuilds them (fleet 14).
  - Brief missed older sessions, failed checks, the version line, and the model; `/fleet:upstream` was missing: fixed (fleet 15, template 31). Installed 1.0.3.
  - GarageDoor and ACR Helper lacked the shared instructions: fixed (PR 4 in each).
  - Skill listing targets are missed in every folder (Apple apps 53,000 to 67,000 against 40,000; others 31,000 to 72,000 against 25,000). Built-in and Anthropic skills take about 12,500, so 25,000 needs a new target. Not yet measured since GarageDoor and ACR Helper lost their duplicate copies.
- **Never observed:** the cleanup's recording, question, session-end stop, and `/fleet:cleanup` on this Mac; `/fleet:upstream`; a new session on 1.0.3; cloud sessions; the Mac window and browser tools; anything on a device.
- **For the owner:** restart the sessions opened before the plugin (UniversalAppTemplate, Ear Drama), and the Mac.
- **Open:** test cleanup (Human Shaped source-text tests, Archive Watch, Ear Drama).

### Overnight, December 23: test cleanup

- **Human Shaped** (template 32): 1,980 tests, 76 deleted, 21 added. Cohort panel, paired-phone button, Zoom keep-a-copy, and dark-mode flash have no test.
- **Archive Watch** (31): 23 of 358 test files deleted; the flaky join-code test fixed.
- **Ear Drama** (22, then 23 and 24, every test file read): 873 net JavaScript checks, 135 Swift and Kotlin tests, and 51 Python checks removed. Nothing checks the tvOS pill overlap or Now Playing on tvOS tabs; many Swift suites run in no workflow.
- **testproof** crashed on a deleted test file: fixed (template 33), plugin 1.0.4.
- Every package in SYSTEM.md section 10 is built. Misses stay as listed under the final review.
