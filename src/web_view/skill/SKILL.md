---
name: web-view
description: Open CDP Chrome and browse websites interactively with the local web-view CLI. Use for requests such as "abra o CDP", "abrir o Chrome com CDP", "navegue como usuário", guided browsing, clicking or filling web pages, screenshots, and local browser tests. General web research alone does not require this skill.
---

# web-view

Control Chrome through the local `web-view` CLI using CDP (Chrome DevTools Protocol). Use it for interactive browsing of local or remote websites, user-guided navigation, and browser tests. Follow the current project's instructions about starting applications and changing data; this skill supplies tool usage, not additional authorization.

## User-guided browsing

Treat requests to open or start CDP as requests to open a Chrome instance controlled through `web-view`, even if the user does not name the tool or mention tests. Requests such as "abra o CDP que eu vou te orientando" or "navegue como usuário" should select this skill. A technical discussion about the CDP protocol alone does not imply opening a browser.

For guided browsing, list existing instances first, then reuse a suitable visible Chrome or start one without `--headless`. If a suitable instance already exists, bring its relevant tab to the front with `web-view tab switch`. When no URL is supplied, keep the current page or the New Tab page of a new Chrome; do not require a URL just to open CDP. Confirm that Chrome is ready and report its port, then wait for the user's next navigation instruction. Keep this instance open across turns, reuse its port and tab, and inspect current state after the user navigates manually. Perform each requested step and report the observed result without inventing further destinations or actions.

## Local installation

- Executable: `~/.local/bin/web-view` (the uv tool default). Examples below use `web-view`; use the absolute path if PATH does not resolve it.
- This guide was checked against version **0.25.8**. Do not run help for every new conversation or every routine command. Consult `web-view <command> -h` (or `web-view do <verb> -h`) for an unfamiliar option, a syntax error, or a version mismatch. Use `web-view --version` when investigating compatibility.
- Install the bundled skill with `web-view install skill` (Codex, global by default). Use `--agent claude`, `--scope local`, or `--target <parent-skills-directory>` when needed. Re-run with `--force` after upgrading to refresh an installed copy; existing files are backed up. Maintain this skill in the web-view repository at `src/web_view/skill/`; installed copies are snapshots.
- CLI installation uses a uv tool environment. Python imports in another interpreter are not automatically available. Prefer the CLI for browser tasks; do not install dependencies just to reproduce CLI functionality.

## Working workflow

1. Run `web-view list` to discover running instances and tabs. It reports PID, CDP port, profile directory, and tab URLs/titles. A `?` tab listing means enumeration failed, not that no tabs exist.
2. Reuse an appropriate instance. If one must be created, `web-view start --port 9333` starts a detached Chrome; `--headless` is available for tasks that do not need a visible window. `--url` sets its initial page and `--window-size 1280x720` sets its initial window size. The default profile is persistent at `~/.cache/web-view/profile`; `--user-data-dir` selects another profile. Use distinct profiles for concurrent instances: with the profile of a running Chrome, `start` waits 15 seconds and prints `error: Chrome on port 9333 did not answer in 15 seconds; another Chrome may use the profile directory '<path>'`. Chrome remains running after the command exits.
3. Navigate to the requested URL and inspect the relevant content. Use `inspect` for focused text, links, or fields; use `snap` when accessible roles and names are needed. Request an image only when the task needs visual evidence.
4. Perform the requested action, then verify the expected page state. An interaction's success acknowledgment only proves the action completed. Use `state` for the current URL, title and document readiness, or inspect the relevant content to verify the action's effect.
5. Report the observed outcome and useful capture paths. Preserve instances and tabs that were already present. Close only resources created for this task when cleanup is appropriate; keep a visible result open when the user needs to inspect it.

Use waits tied to observable state rather than fixed sleeps. `web-view wait --text 'Ready' --timeout 10` waits for the first matching visible text in the selected tab's top frame; use `--selector '.loading' --state hidden` to wait for an element to disappear, or `--url-contains '/destination'` for navigation. Hidden also succeeds when no element matches, so only use it when absence is meaningful. Text matching is case-insensitive and normalizes whitespace; URL matching is case-sensitive. Use `--tab` to target the correct tab. Element actions normally wait up to 15 seconds for the element, and `--timeout` adjusts this (see Interactions for the verbs with a 30 second default); with `--role`/`--name`, an element that is visible but not ready, such as a disabled button, can take 30 seconds more. Do not blindly retry a submission that may already have succeeded.

Use the evidence already obtained: if a focused inspection answers the user's question, report the finding instead of repeating the same check with JavaScript or a full traceback. `navigate` does not accept `--timeout`; consult its help for available options when needed.

## Notice tool gaps

While completing the user's task, also evaluate whether web-view supports the workflow efficiently. You may use JavaScript when needed; it is not prohibited. Whenever you write an ad hoc JavaScript query or script because a web-view command does not provide the needed information, explicitly tell the user what capability was missing, even if the main task succeeds. Suggest a backlog issue if the need could recur; distinguish an observed limitation from a confirmed general product defect. Do the same for confusing failures or workarounds that could affect future sessions. Do not omit this observation just because the user's request did not ask for a tool review. Open an issue only when the user asks for it or agrees; run `web-view issue guide` first and follow it. Avoid treating a one-off site-specific need as proof that every page needs the same feature.

The user can turn on a usage log by setting `WEB_VIEW_USAGE_LOG` to a file path. It is off by default: do not turn it on yourself. When it is on, each run adds one line to that file, and `web-view usage` (with `--since YYYY-MM-DD` or `--json`) shows the runs and failures of each command and the scripts of `eval` that were used most. It also prints the path of the file and its size. When it prints the line that says the log is over 5 MB, tell the user, and run the command of that line (`web-view usage --clear --before <date>`) unless the user still needs the older runs. Do not run `web-view usage --clear` without `--before` unless the user asks for it: it removes every run. Use those counts as evidence for a tool gap. The file holds what was typed, including addresses, selectors, the text of `do fill --value`, the JSON of `eval --argument`, and the first 80 characters of scripts, so do not commit it or paste its lines in an issue. A line holds no content of a page: of the error of a script or of the browser, it keeps the type only. To keep a secret out of it, pass the text to `do fill` through stdin.

## Instance, tab, and frame selection

- With exactly one CDP Chrome, `--port` is optional. With zero or multiple instances, commands requiring an instance fail with exit status 1 and say how to continue: with several, the message has one `--port <port>` line for each instance, so run the same command again with the right one (`web-view list` shows what each one has open). An instance listed with port `0` has an unknown port: it does not count, and no command can work with its tabs. Every command that takes `--port` refuses 0, and any other number that is not from 1 to 65535, with one error line and exit status 1. Use an explicit port when several instances exist or isolation matters.
- Most tab-aware commands accept `--tab`: a zero-based index, negative index counted from the end, URL substring (first match wins), or `unique:<substring>`, which requires exactly one matching tab. The default is the first tab. Verify the target rather than assuming the foreground tab is selected.
- `navigate --new-tab` opens a new tab and is mutually exclusive with `--tab`.
- `snap` accepts `--tab` or the older `--url-contains` (mutually exclusive). `unique:<substring>` requires exactly one matching tab.
- `tab switch --tab unique:<substring>` also requires exactly one match before focusing a tab.
- Element actions support `--frame auto` (default): search the top frame, then its child frames, taking the first match. The match can be in a cross-origin frame, and an iframe from another site may not be found. `--frame 0` selects the top frame; an index or URL substring selects a specific frame. `press` does not accept `--frame`.
- `eval --frame auto` defaults to the top frame; it does not perform the element actions' automatic search. Select the frame explicitly when evaluating inside an iframe.
- Snapshot YAML includes same-origin iframe trees by default. Cross-origin frames are annotated but their contents are not captured. A same-origin frame marked `(could not be read, not captured)` failed on its own; the rest of the tree is still valid. `snap --no-frames` captures only the top frame's tree.

## Capture and inspect

Use `web-view state --tab unique:example.com` to check URL, title and document readiness together. Add `--text-limit 200` only when a short visible text excerpt is needed; it may contain sensitive information. Document readiness does not prove an application has finished loading.

```bash
web-view navigate --url http://localhost:3000 --port 9333 --new-tab
web-view snap initial-page --port 9333 --url-contains localhost:3000 --destination-dir /tmp/web-view-captures
```

For focused inspection without a file, use:

```bash
web-view inspect --selector '#region-main' --text --links --port 9333 --tab unique:example.com
web-view inspect --selector 'form' --fields --port 9333 --frame 0
```

The command prints JSON for the first matching region; omit the category flags to include text, links and fields. Fields do not include values. Text and link URLs may contain sensitive information, so scope results carefully. The default selector is `body`; `--frame auto` selects the top frame. Use `snap` when accessible roles, names or states are needed.

For an element that may be absent from the accessibility tree, use `web-view inspect --selector 'button' --visibility --limit 20` to examine bounded visibility evidence for matching elements. Results include short text excerpts, the `hidden` attribute, computed styles and relevant ancestor evidence. The `text` of an input, a textarea or a select is `null`, and text typed in one of them is never returned; the text of an element around them can hold the options of a select, and the result does not say which one is selected. The text of a textarea is never printed, also inside a larger element. `rendered` describes a nonzero layout box and computed visibility, not every possible reason an element cannot be seen or clicked. Use the selected tab and frame, and scope output to avoid exposing unrelated content.

Use `web-view snap --stdout` for an immediate accessibility tree without saving a file. Output is limited to 16000 characters by default; a truncation marker means the tree is incomplete and may not be valid YAML. Adjust with `--max-chars N` or explicitly request the complete tree with `--max-chars 0`. Use a saved snapshot when preserving evidence or inspecting a large tree selectively is more useful. `--stdout` cannot be combined with `--image`.

A snapshot holds the text of the fields, except passwords: a filled password field has the value `(hidden)`, and an empty one has no value. A password field is an `input` with the type `password`, or with `autocomplete` equal to `current-password` or `new-password`. So a snapshot shows that a password was typed, and not which one. The text of the other fields can be sensitive, and an image shows the password when the page shows it.

Without `--stdout`, `snap` writes only `NN-<slug>.aria.yaml` by default and prints its absolute path. Inspect relevant portions of large trees.

Add `--image` when the user requests a screenshot or the task depends on layout, spacing, colors, overlap, clipping, image/canvas content, or information missing from the accessibility tree:

```bash
web-view snap visual-check --image --port 9333 --destination-dir /tmp/web-view-captures
```

To capture only part of the page, add `--selector` (repeatable) or `--role` + `--name` pairs, with optional `--padding N` or `--padding horizontal,vertical`. The PNG covers every visible match, even below the fold. A match counts as visible when its width and height are above 0 and its computed `visibility` is `visible`; `opacity: 0` still counts. A target with no visible match exits 1 without writing files. `--region x=..,y=..,width=..,height=..` takes pixels or viewport percentages from the visible top-left corner; omitted keys stay loose, and with targets each key replaces only that edge (for example `--selector '#panel' --region x=0,width=100%`). These options require `--image` and read only the top frame. Some roles, such as `alert`, take their name from an attribute such as `aria-label` and not from their text; use a selector when a role target is not found.

```bash
web-view snap panel --image --selector '#panel' --padding 16 --port 9333 --destination-dir /tmp/web-view-captures
```

With `--image`, the command writes both `NN-<slug>.png` and `NN-<slug>.aria.yaml` with a shared prefix and prints absolute paths in PNG-then-YAML order. View the PNG with the available image-viewing tool only when visual inspection is needed. Use a descriptive kebab-case slug and an explicit destination appropriate to the project. Both modes share numbering, and iframe options apply to YAML in either mode. If the user requests YAML-only analysis, explain any visual uncertainty rather than silently loading an image.

Prefer ARIA role/name targets taken from the current snapshot. Use CSS selectors when accessible targeting is missing or ambiguous. `--selector` is mutually exclusive with `--role`/`--name`. If an element is missing, check the selected tab, frame, and current page state before changing selectors.

Use valid CSS for `--selector`: `:hidden` is not a CSS pseudo-class. `[hidden]` matches an element that actually has the `hidden` attribute; elements can also be hidden in other ways, so do not assume that selector matches every hidden element. Inspect the target and use a known selector. An accessibility snapshot may omit hidden elements. An element with `visibility: visible` inside a parent with `visibility: hidden` is on the screen and not in the tree; `snap --image` shows it.

## Responsive checks

Add `--viewport <width>x<height>` (CSS pixels) to `snap`, `eval`, `inspect`, `state`, `wait`, or any `do` verb to run that command on a page of that size. The window does not change:

```bash
web-view snap phone --image --viewport 390x844 --port 9333 --destination-dir /tmp/web-view-captures
web-view eval --js 'document.documentElement.scrollWidth > innerWidth' --viewport 390x844 --port 9333
web-view do click --role button --name "Menu" --viewport 390x844 --port 9333
```

The size lasts for one command, so repeat the option on every command of the check, including the verification after an action. Between commands the page returns to the window size and receives `resize` events, so state that depends on the width, such as an open mobile menu, may be lost. Only the size changes: touch, the mobile user agent, and the device pixel ratio of a phone are not emulated.

## Interactions

```bash
web-view do click --role button --name "Sign in" --port 9333
web-view do fill --role textbox --name "Email" --value "user@example.com" --port 9333
web-view do check --role checkbox --name "Remember me" --port 9333
web-view do press --keys "Enter" --port 9333
web-view do hover --selector "#menu" --port 9333
web-view do scroll-into-view --selector "#footer" --port 9333
```

Other available verbs are `dblclick`, `right-click`, `upload`, and `drag`; read their per-verb help when needed for additional arguments. Common element-action options include `--port`, `--tab`, `--frame`, `--timeout`, `--viewport`, and `--quiet`/`-q`. `scroll-into-view`, and `fill` and `upload` with `--selector`, wait up to 30 seconds by default, and `--timeout` sets that wait too; `press` and `drag` have different targeting arguments from ordinary element actions.

Action timeouts return a concise error and nonzero status. Use that result first; request the full traceback only when it is needed to diagnose the problem. For the full traceback and Playwright call log, put `--debug` before the verb, for example `web-view do --debug click --role button --name Missing --timeout 1`. A target that matches more than one element is refused, and nothing is done: `error: the target matches 2 elements; give a target that matches 1`. Give a more exact target, and do not take the first match without a check.

A refusal of the browser is one line on stderr, `error: <message>`, with exit status 1; `wait`, `state`, `perf` and `console` put their own words before the message. A file or a directory of an option that cannot be read or written is one line too, such as `error: cannot write --out '<path>': <reason>`, and no capture or part of a file is left: correct the path and run the command again. A traceback is a defect of web-view, except with `--debug`: see "Notice tool gaps".

`fill --value` supplies text inline. Omitting it reads stdin until EOF, which is useful for multiline content. `press --keys` takes comma-separated keystrokes with `+` for chords, such as `"Control+a,Backspace"` or macOS `"Meta+a,Backspace"`. Keyboard actions affect the focused element, so establish focus first when necessary.

## Focused JavaScript checks

```bash
web-view eval --js 'document.title' --port 9333
web-view eval --js '({url: location.href, ready: document.readyState})' --port 9333
web-view eval --js-file /tmp/check-page.js --port 9333 --frame 0
```

`eval` accepts exactly one source: `--js '<expression>'`, `--js -` (stdin), or `--js-file <path>`. It prints JSON. A result that is not plain JSON data is an error with exit status 1 and no stdout: a DOM node, `NaN`, `Infinity`, `-Infinity` or a `Date`, also inside an object or an array. Return plain values or objects rather than DOM nodes. The content of some objects is lost without an error: a `Map` or a `Set` prints `{}`, so convert it first, for example with `Array.from(value)`. A script that throws, does not parse, or returns a rejected promise prints one line, `error: the script failed: <message>`, with exit status 1 and no stdout; when that line is not enough, catch the error in the script and return `error.stack`. `error: the page went to another address before the script ended` means that a navigation or a reload stopped the script: read the new page with `web-view state` before you run anything again. Prefer normal UI interactions for user-flow tests; use evaluation for focused inspection or behavior the task actually requires. For complex expressions, use a file or a safely quoted heredoc to avoid shell expansion. Do not dump cookies, browser storage, or unrelated page data.

## Windows, tabs, downloads, and cleanup

```bash
web-view resize --width 1280 --height 720 --port 9333
web-view tab new --port 9333
web-view tab switch --tab localhost:3000 --port 9333
web-view tab close --tab localhost:3000 --port 9333
web-view download --url 'https://example.com/report.pdf' --out /tmp/report.pdf --port 9333
web-view stop --port 9333
```

- `resize` changes the OS window. Chrome does not go below a window width of 500 pixels, visible or headless; use `--viewport` for a narrower page (see Responsive checks). The page of a tab behind another tab keeps its size until the tab is in front: `resize` then prints a line that starts with `warning: ` on stderr, also with `--quiet`, and exits with 0. Run the `web-view tab switch` command of that line before you read the page. `resize --viewport` no longer exists.
- `tab new` opens `about:blank` by default; `tab close` requires `--tab`; `tab switch` brings the chosen tab to the front.
- `download` reuses the browser context's cookies. It prints HTTP status and saved byte count, and replaces a file that exists. A status that is not from 200 to 299 is an error with exit status 1 and writes nothing: a file that exists keeps its content, no file or directory is created, and the output has `bytes: 0`. Use it only for resources within the user's requested task.
- `stop` terminates the chosen Chrome instance. Target an explicit port during cleanup to avoid stopping another task's browser. `stop --port 0` stops nothing: 0 is the port that `web-view list` shows for every instance of unknown port, and such an instance may belong to the user.

## Page load performance

Use `web-view perf --url http://localhost:8000/ --trace /tmp/navigation.json`
or `web-view perf --reload --tab 0` to capture a selected tab through its load
event. Use `--timeout` for the navigation deadline in seconds; a navigation timeout
stops loading in the selected tab. The JSON reports completed resources ordered by
duration, navigation timings and LCP in milliseconds, and unitless CLS when
available. Null means unavailable. These are observations
from one local run through load, not a full user experience. Import the optional
trace in Chrome DevTools Performance; it starts before navigation and ends
after report collection.

## Console messages and CSP violations

Use `web-view console --url http://localhost:8000/` or
`web-view console --reload --tab localhost:8000` to read what a page load wrote
to the console. It listens from before the navigation or reload until the load
event, so it sees Content Security Policy violations and errors that a listener
added later with `eval` misses. It prints `{"url": ..., "entries": [...]}` with
entries in the order that Chrome reports them: `csp` (`directive`, `blocked` as a URL,
`inline` or `eval`, `source`, `line`), `console` (`level`, `text`) and
`exception` (`text`). A `csp` entry can come after the messages of scripts that
ran later. Exit status 0 means the page reached the load event, not
that the page has no errors: read the entries. Messages after the load event,
such as a late `fetch`, are not collected. When the page goes to another page
before the load event, only the entries of the last page are printed.
