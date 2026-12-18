# Rollouts

A rollout is one change that every app should get, tracked in one place. The owner, December 17, 2026: "the best action-oriented dashboard. It should help in identifying features to work on next, keep track of all agentic work being completed." A rollout answers "which apps have this yet?" without anyone holding the list in their head.

## What it is

An issue in this repository with the label `rollout`. Nothing else makes an issue a rollout, and an issue without the label is never read as one. The page shows open rollouts and the ones closed in the last 60 days, in the Template view as a small grid (one row per app, one column per rollout), and on each app's page as "N rollouts not yet here".

## How to open one

1. Run `gh issue create --label rollout --title "<the change, in plain words>" --body-file <file>`, with a body of the shape below. The title says what changes for people, for example "One support address per app, on its own domain".
2. Write one line of context first, then one task-list box per app.
3. Do not put anything private in it: the issue and the page are public.

## The body

```
One or two plain sentences: what is changing and why it matters to the people who use these apps.

- [ ] Ear Drama ([pull request 6](https://github.com/bhwilkoff/Ear-Drama/pull/6))
- [ ] Tidbits Trivia https://github.com/bhwilkoff/Tidbits-Trivia/pull/5
- [x] CentMemo: already so, because ...
- [ ] Human Shaped: not started
```

Each box starts with the app's name exactly as the page spells it (`Ear Drama`, `Archive Watch`, `Tidbits Trivia`, `Bsky Dreams`, `CentMemo`, `Human Shaped`); the rest of the line is free text. A link is optional, and only links to github.com are kept. A box whose app cannot be matched is counted and ignored, never guessed. Boxes inside a code block are examples and do not count.

## When a box is ticked

A box is ticked when that app's own pull request has merged, whoever merged it. The weekly reviewer does this: `python3 tools/tick_rollouts.py` ticks each unticked box whose line links a pull request GitHub reports as merged, and closes a rollout when every box is ticked. A person may tick a box by hand when no pull request is involved (the app already had the change), and says why on that line. A box with no link is never ticked by the tool, and a failed lookup ticks nothing.

## What the page does with it

Reads the issues through the API on every collection. A rollout never reaches Needs you: it is the fleet's work in progress, and the owner's decisions already appear there as pull requests. The Template view shows the grid; an app's page lists the rollouts where its box is still open.
