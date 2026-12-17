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
- [ ] (d) Template version stamp, sync pull requests, and the three older apps moved to AGENTS.md.
- [ ] (e) Reusable workflows.
- [ ] (f) Rollouts as issues.
- [ ] (g) Changelog, showcase, support pages, post drafts.
- [ ] (h) Weekly digest.
- [ ] (i) A next action for every app, from its scratchpad, parity gaps, store state, and open work (decision 9).
- [ ] (j) Agent work per app per week: commits, pull requests, and loops (decision 9).
- [ ] (k) The week's attention: which apps have had work and which are due, to spread each week's allowance (decision 9).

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
