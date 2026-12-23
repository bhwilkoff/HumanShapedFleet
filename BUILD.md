# The cohesive-system build (started December 22, 2026)

Decisions are the owner's, by multiple choice on December 22. A session resuming this build reads this file, then LOOP.md.

## Decided

- **Sessions start as they do now:** open a folder, run `claude`. The session itself must be better than that today, and must read the repository's current state (fetched, live), never a snapshot the fleet page took earlier. A copied prompt carries no frozen status.
- **Scope:** every fleet repository plus GarageDoor and ACR Helper. Ear Drama only through pull requests while the owner works there.
- **Fleet sync may also carry** safety hooks, fixed-model agents, and the shared part of each app's instruction file, after a Claude review. Permission settings stay the owner's.
- **Models, enforced:** Sonnet runs sessions and builds; Opus designs and takes twice-failed bugs; Fable one at a time; a small model reads logs; a launch naming no model is blocked.
- **This build's budget:** one Fable at a time, up to three Opus, Sonnet for mechanical work. At a usage limit, wait and resume. The owner applies the extra reset at the first stall, or Thursday evening (December 24).
- **Pathway:** one path per version: idea, built, seen on a device, test build, store, announced. Announcing waits for the owner's words. One "ship" per version covers submission and release.
- **Simulators:** never on this Mac (memory and disk). Elsewhere they are fine.
- **The Mac and Chrome:** agents need them almost constantly. Build harnesses that capture and drive background windows while the owner works, so no asking is needed.
- **Tests:** each measures something specific in features, function, design, or copy, with a stated usefulness: what it measures, and what we would do if it failed. Research this before building.

- **Old tests:** delete the ones that cannot fail or that nobody would act on, one line of reason each in the commit.
- **Design and copy tests measure against documented expectations,** not a frozen "perfect" screenshot or sentence: native design language where possible, copy in the owner's voice, features that support human-shaped software, and the design and writing skills and guardrails. The apps keep improving.
- **A failing check gets fixed, quickly.** The point is the fix, not the block: whoever sees a failure fixes it and pushes. A merge waits only while that happens. No required-check settings are needed.

- **Claude merges everything.** The owner never merges by hand. Where a change needs their decision, a session asks it as a question and then merges. MERGE-POLICY.md calls that tier "Ask first", and "Ear Drama only through pull requests" reads the same way.

- **Apple runners (December 22, 2026):** current public Xcode everywhere, set in one shared workflow (`xcode-27`, never a beta); every app re-runs never-started jobs and builds Apple only when Apple files change. GitHub failed to provide a Mac to about 56% of Xcode 27 jobs and 39% of Xcode 26 jobs that day. Owned in the template: `docs/maintaining/REUSABLE-WORKFLOWS.md`, which also lists the media jobs that keep other runners.
- **Once per change (December 22, 2026):** macOS jobs build on the pull request and are not repeated on main after the merge; direct pushes, unpassed checks, and doubt still build. Pending: UniversalAppTemplate#29 waits for a GitHub Mac runner; merge it first, then open and merge the `apple-once-per-change` branches in Archive-Watch, Ear-Drama, Tidbits-Trivia, Bsky-Dreams, and CentMemo, and confirm one main run skips the Mac jobs.

## Waves

1. Skills reach sessions (done: descriptions restored). Research: background Mac harness; useful tests. Design (Fable).
2. Session start reads live state; shared hooks and agents; sync; per-app pull requests.
3. Mac and device harness; test usefulness standard applied.
4. The version pathway; promotion pages with the owner's slots empty; final review.
