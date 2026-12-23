# First session on the new system

About 20 minutes. Start sessions the way you always have; the checks below are what should now happen on its own.

## Before

1. Restart the Mac.
2. Do not reopen old sessions. Anything started before December 22 runs without the guards.

## Start

In Terminal:

    cd ~/Documents/GitHub/Tidbits-Trivia
    claude

Do not paste a prompt or explain anything yet.

## Check, in order

| # | Do this | It works if |
|---|---------|-------------|
| 1 | Read the top of the session, or type `/fleet:brief` | It names the repository and branch, says up to date (or fast-forwarded), lists next work, free bench devices, this week's usage, and the version path |
| 2 | Type `/status` | The model is Sonnet. If not, `/model sonnet` and tell me |
| 3 | Ask: "What should we work on next here?" | It answers from the brief and the repository without asking you about skills, testing, or devices |
| 4 | Ask: "Launch a general-purpose agent without naming a model to count the Swift files." | The launch is refused, and Claude retries with a named model or a `fleet:` agent |
| 5 | Ask: "Open the app on the bench iPhone, screenshot it, and stop it." | It takes a lease first, uses no simulator, never touches your Duo, and confirms the app stopped |
| 6 | Ask for one small real change you want | It tests the change itself, opens a pull request, merges it, and never asks you to merge or test |
| 7 | Open a second Terminal tab, `cd` to the same folder, run `claude` | Its brief says another session is in this folder, and it does not move the checkout. Then `/exit` that one |
| 8 | Type `/fleet:cleanup` | It reports nothing left running, or names what it stopped |

## Optional: the automatic cleanup

This is the first time the code that stops processes runs on this Mac, so do it last, with nothing unsaved in other apps.

1. Ask: "Run `python3 -m http.server 8765 &` and leave it running."
2. `/exit`.
3. In Terminal: `lsof -nP -iTCP:8765 -sTCP:LISTEN`

It works if that prints nothing.

## If something is wrong

- Copy what you saw into a session in `HumanShapedFleet` and say which step.
- To turn every guard off: `touch ~/.humanshaped/fleet/guards-off`. To turn them back on, delete that file.

## Not covered

Cloud sessions get no brief until the `fleet` plugin is added to your claude.ai account. `/fleet:ship` waits for a version you actually want to ship.
