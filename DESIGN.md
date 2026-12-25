# hsFleet: the design of the page's heart

*Written December 17, 2026, for LOOP.md items (i), (j), and (k); binding once the
owner answers the questions at the end. Mockups (phone light, desktop dark):
`/private/tmp/claude-501/s/100809360458/scratchpad/hsfleet-design/mock-390.png` and `mock-1280.png`.*

The owner, December 17, 2026: "I want the fleet to run by itself and allow me to
understand a global view of how all of the apps are doing and what needs to be
done on each one next. It should be the best action-oriented dashboard. It
should help in identifying features to work on next, keep track of all agentic
work being completed, and should help in making sure that I continue to work on
each app during/given each week's token allowance."

Four questions, in this order, are the whole first screen: **what needs me**,
**what should each app get next**, **what did agents do**, and **where should
this week's allowance go**. Everything else moves to a second view. Three
rules hold every part:

1. **Quoted or counted, never written.** Every item on the page is a quotation
   from an app's own file, a fact from GitHub or Pulse, or a count. No model
   writes a list, a summary, or a name (AGENTS.md: "No AI-written lists or copy
   in the product"). Fixed sentences in `fleet.js` are written once by a person.
2. **Every item links to its source**, to the line when there is one.
3. **It informs; it never nags.** No streaks, no red for "not worked on", no
   "you should". It never claims to know the owner's remaining allowance.

## 0. Redesign, December 18, 2026: supersedes rule 1 and section 1

The owner, December 18, 2026, looking at the live page: "almost none of the
information is designed for (or is understandable) by a human. Each page is
just a list of things that have happened at some point for each of the
repositories. Particularly the 'Needs You' section. What does any of this mean
and what I am supposed to do with any of it. In no way does this view help to
simplify or create consistency across all of my apps."

**What went wrong.** Rule 1 ("Quoted or counted, never written") made the page
quote agents' shorthand from loop logs ("Credentials in a cohort on another
subject.") as if a fragment were an action. And the page was organized by
repository and by event, so no screen ever set the apps side by side against
one standard, which is the one thing the research said a fleet page is for.

**Why:** a person can act only on a sentence that says what to do and why. A
fleet becomes consistent only when every app is measured against the same
short list and the gaps are visible in one look.

**How to apply:** the three rules are now:

1. **Facts are counted; hand-offs are written for a person.** A fact (a
   version, a count, a state) comes from GitHub, a store, or Pulse. Anything
   the owner is asked to do is a *hand-off*: written in plain words by the
   agent handing it over, in the fixed shape below, linked to its source. The
   page never shows a log fragment as an action. The rule against AI-written
   copy protects the apps and anything that speaks as the owner; a hand-off
   speaks *to* the owner, and has always been agent-written.
2. **Every item links to its source.** Unchanged.
3. **It informs; it never nags.** Unchanged.
4. **Same standards, every app.** The first screen is one grid: a row per
   app, a column per standard. A gap is a cell, not a paragraph.

### The first screen ("Fleet", the default view)

Top to bottom:

1. **One summary line**: how many apps, how many cells are met, how many
   hand-offs wait, when collected.
   Directly under it, failed runs (section 10).
2. **For you**: hand-off cards, at most five shown, the rest behind "All N".
   Grouped by what the owner does, not by app: **Decide**, **Review**,
   **Do by hand**, **Write**. Within a group, things that block other work
   first, then the shortest. Each card: the title, one sentence of why, the
   one step, a rough time, the app's name, and one link or button that goes
   straight to the place the step happens. Optional items are in a quiet
   list under the cards, never among them.
3. **The grid**: rows are the apps (then the template and the skills
   repository under a "Tooling" divider, with only the columns that apply).
   Columns are the standards in the table below. Each cell is a mark and at
   most three words. Choosing a cell opens one line under the row: what is
   so, what is missing, who acts, and the link. A footer row
   counts how many apps meet each standard.
4. **Next for each app**: one plain sentence per app (from its hand-off
   file), with Copy prompt. No bars, no hours.

Agent work, pull requests, and the template detail stay as their own views.
"Worth watching" and the hours bars leave the first screen.

### The standards (the grid's columns)

| Column | Met when | Otherwise |
|---|---|---|
| In the stores | Every store the app is in serves the repository's version | "In review", "1.2.13 not shipped", "Rejected"; a web-only app shows a dash |
| Checks | No workflow is failing | "1 failing" |
| Health | Pulse reports ratings and crashes, and nothing is over its line | "Not measured" when the app has no Pulse; the reading that is over |
| Template | Shared files are current | "Behind 3" |
| Public pages | Support and privacy pages answer on the app's own site, deletion has a page where sign-in exists | the missing page |
| One address | Site, listing, and review contact name the app's one support address | what still differs (from the open rollout) |
| Announced | The latest release is announced or declined on purpose | "2 not announced" |
| Your words | The owner's line, paragraph, and who-it-is-for are written | "2 to write" |

Marks (never color alone): a filled dot for met; an open ring for work an
agent can do; a solid square with "You" for work only the owner can do; a
clock for waiting on someone else (a store review); a dash for does not
apply; a question mark for not measured. One legend line under the grid.

### The hand-off file (`handoffs/<app id>.json`)

```
{
  "app": "ear-drama",
  "checked_on": "2026-12-18",
  "next": {"title": "...", "why": "...", "source": {"label": "...", "url": "..."}},
  "for_you": [{
    "id": "ear-drama-carplay",
    "kind": "decide | review | do | write",
    "title": "Verb first, at most twelve words, no file names or codes",
    "why": "One sentence: what this changes for the people who use the app, or for you.",
    "step": "The one thing you do, and where.",
    "link": {"label": "Open the pull request", "url": "https://..."},
    "minutes": 10,
    "blocks": "What waits on this, or null",
    "optional": false,
    "waiting_on": null,
    "source": {"label": "SCRATCHPAD.md, Waiting on you", "url": "https://..."},
    "check": {"type": "pr_open | none", "repository": "...", "number": 6}
  }],
  "waiting_on_others": [{"title": "...", "who": "Apple", "since": "2026-11-14", "source": {...}}],
  "retired": [{"was": "the old fragment", "reason": "why it no longer needs the owner", "on": "2026-12-18"}]
}
```

Two optional fields make the fleet's sameness visible:

- `series` (a slug such as `own-words`): the same job in several apps. Items
  sharing a series show as ONE card with a row per app. The card's title, why,
  and step come from `handoffs/_series.json`. Five apps each needing the
  owner's own description is one job, not five.
- `choices` (on a `decide` item): two to four options, each a short label and
  an optional note, at most one marked `recommended`. The page lists them for
  reading; it has no inputs.

The reader test for every title, why, and step: someone who has never opened
the repository can tell what to do and why it matters. `tests/test_handoffs.py`
holds the shape, the lengths, and a ban on file names, code names ("P4",
"D15b"), and jargon in titles. The collector drops a hand-off whose check
says it is done (a merged or closed pull request) and reports a file older
than fourteen days as stale. An agent that leaves something for the owner
adds a hand-off. `python3 tools/handoffs_due.py` lists the hand-offs whose source
file has changed since it was quoted, so a session rereads only those.
The weekly reviewer rereads up to ten of them (REVIEWER.md step 3b;
the owner approved the added usage on December 21, 2026).

### As built, December 21, 2026

- **The grid comes first.** Order on the first screen: summary line, the grid with its legend,
  For you, Next for each app. **Why:** the owner's second complaint was that nothing showed
  consistency across the apps, and under five cards the grid sat 1,650 pixels down.
- **Which five cards show.** Every hand-off is ranked across the whole fleet: what holds up other
  work first, then the shortest. The first five are shown under their Decide, Review, Do by hand,
  and Write headings; "All N" opens `#/for-you`. **Why:** taking the first five in heading order
  showed only decisions and hid a two-minute job that unblocks a release.
- **One job across apps is one card.** Items that share a `series` collapse into one card that
  lists each app with its own link; its words come from `handoffs/_series.json`. Optional items
  collapse apart from required ones. A `decide` item may list `choices`, shown as a read-only list.
- **The grid on a phone** is one block per app listing only the cells that are not met, with
  "3 of 8 met" beside the name, and the footer as a two-column list. **Why:** eight columns in a
  sideways scroller never show a whole row at 390 pixels, and the question on a phone is what is
  missing here. The side-by-side comparison is the desktop table.
- **Two kinds of rule for a hand-off file.** Shape (`tools/handoffs.py: shape_problems`) is what
  the collector enforces: a file that fails is skipped and named in `errors`. How titles are
  written (`style_problems`) is held by `tests/test_handoffs.py`, which the collection workflow
  runs first, so a title that breaks a rule stops the workflow before it collects. Fix the title.
- **Standards are computed in `tools/standards.py`** from what the collector already holds, and
  written to each app as `standards`; `handoff` sits beside it. The page computes neither.
- **What is not measured, and says so:** health for an app with no Pulse; whether a newer version
  is in review for an app with no Pulse; stores that number releases their own way (Roku, Fire
  TV); your words and announcements for an app with no promotion notes on its own branch.
- **Left the first screen:** Needs you (quoted notes, held and Ask first pull requests, Pulse items),
  the hours bars and the due order, Agent work this week, and Worth watching. The app page shows
  the app's hand-offs and its row of standards; its quoted next-work lines sit folded under
  "Also open in its notes".

### The version path (added December 22, 2026)

Each row of Next for each app carries one line: the version, the furthest stage with evidence,
and the first thing not yet shown ("1.3.13: built; not yet seen on iPhone or Apple TV."). A
missing idea line is said and hides nothing after it. What could not be read is "not measured",
and a release declined on purpose never reads as announced. It links to the app's page, which lists
the six stages of SYSTEM.md section 8 with the grid's marks and what proves each one. Every platform,
seen or not, sits inside "Seen on a device", the stage it proves. Where one could not be seen, the
page links to the written reason and never quotes it. Only build and test checks decide "Built". The page
computes nothing: `tools/pathway.py` does. **Why:** one sentence answers where a release stands
without a ninth grid column, and the detail is one tap away.

## 1. What the owner sees first
### Views
One hash-routed page, five views, one `VIEWS` list read by both the tabs and the
router (the Pulse lesson: they disagreed once and a tab looked dead).

| View | Route | Holds |
|---|---|---|
| **Now** (default) | `#/` | Needs you; Next for each app; Agent work this week (short); Worth watching |
| Agent work | `#/work`, `#/work/2026-12-09` | Every session, pull request, loop tick, and scheduled run, one week at a time |
| Apps | `#/apps`, `#/app/ear-drama` | One page per app: all its next items, owner items, Features to consider, five weeks of work, facts (version, release, workflows, stores, Pulse) |
| Pull requests | `#/prs` | Today's full Pull requests section, unchanged |
| Template | `#/template` | Drift, shared files by app (Current or Behind by N files, with the list), skills, plugins, upstream candidates, older layouts, accepted differences |

**Moves off the first screen:** the card per app (to Apps), drift and skills
lines, Could go upstream, plugin lines (to Template), the full pull request list
(to Pull requests; only Ask first and held ones reach Needs you). The Now view has no
per-app cards at all.

### Now, top to bottom
1. **Header**: "Week 2 of 7 · Wednesday Dec 16, 5:00 AM to Wednesday Dec 23,
   5:00 AM · Collected 2:25 PM".
2. **Needs you**: only what an agent cannot do. One row per app, in the same
   order as Next: the first item quoted, its source, its date when the text
   carries one, and "N more" linking to the app page. Sources: held pull
   requests, Ask first pull requests, Pulse decide items, the owner sections of
   the app's state files (section 2), and the fleet's own `LOOP.md` "Waiting on
   the owner". Empty: "Nothing is waiting for you." plus what was checked.
3. **Next for each app**: one row per active app, in the suggested order
   (section 4). Each row: name, days since an agent last worked on it, the next
   action quoted with its source, five weekly bars, and **Copy prompt**. The
   order's rule is printed under the heading in one sentence.
4. **Agent work this week**: one line per session, named from its commits
   (section 3); fleet upkeep collapsed to one line and "not counted as app work".
5. **Worth watching**: only things that can change and that someone will act on
   (below). Then a collapsed "Accepted on purpose (N)".

### Making the quiet items quiet for good
Today's eleven watch items are three kinds, and none belongs on Now:

| Today's item | Count | Where it goes | Why |
|---|---|---|---|
| A skill copy shadows the plugin | 4 apps | Template view | Template upkeep is the fleet loop's work, not the owner's |
| No Pulse yet | 4 apps | A fact on the app page ("No Pulse yet") | A permanent state until the owner sets credentials; a fact, not a task |
| Older CLAUDE.md layout | 3 apps | Template view, as LOOP.md item (d) | Fleet work already queued |

Every rule gets a `scope`: `product` (may show on Now) or `fleet` (Template view
only). Worth watching on Now holds only `product` rules: a next-work line dated
more than 60 days ago, a store review waiting more than 14 days, stale Pulse, a
quiet branch, a release far behind.

**Accepted on purpose** is a manifest list, each entry with its reason, so a
difference kept by choice never shows again:

```json
"accepted": [{"app": "ear-drama", "rule": "skill-shadows-plugin", "since": "2026-12-17",
  "items": ["catalog-experience-design", "cloud-appstore-submission", "store-metrics-pipelines",
            "store-submission-playbook", "uniform-imagery-design"],
  "reason": "Kept for their own text when the copies left (LOOP.md tick 7)."}]
```

Rules return `{message, items}` instead of a bare sentence. An item listed in an
accepted entry is removed; a new item still shows, alone. If none of an entry's
items appear any more, the Template view lists the entry as "no longer needed"
so the list cleans itself. An entry with no `items` accepts the whole rule for
that app. Only an entry written with a recorded reason is added; the other
apps' shadows stay visible in Template until a session removes the copy or
records why it stays.

## 2. The next action per app
### Sources, in priority order
Every candidate carries `who`: `agent` or `you`. **Next** shows the first
`agent` candidate; every `you` candidate goes to Needs you.

| # | Source | Becomes | `who` |
|---|---|---|---|
| 1 | Pulse: a store state in the `stop` class (rejected, removed) | "App Store rejected 1.52.23 for Apple TV." | agent |
| 2 | Pulse: `vitals.live_clusters > 0` | "2 live crash clusters on Android." | agent |
| 3 | A failing workflow (latest run) | "The Social post workflow failed at 12:30 PM today." | agent |
| 4 | An automatic pull request whose checks fail | "Pull request #12 would merge itself but its checks fail." | agent |
| 5 | The first open item of the first next-work section in the app's state files | the item, quoted | agent |
| 6 | The first row of the parity file with a Planned cell | "Profile interaction graph: planned on iOS." | agent |
| 7 | The oldest open issue | the issue's title, quoted | agent |
| 8 | The newest commit is over 60 days past the last version tag | "The newest commit is 74 days past v1.4.0." | agent |
| - | Held and Ask first pull requests, Pulse decide items, owner sections, legend marks meaning an owner decision | Needs you | you |

Sentences in rows 1 to 4 and 6 to 8 are fixed templates in `fleet.js` filled
with data. Row 5 is a quotation. Nothing else.

### The state files the collector reads
Per app, `state_files` in `fleet.json` (default `["SCRATCHPAD.md",
"AUTONOMOUS_PROGRESS.md"]`), read from the clone the collector already makes.
What each app records today, read from `origin` on December 17:

| App | Next-work headings found | Owner headings found | Questions, declined | Lacks |
|---|---|---|---|---|
| Template (the shape apps start from) | `- **Next actions**:` bullet in `## Current state` | none | `## Open questions`, `## Out of scope (intentionally)` | nothing |
| Archive Watch | AUTONOMOUS_PROGRESS `## Backlog` (tables with a state column; legend `done · blocked on data · owner decision · open`) | SCRATCHPAD `### Open owner items (nothing else is blocked)`, numbered `0-NEW-2026-10-08.` | none | a next-work section in SCRATCHPAD (it points to `docs/WATCH-TOGETHER-ROADMAP.md` in prose) |
| Ear Drama | BACKLOG-LOOP.md `## Batches (in order)` and `## Round N batches`, checkboxes | SCRATCHPAD `- **Waiting on you**`, BACKLOG-LOOP `## Waiting on the owner`, LOOP-PLAN `## Needs Ben` | `## Open questions`, `## Out of scope (intentionally)` | a next-work section in SCRATCHPAD |
| Tidbits Trivia | SCRATCHPAD `## Next up (see docs/HANDOFF.md §6 ...)`, paragraphs; AUTONOMOUS_PROGRESS `## Steps` with `[done]` marks | none | none | owner section; `## Next version (owner rulings, ...)` holds rulings, not tasks |
| Bsky Dreams | `### Next for Web`, `### Next for iOS` | none | `## Open Questions` with `### Web`, `### iOS`, `### Both`, struck items marked RESOLVED or FIXED | PARITY.md (its table is `## Feature Parity Status` in SCRATCHPAD) |
| CentMemo | AUTONOMOUS_PROGRESS `## Resume here (...)` | SCRATCHPAD `- **Blocked on Ben**:` | `## Out of scope (intentionally)` | Open questions |
| Human Shaped (site branch) | BUILDER-LOOP.md `## Backlog` (all checked today) | BUILDER-LOOP `## For Ben`, LOOP-PLAN `## Needs Ben` | none | SCRATCHPAD.md and PARITY.md |

Manifest values that follow: Ear Drama `["SCRATCHPAD.md", "BACKLOG-LOOP.md",
"LOOP-PLAN.md"]`; Human Shaped `["BUILDER-LOOP.md", "LOOP-PLAN.md"]`; Bsky
Dreams `"parity": {"file": "SCRATCHPAD.md", "heading": "Feature Parity Status"}`;
Human Shaped `"parity": null`. No app file is changed to suit the page.

### The parser (`tools/statefiles.py`, standard library)
**Sections.** A section is a Markdown heading (any level) or a bold label that
starts a bullet (`- **Waiting on you**`). Its title is the text before the
first parenthesis, colon, or dash, trimmed, compared case-insensitively. It
ends at the next heading of the same or a higher level, or, for a label, at the
next bullet at the same indent. Fenced code, HTML comments, and blockquotes are
skipped.

**Aliases** (one table, in the collector; `{owner}` takes each word in the
manifest's `owner_words`, default `["Ben", "you", "the owner"]`):

- next work, in this order: `Next actions`, `Resume here`, `Next up`,
  `Next for *`, `Backlog`, `Batches`, `Round * batches`, `Queue`, `Steps`
- owner: `Waiting on {owner}`, `Blocked on {owner}`, `Needs {owner}`,
  `For {owner}`, `Open owner items`, `Owner: only you`
- questions: `Open questions`; declined: `Out of scope`

`Next version` is deliberately absent (Tidbits uses it for rulings). Files are
read in `state_files` order and, within a file, the first matching alias in
alias order wins; Tidbits keeps many dated `## Current state (...)` sections,
and only the first in the file counts.

**Items.** The top-level list items of the section (`-`, `*`, `+`, `1.`,
`0-NEW-...`). An item is closed, and skipped, when it is a checked box
(`[x]`), carries `[done]`, is struck through whole (`~~...~~`), or starts with
DONE, RESOLVED, or FIXED. A table row is an item; its state is the first mark
in its last cell, read through the file's legend. With no list items, the
section's paragraphs are the items. If every item is closed: "Nothing open in
BUILDER-LOOP.md's Backlog." and the next source is tried.

**Legends.** The parser reads each legend line near a table (`## Legend` or a
line of marks and words) into mark-to-word pairs. Words decide meaning, not
marks: `shipped`, `verified`, `complete`, `done` are done; `planned`,
`future`, `open` are to consider; `in progress` is under way; `built, not
verified` (Ear Drama's meaning of U+1F6A7) is under way and counted, never
listed; `out of scope`, `deferred`, `blocked`, `n/a` are closed; `owner
decision` sends the row to Needs you. A mark with no legend counts as unknown
and is never listed.

**The quotation.** Markdown is stripped (emphasis, code ticks, links to their
text), then the first sentence is kept, up to 200 characters, cut at a word
with "..." if longer. The words are never changed. The source is
`https://github.com/{repo}/blob/{sha}/{file}#L{line}`. The date is the first
`YYYY-MM-DD` or "Month D, YYYY" in the item or its heading; with none, no date
is shown. An item dated over 60 days ago reads "dated Jul 3" in muted text and
raises the Worth watching line "Its next-work line is dated 5 months ago."

**When nothing is known**, the row says which: "No next-work section in
SCRATCHPAD.md." or "Could not read SCRATCHPAD.md: the clone failed." Its Copy
prompt asks a session to find the next item with the owner (section 5).

### Features to consider (app page only)
Four lists, each item linked to its source, eight per list then "N more":

- **Planned in the parity file**: one line per row with a to-consider cell:
  "Profile interaction graph: planned on iOS." Ear Drama's 591
  built-not-verified cells are one fact line, never items.
- **Open questions**: the open items of the questions section, quoted.
- **From reviews**: Pulse's lowest new review when it is 3 stars or fewer,
  quoted with its store and stars. No reviewer names.
- **Open issues**: title, age, and whether a person or a form or bot opened it.
  No author names.

Below them: "12 ideas declined on purpose", linking to the Out of scope section.

## 3. Agent work
### What already exists at $0
| Source | Read how | Gives |
|---|---|---|
| Commits on the default branch | `git log --name-only` with trailers, in the existing blob-less clone (commits and trees, no old contents) | `Co-Authored-By: Claude ... <noreply@anthropic.com>`, `Claude-Session: https://claude.ai/code/session_...`, time, subject, files |
| Merged pull requests, 35 days | one API call per repository (`pulls?state=closed`) | head branch, author, merge commit |
| Loop logs | tick lines (`Tick 31, 2026-10-22`, `**Tick 7, December 17, 2026, 6:05 PM.**`) in each app's state files and the fleet's LOOP.md | ticks per week |
| Scheduled cloud runs | the fleet's `reviews/LOG.md` lines | runs per week, and their outcome |

### Attribution rules (in order)
1. A `[bot]` author: **automated**, counted, never agent work.
2. The commit of a pull request whose head branch starts with `fleet/`, or a
   commit whose files are all on MERGE-POLICY's shared list: **fleet upkeep**,
   shown once across the fleet, never as an app's attention. (Today's five
   `fleet/skills-from-plugins` merges would otherwise read as work on Bsky
   Dreams, whose last real work was November 23.)
3. A Claude co-author line with a `Claude-Session` link: **agent work**, in
   that session.
4. A Claude co-author line without one: agent work in "no session link", one
   group per day.
5. A squash merge, subject ending `(#N)`, with neither: credited to pull
   request N and its author kind (head `claude/` or `fleet/`, or "Generated
   with Claude Code" in the body, means agent).
6. Anything else: **other commits** (by hand, or older sessions).

One session can span repositories and days (this design's own session touched
six). It is listed in each app it touched, marked "also in Ear Drama, CentMemo".

### A session's name, and a week's row
A session is named by the **subject of its oldest commit in that week**, as
written, linked to the session URL: "Design audit: every app surface, the
defects found, and the plan, 77 commits, Dec 16, 8:38 AM to Dec 17, 2:12 PM."
No summary is generated. A week's row in the Agent work view: `Archive Watch ·
2 sessions · 78 commits · 24 hours with commits · 1 pull request merged by an
agent · 47 automated commits · 0 loop ticks`, then the sessions, the pull
requests, and the scheduled runs.

### What cannot be known
**Tokens spent per session are not in git**, and the page says so in its
footer. The proxy, from cheapest and most honest down:

- **Hours with commits**: the number of distinct clock hours (owner's time
  zone) holding at least one agent commit for the app. Robust to a session
  left open for days, and never fractional.
- Sessions and commits, as counts.
- **An optional usage reading**, only if the owner says yes (question 1): when
  he tells a session his weekly figure from `/usage`, the session adds one
  trailer to its last commit, exactly `Week-Usage: 38%`. The collector reads it with the commit's time. Two readings in the same week
  bracket the sessions between them; the page shows "Your readings: 12% at
  9:10 AM Dec 16, 38% at 8:15 PM Dec 17", never an estimate. For a session
  that makes no commit, the same reading goes in the fleet repository's
  `usage/LOG.md`, one line: `December 17, 2026, 8:15 PM | 38% | ear-drama`.

## 4. The week
### Configuration
`"week": {"reset_weekday": "wednesday", "reset_time": "05:00", "time_zone":
"America/Denver"}` in `fleet.json`. The collector computes the current week and the four before it with `zoneinfo`
(so a daylight-saving change is exact) and writes their starts into the data.

### Attention
Per app per week: hours with commits, sessions, and agent commits. Shown as
five bars (four past weeks pale, this week solid) on **one shared scale across
all apps**, so the bars compare; each bar's label says its number and week.
Color never carries the count.

### Which apps are due, and the order
`due = days since the app's last agent work (cap 28) + waiting`, where
`waiting` comes from one `DUE` table in `fleet.js`:

| Waiting | Adds |
|---|---|
| A store rejection or a live crash cluster (Pulse) | 7 days |
| A 1 or 2 star review in Pulse's window | 3 days |
| A failing workflow | 2 days |
| A store review waiting more than 14 days | 2 days |

Owner-only items add nothing: they wait on him, not on a session. Inactive
apps are left out. Ties go to the older last work, then by name. With no agent
commit in five weeks, the last commit by a person is used and the row says
"no agent work in 5 weeks". The rule is printed under the Next heading in one
sentence (see the mockup). Today it gives Bsky Dreams (24), Ear Drama (14),
CentMemo (7), Archive Watch (0 + 4), Tidbits Trivia, then Human Shaped.

The row says "24 days ago", never "overdue", and nothing turns red as time
passes. The header shows "Week 2 of 7" and the reset times, never an allowance.

## 5. Starting a session from the page
**Replaced December 22, 2026.** The owner: "Any prompt I would copy from the
fleet interface (if we continue with that model), must be based upon the very
last updates we made for the app and not whatever was last updated within the
fleet interface." Copy prompt is now one fixed text, the same for every app but
for the name (`promptFor` in `fleet.js`; SYSTEM.md section 2). It carries no
item, link, date, or count, and sends the session to its own brief. It sits on
each app's page and on every row of Next for each app. A cell of the grid no
longer has one: the text cannot name the cell, so the cell keeps its link. The
text below, down to "This is how apps gain", is kept as the record of what it
was.

**Copy prompt** copies text built only from fixed sentences and the app's own
data. The template, exactly:

```
Work on {name} ({repository}, branch {branch}).
The fleet page lists this as next, from {file}, "{section}":
"{quotation}"
{source_url}
Also open in this app: {up to three other candidates, each "fact (url)"}.
Read AGENTS.md (or CLAUDE.md where there is none) and SCRATCHPAD.md first.
If this item is already done, correct {file} and take the next open item
there. Do this one item, verify it the way the app's docs say, and record it
in SCRATCHPAD.md.
```

The "Also open" line is dropped when there is nothing else. When nothing is
known, the prompt is:

```
Work on {name} ({repository}, branch {branch}).
The fleet page found no open next item in {files read}.
Read SCRATCHPAD.md, the parity file, and the open issues, then ask me which
to do next as one multiple-choice question, recommendation first. Write my
answer as the first item under "Next actions" in SCRATCHPAD.md's Current
state, then do it.
```

This is how apps gain the template's `Next actions` line, by the owner's
choice, with no fleet pull request.
The button reads "Copied" for two seconds; if the clipboard is refused, the
prompt opens in a native `<dialog>` with the text selected. The app page shows
the local folder (`local_dir`, for example `~/Documents/GitHub/Duet-Connect`
for CentMemo) and a plain link to `https://claude.ai/code`.

**A one-click "start a cloud session" link: rejected for now.** No prefilled
repository-and-prompt address for claude.ai/code has been verified; most next
items name a device (the iPhone 12, the Duo, the Pixel) that a cloud session
cannot reach; and one click would spend allowance without the owner's choice.
Revisit when a probe shows a prefilled address works and items say whether
they need a device.

## 6. States and density
- **Loading**: "Loading the fleet." **Empty**: "No apps in fleet.json."; Needs
  you: "Nothing is waiting for you. Checked pull requests, Pulse, and 6 apps'
  state files."
- **Error**: data unreachable: a banner with Retry. A source that fails says
  so in its own place ("Could not read commits"), never a zero or a blank bar.
  A render throw: "A bug in fleet.js, not a data problem."
- **Stale**: collected more than 26 hours ago: "Collected 2 days ago; the
  schedule may have stopped." linking the workflow's runs.
- **390 first.** Rows stack: name and days ago on one line, the quotation, the
  source, then bars and Copy prompt on one line. Needs you clamps each
  quotation to two lines on a phone. At 1280: Needs you rows are app, quote,
  source in three columns; Next rows are app, quote and source, bars, button.
- **Light and dark** from the existing tokens; no tinted boxes on lists.
- **Words**: only facts, refusals, and warnings. Plain sentences a person says
  aloud; 12-hour times ("2:25 PM"); Oxford comma; no emojis anywhere,
  including quotations' parity marks, which the page drops or names.

## 7. Data contract
### New in `fleet.json`
| Field | Where | Meaning |
|---|---|---|
| `week` | top | reset weekday, time, time zone |
| `owner_words` | top | words that name the owner in owner headings |
| `accepted` | top | differences kept on purpose: `app`, `rule`, `items`, `reason`, `since` |
| `state_files` | app | files to parse, in order |
| `parity` | app | `{file, heading?}` or `null` |
| `local_dir` | app | the checkout's folder name, shown on the app page |

### New in `data/fleet.json`
```json
"weeks": [{"start": "2026-12-16T12:00:00Z", "end": "2026-12-23T12:00:00Z"}],
"upkeep": [{"repository": "bhwilkoff/Ear-Drama", "number": 2, "title": "...", "merged": "..."}],
"scheduled_runs": [{"when": "...", "task": "weekly reviewer", "outcome": "queue empty (test run)"}],
"apps": [{"next": {
    "candidates": [{"kind": "pulse|workflow|pr|state|parity|issue|release", "who": "agent|you",
      "text": "...", "quoted": true, "dated": "2026-11-16",
      "source": {"label": "SCRATCHPAD.md, Next for Web", "url": "...#L98"}}],
    "found": [{"file": "SCRATCHPAD.md", "section": "Next for Web", "role": "next|owner|questions|declined", "line": 98, "open": 3}],
    "missing": ["Open questions"], "errors": []},
  "features": {"parity": [], "questions": [], "reviews": [], "issues": [], "declined": 12, "unverified_cells": 0},
  "work": {"last_agent_work": "2026-11-23T20:33:20Z", "weeks": [{"start": "...", "hours": 24,
    "agent_commits": 78, "other_commits": 0, "automated_commits": 47, "ticks": 0,
    "sessions": [{"url": "https://claude.ai/code/session_...", "name": "Design audit: ...",
      "commits": 77, "first": "...", "last": "...", "also_in": []}],
    "no_session_link": [{"day": "2026-12-16", "commits": 2}],
    "prs_merged": {"agent": 1, "owner": 0, "bot": 0}, "usage": [{"when": "...", "percent": 38}]}]}}]
```

Candidates are in section 2's priority order. Due order is computed in
`fleet.js`, so the rule lives in one testable table.

**Public-safe.** Only public repositories and Pulse's public JSON; no revenue,
no private repositories, no issue or review author names. Session links are
already public in commits and open only for the owner.

### What each collector source reads
State files and commits come from the clone the collector already makes
(`git show HEAD:{file}`; `git log --since=35.days --name-only` with trailers;
the site branch fetched into the template's clone): no API calls. Merged pull
requests (`pulls?state=closed`) and open issues are one call each per
repository. Scheduled runs and usage readings come from this repository's
`reviews/LOG.md` and `usage/LOG.md`.

## 8. Build order
Each step ships alone, keeps the page working, and ends with a look at the live
page at 390 (a 390 iframe in a 520 window; headless Chrome stops at 500) and
1280, light and dark.

1. **Quiet for good**: rules return `{message, items}` and a `scope`; the
   `accepted` list; a Template view. Tests: an accepted item is hidden, a new
   one beside it shows, a spent entry is listed as no longer needed; negative
   control: an entry for another rule hides nothing. Look: none of today's 11
   on Now.
2. **The parser**, `tools/statefiles.py`, with fixtures cut from each app's
   real file (Archive Watch's numbered owner items and Backlog table, Ear
   Drama's label and checkbox batches, Tidbits' paragraphs and many Current
   state sections, Bsky's Next for Web and struck questions, CentMemo's Resume
   here, the site's For Ben). Negative controls: `Next version` is not next
   work; `[x]`, `[done]`, and struck RESOLVED items are skipped; a heading in a
   fenced block is ignored; Ear Drama's built-not-verified mark is never
   planned; no section gives "missing", never an item. Look: each quotation
   matches its file at the linked line.
3. **Next and Needs you**, with Copy prompt. Tests: a failing workflow beats a
   scratchpad item; `you` never reaches Next; the prompt equals the template
   character for character; a refused clipboard opens the dialog. Look: paste
   a prompt and check its repository and line.
4. **Agent work**, `tools/work.py`, tested on a git repository made in the
   test (trailers, none, a bot, a `fleet/` merge, a shared-files commit, one
   session in two repositories). Negative controls: bot and upkeep commits
   count zero hours; a Claude commit without a link lands in "no session
   link". Look: this week's sessions match `git log` in two apps.
5. **The week**: week starts (tests at 5:00 AM exactly and across the March
   14, 2027 clock change), the `DUE` table, shared-scale bars. Negative
   control: an owner-only item changes no order. Look: the printed rule,
   applied by hand, gives the order shown.
6. **App pages and Features to consider**, with the legend reader. Tests: Bsky's
   table inside SCRATCHPAD; Archive Watch's owner-decision mark reaches Needs
   you; eight, then "N more". Look: every item opens its source.
7. **Usage readings**, only if chosen: trailer and log parsers; a malformed
   line is reported, never guessed.

LOOP.md items (i), (j), and (k) close at steps 3, 4, and 5.

## Questions for the owner
1. **Usage readings.** Your weekly figure would be written into public commits.
   (a) *Recommended:* a `Week-Usage: 38%` trailer, only when you tell a session
   the figure; (b) a reading kept on your Mac and never published, so the page
   cannot show it; (c) no readings, only sessions and hours. At stake: whether
   the page can show where the allowance went, against your usage being public.
2. **Who starts the next session.** (a) *Recommended:* the page orders and
   prepares, and you start each session with Copy prompt; (b) also a weekly
   cloud session, Wednesdays after the reset, on the first due app whose item
   names no device; (c) that cloud session daily. At stake: "runs by itself"
   against allowance spent without your choice, and cloud sessions cannot reach
   your devices.
3. **Old owner items.** Archive Watch's open owner items date from October.
   (a) *Recommended:* show them as written with their date, and when an app's
   newest owner item is over 60 days old, its Copy prompt first asks the session
   to bring that list up to date; (b) hide owner items older than 60 days;
   (c) show only pull requests and Pulse in Needs you. At stake: a page that
   shows stale waits against one that might hide a real one.

## Decisions by the owner, December 17, 2026

1. **Usage.** The owner: "There has to be a cloud based way to do this. How could Claude.ai not have an api that can pull usage metrics!?" So the usage figure is to come from a source the fleet can read by itself, if one exists; the coordinator researches what Claude offers (an API, Claude Code's own usage data, the status line's rate-limit fields) and reports the facts before anything is built. Until then the page shows only the proxy (hours with agent commits) and says it is a proxy. The `Week-Usage` trailer is not built unless the research finds nothing better.
2. **Who starts sessions.** The owner, from Copy prompt. No cloud session starts work on an app by itself.
3. **Needs you is verified.** The owner: "If there is something that 'needs me' we should actually verify that is still true. That documentation needs to be updated so that only items that are current are shown. So, we need a step to make sure all 'needs me' items are actually true." This overrides the design's 'show stale items with their date'. Rules: (a) an item appears under Needs you only when it is verified: either the collector confirms it against a live fact (a store's review state from Pulse, a workflow run, an open pull request), or the app's notes carry a `Verified: <date>` mark newer than 14 days for that item; (b) anything else from an app's notes is not shown under Needs you; it is counted on that app's page as 'unverified notes' and becomes the first step of that app's copied prompt ('check each waiting-on-the-owner item against reality, remove what is done, date what is still true'); (c) the first verification pass is done now by the loop: for each app, check each waiting-on-the-owner line against real state (store status, the repository, released versions), and open a pull request in that app that removes finished items and marks true ones verified with the date; these are documentation-only pull requests reviewed by Claude.

## Additions, December 17, 2026: public pages, announcements, rollouts, digest

The owner: "the best action-oriented dashboard. It should help in identifying features to work on next, keep track of all agentic work being completed" and "We build for people. Not for machines or efficiency." These four follow from `strategy/PUBLIC-SURFACES.md` part (c), `strategy/PROMOTION.md`, and `ROLLOUTS.md`.

1. **Public pages as facts.** `fleet.json` gives each app a `public` block: its support address, the pages it should have (`kind`, `url`, and `planned_in` while an open pull request adds the page), its deletion route, and the pull requests that change its pages. `tools/surfaces.py` fetches each page over HTTPS (a plain User-Agent, 15 seconds, one retry) and records whether it resolves, the date it states, the addresses it shows, and whether each address's domain has a mail exchanger (DNS over HTTPS at Cloudflare's public resolver, because the standard library cannot ask for MX). It also reads the App Store's public listing for the live version, its date, and its Support link. Only a definite 404 or 410 is "missing"; any failure to reach a page is `could_not_check`, shown as such on the app's page and never as a finding.
2. **Needs you only when a person could be stranded or a store could reject:** a listed page or the store's support link that returns 404 (unless an open pull request is adding that page), a live page showing an address whose domain has no mail route, and a required deletion route that does not exist. Everything else is one quiet Worth watching line per app, and waits while that app's own pages pull request is open. The fleet writes no policy sentence and hosts none of these pages.
3. **Released, not yet announced** reads `PROMOTION.md` on the app's main branch: versions in the Announced table, versions on a "not announced, on purpose" line (not when the phrase is quoted), and how many of the owner's three slots still say "For the owner to write". It compares them with the live store versions. One quiet Worth watching line per app, never Needs you; the app's page lists every version and the unwritten lines.
4. **Rollouts** are issues labeled `rollout` in this repository, one box per app (`ROLLOUTS.md`). The collector reads open ones and those closed in the last 60 days. The Template view shows a grid; an app's page says how many are not yet here.
5. **The weekly digest** is `tools/digest.py`, run Mondays by `digest.yml`, written to `digests/<ISO week>.md` from the collected data, `data/usage.json`, and git history. No model writes it. It is never sent anywhere.

## 9. Numbers: Pulse on the fleet page (added December 24, 2026)

The owner: "I think the pulse metrics page should be folded into the fleet page with the opportunity to view each app with that level of specificity. However, it will require significant redesign and buildout." On who may see it: "I have no need to hide anything. Radical transparency for anything that doesn't compromise privacy."

Drawn with the dataviz, frontend-design, and product-pulse-dashboard skills. The code is the kit's (`tools/readings.py`, `page/numbers.js`); the data and this section are this fleet's.

### Where things are

| Address | What it shows |
| --- | --- |
| `#/` | After the grid, one table: a row for each app with a number, a column for each measure |
| `#/app/<id>` | The app's page as before, with its few headline numbers at the top |
| `#/app/<id>/downloads`, `use`, `search`, `stability`, `reviews`, `social` | A dated line for every series, then the splits, reviews, crashes, or mentions. Downloads holds the Google Play listing, Search the rising and falling searches and the sitemaps, Stability the Roku versions seen on devices |
| `#/app/<id>/program` | Posts: each network's counts, posts each day, and every post |
| `#/app/<id>/stores` | Each store track: state, version, build, and what is waiting |
| `#/app/<id>/workflows` | Scheduled runs that gave nothing, and what was seen |
| `#/app/<id>/crash/<cluster>` | One crash or freeze: our own line of code, people, builds, and the state of its fix |
| `#/app/<id>/number/<series>` | One number: a large line, its days in a table, and what it counts |
| `#/app/<id>/sources` | Every source, whether it was read, and when |

- The grid stays first (section 0: "The first screen is one grid"). The numbers come second because they inform; they ask for nothing ("It informs; it never nags").
- An app's page shows only the groups it has something for. An app with nothing says "No numbers yet." and has no empty tabs. A fleet with no Pulse at all has no table.
- One control, above the lines, sets the days for all of them: 28, 90, or all.
- On a phone each app is a block of two columns, and every line is full width. Nothing scrolls sideways.

### Comparing apps

Apps sit side by side only on a measure that one source counts the same way for each: App Store downloads, Google Play installs, site visits, search clicks, and each store's rating. Google Play counts installs per device and Apple counts first downloads, so the two are never added or ranked against each other. Small lines in a column share one scale. A column nobody has a reading for is not drawn.

### Saying honest things about gaps

Section 6 holds: "A source that fails says so in its own place", never a zero or a blank bar.

- Not read, Not set up, No rating yet, No days yet, and Too few to show are five different things and are written as such. Zero is drawn only when a source answered zero.
- A day not read is a gap in the line. A source that lists only days on which something happened (Fire TV installs, Android crashes) has a zero for a day it skipped, up to its newest day.
- A day still in progress is left out. A number is compared with the same length before it only when every day of both was read.
- Each source has its own normal lag. Past it, the number says "as of" its last day.

### Keeping history

A Pulse file keeps about a month of most series. `data/series/<app>.json` keeps every day ever read and is committed at each collection. A newer reading corrects a day; nothing removes one. Archive Watch's was recovered from its 277 commits of `ops/pulse.json`: up to 166 days, where the live file holds 28 to 94. At 30 series it grows by about 60 KB a year before compression, one line of the file for each series.

Splits, reviews, and mentions go to `data/numbers/<app>.json`, which is published and never committed, so a review someone deletes leaves the page at the next collection. The collector writes a `.gitignore` beside them.

### Size

Static files on GitHub Pages, no library. Compressed, December 24: the first view is 119 KB (77 KB of it `fleet.json`), and opening an app adds 16 KB. The limits are 150 KB and 100 KB. An app's files load only when one of its pages opens.

### Privacy, field by field

`readings.py` names what is published. Anything it does not name stays out, including any field Pulse adds later.

| From Pulse | Published | Left out |
| --- | --- | --- |
| Downloads, installs, visits, search, crashes by day | Every day | Nothing |
| Splits by country, device, version, source | Parts of 5 or more | Smaller parts, which are counted in "Everything else". Google Play gives its 12 largest and no total, and the page says so |
| Searches | The words, as Google gives them; Google already withholds rare ones | Any that hold an address, a phone number, or an account name |
| Reviews | Store, stars, date, words, whether it was answered | Who wrote it, their device, their country, the console link |
| Mentions | Where, date, up to 280 characters, the link to the public post | The author's name; it appears only inside the link they made public |
| Crashes | Kind, method name, error class, our own line of code, people, reports, builds, Android API, last day, the fix as written | Messages and traces, which can carry what someone typed; device models; console links |
| Store tracks | State, version, build, what is waiting, since when | The hand-written note, which can hold a store account number |
| Posts | Title, network, day, format, slot, counts, and a link while it is up | A network's own error text; the link to a deleted post |
| Sources | Read or not, when, and the code it answered | Its own error text, which can name an account or a key |
| Accounts, console links, money | | All of it |
| Cloud quota use | | Left out on purpose |

Words written by people pass through one filter that takes out addresses, phone numbers, and account names. Learner data never enters: Human Shaped publishes no Pulse, and one made for it may hold counts of sessions and sites, never a person or a cohort small enough to be one.

### The old addresses

An app's pages here hold everything its Pulse showed, so `/pulse/` on Archive Watch and Ear Drama forwards here (December 24, 2026): `#health` to `stability`, `#voice` to `reviews`, `#search` to `search`, `#reach` to `downloads`, `#engagement` to `use`, `#program` to `program`, `#ops` to `workflows`, a crash's address to that crash, and anything else to the app's page. `ops/pulse.json` stays; it is the source. The template keeps its own Pulse page for a person with one app and no fleet.

### What is left to build

Nothing. The four packages (clean the source files, bring in the other apps, the rest of Pulse's depth, forward the old addresses) are done. A new part of Pulse is either drawn or listed in `LEFT_OUT` in `readings.py` with its reason, and a test holds the kit to that.

## 10. Failed runs a day (added December 24, 2026)

The owner, December 24, 2026: "An occasional failure is okay, but dozens per day is not an effective or
efficient way to build software." The number is here so a regression is noticed. The code is the kit's
(`tools/failed_runs.py`, `failedRuns` in `page/fleet.js`); how it counts is in the kit's README.

- Under the summary line, one line and a bar for each of the 14 days ending yesterday: "Failed runs
  yesterday: 3. Target: 5 or fewer." Ours only; `failed_runs_target` in `fleet.json` changes the 5.
- A number read before the day ended says so: "as of 8:59 PM", in the fleet's time zone.
- A day over the target has a dot above its bar as well as color. A day not read draws nothing. "Not
  measured" is written, never 0. The bars have a text equivalent.
- Choosing it opens the over-target sentence, then yesterday and today by repository, ours and "GitHub
  never started" apart, each linked to that repository's failed runs.
- Over the target yesterday, the sentence names the repository and workflow that failed most. It also
  shows under Worth watching on that app's page, and clears itself. When a repository could not be read
  and the rest are already over, it starts "At least". Nothing else joins the first screen.
- A repository that answers 404 is gone or private: it leaves the count and the history.
