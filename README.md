# web-view

[![Release](https://img.shields.io/github/v/release/lipex360x/web-view?label=release)](https://github.com/lipex360x/web-view/releases)
[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> Project-agnostic toolkit for driving Chrome via the Chrome DevTools Protocol on top of Playwright's sync API. Wait on state, never on time.

> [!IMPORTANT]
> **Wait on state changes, never on time.** No `wait_for_timeout`, no `time.sleep`. `timeout_s=N` is an upper bound, not a delay: the call returns the instant the state changes.

## Contents

- [Why](#why)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Bundled agent skill](#bundled-agent-skill)
- [CLI reference](#cli-reference)
- [Library reference](#library-reference)
- [Conventions](#conventions)
- [Real-world recipes](#real-world-recipes)
- [Cross-platform notes](#cross-platform-notes)
- [Development](#development)
- [Project links](#project-links)

---

## Why

Most browser automation tutorials sprinkle `sleep(2)` everywhere, then break under load. `web-view` enforces a different discipline:

- **Wait on the actual signal**: URL change, document ready, element visibility, network response, custom JS predicate.
- **Pick the right tab**: `context.pages[0]` under CDP can return `RotateCookies`, service workers, or devtools targets. Always use `find_page()` with a predicate.
- **Scope queries to a region**: pass a `Locator` (not a `Page`) for elements inside modals, where the same role+name appears elsewhere on the page.
- **Choose the right inspection**: `inspect` reads focused text, links, and fields directly; `snap` saves the accessibility tree for roles and states. Add `--image` when visual evidence is needed; PNG and YAML share a numeric prefix for review.

## Installation

### As a CLI tool (recommended for ad-hoc use)

```bash
uv tool install git+https://github.com/lipex360x/web-view
```

This puts a `web-view` command on your `PATH`. Verify:

```bash
web-view --help
```

You also need the system Chrome (the CDP launcher talks to your real Chrome, not a Playwright-bundled one):

- **macOS**: <https://www.google.com/chrome/>
- **Linux**: `apt install google-chrome-stable` / `dnf install google-chrome` / etc.
- **Windows**: <https://www.google.com/chrome/>

The Playwright Python package is a dependency and is installed with `web-view`. Its bundled browsers are not needed.

### As a library inside another project

Add to your `pyproject.toml`:

```toml
dependencies = [
  "web-view @ git+https://github.com/lipex360x/web-view",
  "playwright>=1.62",
]
```

Or with `uv`:

```bash
uv add git+https://github.com/lipex360x/web-view
```

Then import:

```python
from web_view import cdp

with cdp.connect() as (browser, context):
    page = cdp.find_page(context, url_contains="example.com")
    cdp.click(page, "button", "Submit")
```

### One-off run (no install)

```bash
uv run --with git+https://github.com/lipex360x/web-view web-view list
```

<div align="right"><a href="#contents">↑ Back to top</a></div>

---

## Quick start

### 1. Start a CDP Chrome

```bash
web-view start --port 9222 --user-data-dir ~/.cache/web-view/profile \
  --url file:///path/to/index.html
```

This launches your real Chrome with `--remote-debugging-port=9222` and a persistent profile (so cookies, logins, extensions survive across runs). The optional `--url` flag opens that URL in the first tab right after Chrome becomes CDP-ready. You can also do this manually:

```bash
google-chrome \
  --remote-debugging-port=9222 \
  --user-data-dir=$HOME/.cache/web-view/profile
```

Browse to whatever site you're researching. Log in, navigate, click around. Your session is now live and addressable from Python.

### 2. List what's running

```bash
web-view list
```

```
    PID   PORT  USER_DATA_DIR                              TABS
  41822   9222  /Users/you/.cache/web-view/profile         2
                                                            ├─ file:///path/to/index.html  "Home"
                                                            └─ chrome://newtab
```

Each running instance is queried over CDP for its open tabs. If the instance refuses the short-lived connection (mid-shutdown, busy), the `TABS` column shows `?` instead of erroring out.

### 3. Snapshot any tab

```bash
web-view snap homepage --url-contains example.com --destination-dir ./captures
```

By default this writes only `captures/01-homepage.aria.yaml` and prints its absolute path. The YAML exposes the accessibility tree for finding elements by `role` and accessible `name`. Use it first for navigation and forms without image analysis. An element with `visibility: visible` inside a parent with `visibility: hidden` is on the screen and not in the tree; `snap --image` shows it.

A snapshot holds the text of the fields, except passwords: a filled password field has the value `(hidden)`, and an empty one has no value. A password field is an `input` with the type `password`, or with `autocomplete` equal to `current-password` or `new-password`. No option shows the password. The image of `--image` is a picture of the page, so it has the password when the page shows it. When the passwords of a page cannot be hidden, `snap` prints `error: cannot hide the passwords of this page, so the snapshot is not shown`, saves no tree and exits 1.

Add `--image` for layout checks, visual content, or a screenshot requested by the user. This writes PNG and YAML with the same numeric prefix and prints PNG first, YAML second:

```bash
web-view snap homepage --image --url-contains example.com
# /Users/you/captures/02-homepage.png
# /Users/you/captures/02-homepage.aria.yaml

web-view snap --image | head -1 | xargs open
```

To capture one part of the page, add targets or a region. The PNG covers the box around every visible match (in the top frame), even below the fold; the YAML still covers the whole page:

```bash
web-view snap panel --image --selector '#panel' --padding 16          # element + 16 px
web-view snap form --image --selector h2 --selector '[role=alert]'   # union of targets
web-view snap save --image --role button --name Save --padding 8,24  # 8 px sides, 24 px top/bottom
web-view snap top --image --region height=50%                        # top half of the window
web-view snap row --image --selector '#panel' --region x=0,width=100%  # panel band, full width
```

`--region` keys are `x`, `y`, `width`, `height`, in CSS pixels or a percentage of the current viewport, measured from the visible top-left corner. Omitted keys stay loose: they follow the targets, or reach the viewport edge without targets. The clip is clamped to the document. A match counts as visible when its width and height are above 0 and its computed `visibility` is `visible`; `opacity: 0` still counts. A target with no visible match exits 1 without writing files. Some roles, such as `alert`, take their name from an attribute such as `aria-label` and not from their text: use `--selector '[role=alert]'` for an element that has no such attribute.

To capture the page at another size, such as a phone width, add `--viewport`. See [Responsive checks](#responsive-checks):

```bash
web-view snap phone --image --viewport 360x740
```

The slug is optional: `web-view snap` writes `NN-snap.aria.yaml`. Both modes use the next free index across existing capture files. Scripts that previously expected two paths must now pass `--image`. The library's `cdp.dual_snapshot` continues to produce both files.

For a quick accessibility check without a saved artifact, use:

```bash
web-view snap --stdout --tab unique:example.com
web-view snap --stdout --max-chars 0 --tab unique:example.com
```

Direct output is limited to 16000 characters by default. A truncated result is
marked in stdout and stderr and may not be valid YAML; it must not be treated as
the complete tree. Use `--max-chars N` for another limit, `0` for no limit, or
omit `--stdout` to save a file that can be read selectively. `--stdout` cannot be
combined with `--image`; the slug and `--destination-dir` only affect saved
captures. Tab selection and `--no-frames` work in either mode. Output may contain
sensitive page content.

### Page state

Check the selected tab's current URL, title, and document readiness in one JSON result:

```bash
web-view state --tab unique:example.com
web-view state --tab unique:example.com --text-limit 200
```

Text is omitted by default. `--text-limit` includes up to the requested number of
visible text characters (maximum 10000); it may contain sensitive information.
`readyState` describes the document, not whether an application has finished loading.
Selection and navigation errors return a nonzero exit status.

### Wait for a page condition

```bash
web-view wait --url-contains '/dashboard' --tab unique:example.com --timeout 20
web-view wait --text 'Ready' --timeout 10
web-view wait --selector '.loading' --state hidden --timeout 10
```

Choose exactly one condition. URL matching is a case-sensitive substring and
returns when a matching navigation commits. Text uses Playwright's
case-insensitive substring matching with normalized whitespace. Element and text
conditions use the first match in the selected tab's top frame, without searching
iframes; the default state is `visible`. `hidden` also succeeds immediately when
the first match is absent, so use it only when absence is meaningful. A locator
continues to follow the selected tab's top frame across navigation. The timeout
is in seconds, defaults to 15, and must be between 0.001 and 86400. The command
reports success, timeout, or an error and returns nonzero on failure.

### Focused DOM inspection

Read a specific page region directly as JSON, without creating a snapshot file:

```bash
web-view inspect --selector '#region-main' --text --links --tab unique:example.com
web-view inspect --selector 'form' --fields --frame 0
```

Choose any combination of `--text`, `--links`, and `--fields`; omitting all three
returns all categories. The default selector is `body`, and the first matching
region is used. Links include their text and resolved URL. Fields include labels,
identifiers, state, and file input restrictions, but never their values. The text
of a textarea is never printed, also inside a larger element. The text of a region
can hold the options of a select: they are the choices of the page, and the result
does not say which one is selected. Text and URLs can still contain sensitive
information: scope and share the output carefully.
`--frame auto` selects the top frame; use a frame index or URL to inspect a child
frame. Missing regions and invalid CSS selectors return an error.
For accessible roles and names use `snap`, and for visual information use an image.

To investigate elements that may be absent from the accessibility tree, request
visibility evidence for all elements matching a CSS selector:

```bash
web-view inspect --selector 'button' --visibility --limit 20 --tab unique:example.com
```

This reports the total match count and up to 20 matches by default (maximum 100),
including text excerpts, the `hidden` attribute, computed `display`, `visibility`
and `opacity`, layout presence, and up to eight ancestors with relevant hiding
evidence. The `text` of an input, a textarea or a select is `null`, and text typed
in one of them is never returned. The text of an element around them can hold the
options of a select, and never the text of a textarea. Text may contain
sensitive information. `rendered` means a nonzero layout box and non-hidden
computed visibility; it does not account for opacity, clipping, overlays, or every
reason an element might be impossible to see or click. The evidence is not a
complete visual or interaction test. A missing or invalid selector is an error.
When combined with other categories, those categories still inspect only the
first match; visibility inspects multiple matches in the selected frame.

### Responsive checks

`--viewport <width>x<height>` sets the page size in CSS pixels for one command.
`snap`, `eval`, `inspect`, `state`, `wait`, and every `do` verb accept it:

```bash
web-view eval --js innerWidth --viewport 360x740          # 360
web-view snap phone --image --viewport 360x740            # PNG 360 pixels wide
web-view do click --role button --name Menu --viewport 360x740
```

The size applies before the command reads or acts, and the browser window does
not change. The page returns to the window size when the command ends, so pass
the option to each command of the check. State that depends on the width, such as
a menu that closes when the page gets wider, does not carry over to the next
command; for such flows use `cdp.set_viewport` inside one `cdp.connect` block.
Only the size changes: there is no touch, mobile user agent, or device pixel
ratio emulation, and images use 1 pixel for each CSS pixel.

### Page load performance

Run `web-view perf --url http://localhost:8000/ --trace /tmp/navigation.json`
or `web-view perf --reload --tab 0`. The command prints JSON and stops after the
selected tab's load event; `--timeout` sets the navigation deadline in seconds
(default 30). On a navigation timeout, loading is stopped in the selected tab.
Import the optional trace in Chrome DevTools Performance. The trace starts before
navigation and ends after the report is collected.

Navigation timings, resource durations, and LCP are in milliseconds; CLS is
unitless. Resources are ordered by duration and include completed requests observed
before load. LCP and CLS can be null when unavailable; zero is a measurement. These values describe
one local run and only the window observed through load; later shifts, paints,
and requests are excluded. Browser caches and background activity affect results.

### Console messages and CSP violations

Run `web-view console --url http://localhost:8000/` or
`web-view console --reload --tab localhost:8000`. The command starts listening
before the navigation or the reload and stops at the selected tab's load event,
so it sees the messages of the load itself. It prints one JSON object:

```json
{"url": "http://localhost:8000/", "entries": [
  {"type": "console", "level": "log", "text": "hello"},
  {"type": "exception", "text": "Uncaught Error: boom\n    at ..."},
  {"type": "csp", "directive": "script-src-elem", "blocked": "inline",
   "source": "http://localhost:8000/", "line": 3}
]}
```

Entries are in the order that Chrome reports them. A `csp` entry can come after
the messages of scripts that ran later. A `csp` entry gives the effective
directive, the blocked URL (or `inline` or `eval`), and the source file and line
when Chrome gives them, else `null`. A `console` entry has a `level` (`log`,
`info`, `warning`, `error` or `debug`) and its `text`. An `exception` entry is
an uncaught exception or an unhandled rejection. Messages from before the
command or after the load event are not printed. When the page goes to another
page before the load event, only the entries of the last page are printed. The
exit status is 0 whenever the page reached the load event, whatever the entries
say; `--timeout` behaves as in `perf`.

### Usage log

The usage log shows which commands run, which fail, and which `eval` scripts come
back. It is off by default. Set `WEB_VIEW_USAGE_LOG` to a file path to turn it on:

```bash
export WEB_VIEW_USAGE_LOG=~/web-view-usage.jsonl
web-view eval --js "document.title"
web-view usage                        # sum of the runs
web-view usage --since 2026-12-01     # only from that day on, in UTC
web-view usage --json                 # the same rows as one JSON object
web-view usage --clear --before 2026-12-01   # remove the runs from before that day
web-view usage --clear                # remove every run and delete the file
```

```
do click: 1 run, 1 failed, 2.0 s in all
eval: 2 runs, 0 failed, 0.6 s in all
scripts of eval, most used first:
  2 runs  14 characters  a37bf3152178  document.title
3 runs since 2026-12-19
log: /home/me/web-view-usage.jsonl, 812 B
```

The last line has the path of the log and its size, also when there is no run.
`--json` has them in `log`, as `path` and `bytes`, and `web-view usage -h` ends
with the same line. When the log has more than 5 MB, one more line has the command
that removes the runs from before last month.

Each run adds one JSON object on one line. The file and its directories are
created when missing:

```json
{"started": "2026-12-19T10:00:00Z", "seconds": 0.3, "command": "eval",
 "arguments": ["--js", "<script>"], "exit": 0, "error": "", "version": "0.23.0",
 "script_sha": "a37bf3152178", "script_characters": 14,
 "script_start": "document.title"}
```

- `error` is the first line on stderr of a run that failed, at most 200
  characters. For a usage error it is the line with the message of the parser.
  For a script of `eval` that failed it is `error: the script failed (<type>)`,
  without the message. The type is `Error`, `EvalError`, `RangeError`,
  `ReferenceError`, `SyntaxError`, `TypeError`, `URIError`, `AggregateError` or
  `DOMException`. For anything else it is `error: the script failed`.
  For a refusal of the browser that has no line of its own, it is
  `error: the browser refused the operation (<class>)`, without the message. It
  is the same when the command puts its own words before the message. For a
  traceback it is `Traceback (most recent call last):`.
- The last three fields are only on the lines of `eval`, when the text of the
  script is known: a digest, the length, and the first 80 characters. Two scripts
  have the same digest only when their whole text is the same, so a line break at
  the end counts.
- A line never holds the output of a command, the content of a page or the rest
  of a script. Versions 0.23.3 to 0.24.3 kept the message of a script that
  failed, which can quote the page. `web-view usage --clear` removes those lines.
- `-h`, `--version` and `web-view usage` add no line.
- A log that cannot be written adds a warning on stderr and changes nothing else.

The file holds what was typed: addresses, selectors, the text of `do fill
--value`, the JSON of `eval --argument`, and the start of scripts. Keep it out of
a repository. To keep a password out of the log, pass it to `do fill` through
stdin. `web-view` creates the file readable only by you and never sends it anywhere.

Only `web-view usage --clear` removes runs:

- Alone, it removes every run and deletes the file, with the lines that cannot be
  read.
- With `--before`, it removes the runs that started before that day, in UTC. The
  others keep their order. A line that cannot be read is kept and counted in
  `kept`. When nothing is left, the file is deleted.
- With no run to remove, it changes no file. A failure leaves the log as it was.
- Another command that ends at the same moment can lose its line.

### 4. Click, fill, and press without leaving the shell

`web-view snap` emits selectors as `role + name` pairs in the YAML, and `web-view do <verb>` speaks the same vocabulary, so the read-yaml → act loop never needs a Python REPL:

```bash
web-view snap login                                       # captures 01-login.aria.yaml
# In the YAML: `- button "Sign in"`, `- textbox "Email"`
web-view do fill --role textbox --name "Email" --value "alice@example.com"
web-view do fill --role textbox --name "Password" --value "secret"
web-view do click --role button --name "Sign in"
web-view snap after-login                                 # captures the new state
```

Interaction verbs accept `--port` and `--tab` for targeting and `--quiet` to silence the success acknowledgment. Element actions support `--timeout`; `press` has none. The default is 15 seconds, and 30 seconds for `scroll-into-view` and for `fill` and `upload` with `--selector`. CSS-first workflows use `--selector <css>` instead of `--role/--name`. See `web-view do -h` for the verb list and `web-view do <verb> -h` for details.

An action timeout returns a nonzero exit status and a concise message with its target and context. To see the full traceback and Playwright call log, place `--debug` before the verb: `web-view do --debug click --role button --name Missing --timeout 1`. `--debug` does the same for any other error of the browser.

A target that matches more than one element is refused, and nothing is done: `error: the target matches 2 elements; give a target that matches 1`.

### 5. Open, snapshot, and close tabs

```bash
web-view tab new --url https://example.com   # opens a fresh tab on the URL
web-view snap example --url-contains example.com
web-view tab close --tab example.com         # close it again when done
```

`tab close` requires `--tab` on purpose (closing is destructive). `tab switch [--tab <index|substring|unique:substring>]` brings a background tab to the front; with no `--tab` it focuses the first tab.

Use `--tab unique:<URL-substring>` when the target must be unambiguous. Every
command with `--tab` accepts it. If more than one tab matches, the command
reports the matching indices and stops. The `snap --tab` option is mutually
exclusive with the older `--url-contains` option. Ordinary substring selection
still chooses the first match for compatibility.

### 6. Drive it from Python

```python
from pathlib import Path
from web_view import cdp

with cdp.connect(port=9222) as (browser, context):
    page = cdp.find_page(context, url_contains="example.com")
    cdp.goto(page, "https://example.com/products")

    cdp.fill(page, "textbox", "Search", "wireless mouse")
    cdp.press(page, "Enter")

    cdp.wait_for_url(page, lambda url: "/results" in url, timeout_s=10)
    cdp.dual_snapshot(page, "search-results", dest_dir=Path("./captures"))
```

### 7. Stop the Chrome you started

```bash
web-view stop --port 9222
```

<div align="right"><a href="#contents">↑ Back to top</a></div>

---

## Bundled agent skill

Install the included skill for guided CDP browsing, focused inspection, and web tests:

```bash
web-view install skill                         # Codex, global
web-view install skill --agent claude --scope local
web-view install skill --target ~/agent-skills --force
```

The default destination is `~/.codex/skills/web-view`; local scope uses `./.codex/skills/web-view`. Choosing Claude uses `.claude` instead. `--target` overrides agent/scope and names the parent skills directory. Existing directory symlinks are followed, so configuration can stay in a separate maintained directory. Existing skill files are protected unless `--force` is supplied; replacements retain `.bak` backups with numeric suffixes when necessary. Re-run the installer after upgrading to refresh the installed skill. New sessions can discover it automatically or invoke `$web-view` explicitly.

Once installed, ask the agent to "open CDP" or "browse as a user and follow my instructions", or invoke `$web-view` explicitly. The skill guides the agent to open or reuse a visible Chrome, report its port, and wait for the next instruction. No initial URL is required, and the browser stays open between steps. Portuguese requests such as "abra o CDP" are also recognized.

The agent uses focused DOM inspection or YAML as appropriate, and requests `snap --image` when layout, colors, overlap, clipping, or image/canvas content requires visual inspection. YAML does not capture every visual detail, so it cannot establish that a page looks correct. This workflow avoids sending unnecessary screenshots for image analysis.

To update an existing installation after upgrading the CLI:

```bash
web-view install skill --force
```

The maintained skill source is `src/web_view/skill/` and is included in the Python wheel; installation does not fetch a skill from GitHub.

## CLI reference

```
web-view --version | -v           # print the installed version and exit
web-view start    [--port 9222] [--user-data-dir DIR] [--headless] [--url URL]
                  [--window-size WxH]              # default 1920x1080
web-view list
web-view navigate --url URL [--port PORT] [--tab <index|substring|unique:substring> | --new-tab]
web-view stop     [--port PORT]   # omit --port when exactly one instance is running
web-view snap     [slug]          # slug defaults to "snap"
                  [--port PORT] [--url-contains STR | --tab T] [--destination-dir DIR]
                  [--no-frames] [--image | --stdout] [--max-chars N]
                  [--selector CSS]... [--role R --name N]... [--padding N|H,V]
                  [--region x=,y=,width=,height=]  # crop options need --image
                  [--viewport <width>x<height>]    # page size for this command
web-view do       [--debug] <verb> # click | fill | check | press | hover | dblclick |
                                  # right-click | scroll-into-view | upload | drag
                  [--role R --name N | --selector CSS]
                  [--port P] [--tab T] [--frame F] [--timeout S] [--quiet]
                  [--viewport <width>x<height>]
                                  # --frame: index | URL substring | auto (default)
web-view resize   --width W --height H              # OS window; Chrome minimum width: 500
                  [--port P] [--tab T] [--quiet]
web-view tab      <verb>          # new | close | switch
                  new    [--url URL]               # opens about:blank by default
                  close  --tab <index|substring|unique:substring>
                                                   # --tab required (destructive)
                  switch [--tab <index|substring|unique:substring>]
                                                   # defaults to the first tab
                  [--port P] [--quiet]
web-view inspect  [--selector CSS] [--text] [--links] [--fields] [--visibility] [--limit N]
                  [--frame F] [--tab T] [--port P] # JSON to stdout
                  [--viewport <width>x<height>]
web-view state    [--text-limit N] [--tab T] [--port P] # page state as JSON
                  [--viewport <width>x<height>]
web-view wait     (--url-contains TEXT | --selector CSS | --text TEXT)
                  [--state visible|hidden] [--timeout S] [--tab T] [--port P]
                  [--viewport <width>x<height>]
web-view eval     --js EXPR        # run JS in a tab/frame, print result as JSON
                  | --js -          # read the expression from stdin
                  | --js-file PATH  # read the expression from a file
                  [--argument JSON]  # passed to a function expression
                  [--frame F] [--tab T] [--port P] [--viewport <width>x<height>]
web-view perf     (--url URL | --reload)           # page load report as JSON
                  [--trace PATH] [--timeout S] [--tab T] [--port P]
web-view console  (--url URL | --reload)           # console + CSP entries of a load
                  [--timeout S] [--tab T] [--port P]
web-view download --url URL --out PATH             # fetch via browser cookies
                  [--port P]
web-view install skill [--agent codex|claude] [--scope local|global]
                       [--target DIR] [--force]
web-view issue guide [--skeleton defect|capability] # how to open an issue about web-view
web-view issue facts [--port PORT]                 # versions, ready to paste
web-view issue check FILE --type defect|capability # form of an issue body
web-view usage    [--since YYYY-MM-DD] [--json]    # sum the usage log (off by default)
web-view usage    --clear [--before YYYY-MM-DD]    # remove runs from the usage log
```

A run that fails prints its error on stderr and exits with a status that is not 0. `issue check` prints the problems of a body on stdout. A refusal of the browser is one line, `error: ` and the first line of its message (at most 300 characters), such as `error: net::ERR_NAME_NOT_RESOLVED at https://example.invalid/`. `wait`, `state`, `perf` and `console` put their own words before the message, such as `error: console capture failed: `. A file or a directory that an option names and that cannot be read or written is one line with the option, the path and the reason, such as `error: cannot write --out '<path>': <reason>` or `error: cannot read --js-file '<path>': the file is not UTF-8 text`, and no capture or part of a file is left. `start` on a port where a Chrome with CDP already listens prints `error: port 9222 already has a CDP-listening Chrome`. Two Chromes cannot use one profile directory at the same time, so a Chrome that does not answer is ended with `error: Chrome on port 9333 did not answer in 15 seconds; another Chrome may use the profile directory '<path>'`. A traceback is a defect of web-view: `web-view issue guide` says how to report it. Only `web-view do --debug` prints one on purpose.

`web-view navigate` reuses an existing CDP Chrome. Without `--tab` / `--new-tab` it targets the first tab (the same tab `start --url` would touch). `--tab` accepts a 0-based index (negatives count from the end), a URL substring (first match wins), or `unique:<substring>`, which requires exactly one URL match; `--new-tab` opens a fresh tab instead. The two flags are mutually exclusive.

`web-view snap` prints one absolute YAML path by default. With `--image`, it prints two absolute paths (PNG then ARIA YAML), composable with `head`, `xargs`, etc. Missing pre-conditions (no CDP Chrome on the given port, multiple instances when `--port` is omitted) produce structured guidance on stderr instead of raw Playwright tracebacks. This applies to every command that needs a running Chrome. With several instances and no `--port`, the message has one line for each port that can be selected:

```console
$ web-view snap --stdout
error: 2 CDP Chrome instances are running; add --port <port>:
  --port 9222
  --port 9333
web-view list shows what each one has open.
```

An instance that `web-view list` shows with port `0` has an unknown port. A command without `--port` does not count it and never uses it. Every command that takes `--port` refuses 0, with `error: port 0 means that the port of an instance is not known; web-view <command> needs a real port`, and any other number that is not from 1 to 65535, with `error: 70000 is not a port; give a number from 1 to 65535`. The exit status is 1, and the command does not look for an instance: 0 would name every instance of unknown port at once.

By default the ARIA YAML recurses into same-origin iframes: each `- iframe` leaf is expanded in place, with the child frame's accessibility tree inlined under the node and labelled with the frame URL. This makes content rendered inside an iframe (SCORM / HTML5 courses, embedded players) visible to the structured snapshot instead of stopping at a bare `- iframe`. Cross-origin frames are annotated `- iframe (cross-origin, not captured)` so the omission is explicit rather than silent. Frames without a URL of their own (`srcdoc`, `about:blank`) count as same-origin. A same-origin frame that cannot be read within 5 seconds, such as an SVG document, is marked `- iframe "<url>" (could not be read, not captured)` and the rest of the tree is kept. Pass `--no-frames` for the legacy top-frame-only output.

`web-view do <verb>` is the no-Python convenience layer over the library's interaction helpers. Element addressing defaults to `--role + --name` (the same vocabulary `web-view snap` writes into the ARIA YAML); `--selector <css>` is the mutually exclusive escape hatch for CSS-first workflows. Per-verb specifics: `fill` reads stdin when `--value` is omitted (`web-view do fill --role textbox --name Body < message.txt`); `press` accepts a comma-separated chord list (`--keys "Control+a,Backspace"`); `drag` uses a `role:name` micro-syntax (`--from "button:Item" --to "region:Trash"`); `upload` requires `--file <path>`. Every verb prints a one-line success ack on stdout (silenced with `--quiet`).

To act on an element inside an iframe (SCORM / HTML5 courses, embedded players), every verb except `press` accepts `--frame`. Its grammar mirrors `--tab`: a 0-based index (`--frame 1`, where `0` is the top frame), a URL substring (`--frame index_lms`), or `auto` (the default). `auto` searches the top frame and then its child frames, and acts on the first one that holds the target element, so `web-view do click --role button --name "ENTER"` finds an in-frame button without you naming its frame. That frame can be cross-origin, so pass `--frame 0` to stay in the top frame; an iframe from another site may not be found. The search uses a non-waiting presence check, so it never multiplies `--timeout` across frames. `press` is excluded on purpose: keyboard input targets whatever has focus, not a frame.

`web-view resize` resizes a running Chrome window at the OS level (Chrome physically grows or shrinks on the desktop) via CDP `Browser.setWindowBounds`. Chrome does not go below a window width of 500 pixels, visible or headless (checked with Chrome 159 on macOS), so use `--viewport` on the reading or acting command for a narrower page, as shown in [Responsive checks](#responsive-checks). The page of a tab behind another tab keeps its size until the tab is in front. `resize` does not change which tab is in front: it prints a line that starts with `warning: ` on stderr, also with `--quiet`, and exits with 0. Bring the tab to the front with `web-view tab switch`. `resize --viewport` was removed in 0.18.0. The initial size is controlled by `web-view start --window-size WxH` (default `1920x1080`).

`web-view tab <verb>` manages the tab lifecycle as a thin pass-through to the library's `cdp.open_tab` / `cdp.close_tab` / `cdp.switch_to_tab` helpers. `tab new` opens a fresh tab (`about:blank` unless `--url` is given) and is the preferred form for new code over `navigate --new-tab` (which keeps working). `tab close` requires `--tab` on purpose: closing is destructive, so there is no implicit "first tab" default that could discard a logged-in session by accident. `tab switch` is non-destructive and therefore defaults to the first tab when `--tab` is omitted. Tab selection mirrors `navigate`: a 0-based index (negatives count from the end), a URL substring, or `unique:<substring>`.

`web-view eval` runs a JavaScript expression in a tab (or a chosen frame via `--frame`) and prints the result to stdout as JSON, so it composes with `jq` and friends. It is the escape hatch for anything the structured verbs do not cover (reading `currentSrc` off every `<video>`, pulling computed styles, scraping a value). A result that is not plain JSON data prints an error to stderr, nothing to stdout, and exits 1: a DOM node, `NaN`, `Infinity`, `-Infinity` or a `Date`, also inside an object or an array. Return plain values from a node, such as its `textContent`. `undefined` prints `null`. The content of some objects is lost without an error: a `Map` or a `Set` prints `{}`, so convert it first, for example with `Array.from(value)`. A script that throws, does not parse, or returns a rejected promise prints one line to stderr, `error: the script failed: ` and the first line of the message (at most 300 characters), nothing to stdout, and exits 1. To read the stack, catch the error in the script and return `error.stack`. When the page loads again or goes away first, the line is `error: the page went to another address before the script ended`. The expression comes from exactly one source: inline `--js "<expr>"`, `--js -` to read it from stdin (`echo "document.title" | web-view eval --js -`), or `--js-file <path>` to read it from a file (`web-view eval --js-file ./find-media.js --frame index_lms`). `--js` and `--js-file` are mutually exclusive; a `--js-file` that cannot be read errors on stderr and exits 1. Keeping multi-line scripts in a file or piping them in avoids the shell-quoting pain of inline JS.

Reusable JavaScript function expressions can take a JSON argument without
generating a new script for each invocation:

```sh
web-view eval --js-file ./inspect.js --argument '{"selector":"button"}' --tab unique:example.com
```

For example, `inspect.js` can contain `argument => document.querySelector(argument.selector)?.textContent`.
The argument must be valid JSON; invalid input stops before connecting. For the
library, use `cdp.evaluate(page, expression, argument)`.

`web-view download` fetches a URL through the browser context with `context.request.get`, so the logged-in session's cookies travel with the request and a resource behind a login is reachable without re-authenticating. It saves the body to `--out` and prints the HTTP status and saved byte count. A file that exists is replaced. A status that is not from 200 to 299 writes nothing: a file that exists keeps its content, and no file or directory is created. It prints the status and `bytes: 0`, with an error on stderr, and exits 1. Pair it with `eval` to first discover a media URL, then pull it: `web-view eval --js "document.querySelector('video').currentSrc" | tr -d '"' | xargs -I{} web-view download --url {} --out clip.mp4`.

`web-view issue` prepares an issue about `web-view` itself. `issue guide` prints the instructions: the search for an existing issue, the evidence, the sections, the rules for the content and the `gh` command that opens it. `--skeleton` prints only an empty body:

```bash
web-view issue guide --skeleton defect > body.md
web-view issue facts --port 9333
web-view issue check body.md --type defect
```

`issue facts` prints the versions of `web-view`, Python and the system. With `--port` it adds the version of that Chrome and `visible` or `headless`, or `unknown` when the Chrome runs with a replaced user agent. It only asks the browser for its version, so no tab changes; when no Chrome answers, it exits 1 within 2 seconds. `issue check` judges only the form of the body (sections, order, checkboxes of `Done when`, paths of a home directory), prints one line for each problem and exits 1 when there is one. No verb opens an issue.

For programmatic use, the CLI is just a wrapper: everything is exposed via `from web_view import cdp`.

<div align="right"><a href="#contents">↑ Back to top</a></div>

---

## Library reference

> [Chrome lifecycle](#chrome-lifecycle) · [Connect + tab selection](#connect--tab-selection) · [Navigation + waiting](#navigation--waiting) · [Element interaction](#element-interaction-by-aria-role--name) · [Downloads + uploads](#downloads--uploads) · [Cookies + storage + clipboard](#cookies--storage--clipboard) · [Snapshots + inspection](#snapshots--inspection) · [Recording console + network](#recording-console--network)

### Chrome lifecycle

```python
cdp.start_chrome(*, port=9222, user_data_dir, headless=False, window_size=(1920, 1080),
                 extra_args=None, binary=None) -> Popen
cdp.is_cdp_ready(port, *, timeout_s=15) -> bool
cdp.wait_for_chrome_stopped(port, *, timeout_s=15) -> bool
cdp.stop_chrome(*, port=None, pid=None, process=None) -> int      # exactly one of the three
cdp.list_cdp_instances() -> list[CdpInstance]                      # cross-platform
```

`CdpInstance` is a dataclass with `pid`, `port`, `user_data_dir`, `cmdline`. The `list_cdp_instances()` function filters out Chrome helper processes (renderer, GPU, network) that inherit the parent's `--remote-debugging-port=` cmdline. `stop_chrome` raises `ValueError` for a `port` that is not between 1 and 65535: an instance listed with port `0` has an unknown port, so end it with `pid=`.

### Connect + tab selection

```python
with cdp.connect(port=9222) as (browser, context):    # context manager
    pages = cdp.pages_info(context)                    # [{"url": ..., "title": ...}, ...]

    # Pick a tab. Never use context.pages[0]: it can be RotateCookies.
    page = cdp.find_page(context, url_contains="example.com")
    page = cdp.find_page(context, predicate=lambda url: "checkout" in url and "/v2/" in url)

    new = cdp.open_tab(context, "https://example.com/other")
    page = cdp.switch_to_tab(context, url_contains="example.com/other")
    cdp.close_tab(page)
```

### Navigation + waiting

```python
cdp.goto(page, target_url, *, wait_until="domcontentloaded")
cdp.wait_for_url(page, predicate, *, timeout_s=60) -> str
cdp.back(page) / cdp.forward(page) / cdp.reload(page)
```

`predicate` is a `Callable[[str], bool]`. It receives the current URL, returns True when you're ready to proceed. The call returns the matched URL instantly when the predicate flips true.

### Element interaction (by ARIA role + name)

Except for `press` and `drag`, the interaction helpers take `(root, role, name, *, exact=True, timeout_s=15)`, and `scroll_into_view` defaults to `timeout_s=30`. `timeout_s` limits the wait for the element; the action that follows has Playwright's own limit of 30 seconds. For `scroll_into_view`, `timeout_s` limits the whole scroll. `root` can be a `Page` (whole page) or a `Locator` (scoped to a region, essential for modal dialogs):

```python
cdp.click(root, role, name)
cdp.fill(root, role, name, value)
cdp.check(root, role, name)               # idempotent: won't toggle if already checked
cdp.press(page, "Enter", "Tab")
cdp.scroll_into_view(root, role, name)
cdp.hover(root, role, name)
cdp.dblclick(root, role, name)
cdp.right_click(root, role, name)
cdp.drag(page, source=("button", "Item A"), target=("region", "Trash"))

cdp.set_window_size(page, width=1280, height=720)   # OS window via CDP
cdp.set_viewport(page, width=1280, height=720)      # page only, until the connection closes
```

`name` accepts a string (exact match by default) or a `re.Pattern` (use regex when the accessible name has trailing whitespace, multi-language strings, or partial matches).

**Scoping example:** when a "Save" button appears both in the page and a confirmation dialog:

```python
dialog = page.get_by_role("dialog", name="Add users")
dialog.wait_for(state="visible")
cdp.fill(dialog, "textbox", "Email", "user@example.com")
cdp.click(dialog, "button", "Save")
```

### Downloads + uploads

```python
saved = cdp.capture_download(
    page,
    action=lambda: cdp.click(page, "button", "Download report"),
    destination=Path("./downloads/report.pdf"),
    timeout_s=30,
)

cdp.upload(page, "button", "Choose File", ["/path/to/file.pdf"])

# fetch a resource through the browser context (reuses the session cookies)
report = cdp.download_resource(context, "https://host/report.pdf", Path("./report.pdf"))
# {"status": 200, "bytes": 51234}
# a status that is not from 200 to 299 writes nothing: {"status": 404, "bytes": 0}

# inspect the status and bytes before deciding whether to save them
status, body = cdp.fetch_resource(context, "https://host/report.pdf")
```

`fetch_resource` returns `(status, body)` without writing a file, including for
non-2xx responses. Like `download_resource`, it uses the browser context's
cookies and follows redirects. Both functions load the complete body into memory.

### Cookies + storage + clipboard

```python
cookies = cdp.get_cookies(context, urls=["https://example.com"])
# scope a cookie by domain (path is optional, "/" by default) or by target_url, which gives
# the host, the folder of its path ("/app" for "/app/page") and secure for https;
# a domain or a path that is also given wins
cdp.set_cookie(context, name="session", value="abc", domain="example.com")
cdp.set_cookie(context, name="session", value="abc", target_url="https://example.com")
cdp.clear_cookies(context)

ls = cdp.get_storage(page, kind="local")
cdp.set_storage_item(page, "k", "v", kind="session")
cdp.clear_storage(page, kind="local")

text = cdp.read_clipboard(page)            # needs clipboard-read permission
cdp.write_clipboard(page, "hello")
```

### Snapshots + inspection

```python
png_path, aria_path = cdp.dual_snapshot(page, "checkout", dest_dir=Path("./captures"))
# captures/01-checkout.png  +  captures/01-checkout.aria.yaml

cdp.screenshot(page, Path("./captures/full.png"), full_page=True)

# clip to elements: document-relative boxes of the visible matches, measured without scrolling
boxes = cdp.element_boxes(page, "#panel") + cdp.element_boxes(page, ("button", "Save"))
metrics = cdp.page_metrics(page)   # viewport_width/height, scroll_x/y, document_width/height
cdp.screenshot(page, Path("./captures/panel.png"), clip=boxes[0])
cdp.dual_snapshot(page, "panel", dest_dir=Path("./captures"), clip=boxes[0])
yaml_text = cdp.aria_snapshot(page, destination=Path("./captures/page.aria.yaml"))
# same-origin iframes are inlined by default; pass include_frames=False to opt out
top_only = cdp.aria_snapshot(page, include_frames=False)
# the text of the fields is in the tree, except passwords: a filled one is `(hidden)`

# run JS in a page or a frame and get the deserialised result
sources = cdp.evaluate(page, "[...document.querySelectorAll('video')].map(v => v.currentSrc)")

html = cdp.get_html(page)                                       # full document
html = cdp.get_html(page, locator=page.get_by_role("main"))     # one element

details = cdp.inspect_element(page, "button", "Submit")
# {"outer_html": ..., "tag": "button", "id": ..., "classes": [...], "attrs": {...},
#  "bounding_box": {x, y, width, height}, "is_visible": True, "is_enabled": True}
```

The numeric prefix `NN-` in dual snapshots is auto-assigned by scanning the destination directory, so your snapshots end up in capture order.

### Recording console + network

```python
with cdp.console_recorder(page) as recorder:
    cdp.click(page, "button", "Submit")
    cdp.wait_for_url(page, lambda url: "/done" in url)

print([event.text for event in recorder.errors])

with cdp.network_recorder(page, url_predicate=lambda url: "/api/" in url) as recorder:
    cdp.click(page, "button", "Load more")
    cdp.wait_for_url(page, lambda url: "/results" in url)

for entry in recorder.filter(method="POST", status=200):
    print(entry.request_url, entry.response_json)

cdp.dump_network(recorder, Path("./captures/network.json"))
```

`NetworkRecorder` automatically parses JSON response bodies. `entry.response_json` is the parsed object; `entry.response_body` is the raw text/bytes fallback. `recorder.failed` returns entries that errored or returned 4xx/5xx. `entry.timing_ms` is the time from the start of the request to the end of the response, in milliseconds; it is `None` for a request that failed or did not end before the recorder stopped.

<div align="right"><a href="#contents">↑ Back to top</a></div>

---

## Conventions

| Rule | Why |
|---|---|
| First arg is always the Playwright object | Never reads global state. Easy to test and compose. |
| URLs as strings, predicates as `Callable[[str], bool]` | Predicates beat substring matches for anything non-trivial. |
| Timeouts in seconds at the API boundary | Playwright uses ms internally; this converts. |
| CLI snapshots default to ARIA YAML; `--image` adds PNG | Use YAML for accessible content and selectors; request images for visual checks. |
| Element helpers accept `Page` OR `Locator` as `root` | Scope to a region for modal dialogs. |

### Anti-patterns and replacements

| Anti-pattern | Replacement |
|---|---|
| `page.wait_for_timeout(5000)` | `page.locator("h1").wait_for(state="visible")` |
| `time.sleep(2); click_next()` | `cdp.wait_for_url(page, predicate, timeout_s=30)` |
| `sleep(N)` hoping content renders | `page.wait_for_load_state("load")` |
| Polling URL with `sleep` | `page.wait_for_url(predicate)` |
| `sleep(N)` waiting for network | `cdp.network_recorder` + wait on the request |

Fixed waits are simultaneously **too slow** (you wait the full duration even when ready in milliseconds) AND **too fragile** (you guess "enough time" and it breaks under load).

<div align="right"><a href="#contents">↑ Back to top</a></div>

---

## Real-world recipes

### Drive a multi-step form

```python
from pathlib import Path
from web_view import cdp

with cdp.connect() as (browser, context):
    page = cdp.find_page(context, url_contains="example.com/signup")

    cdp.fill(page, "textbox", "Email", "alice@example.com")
    cdp.fill(page, "textbox", "Password", "••••••••")
    cdp.check(page, "checkbox", "I agree to the terms")
    cdp.click(page, "button", "Continue")

    cdp.wait_for_url(page, lambda url: "/verify" in url, timeout_s=15)
    cdp.dual_snapshot(page, "after-signup", dest_dir=Path("./captures"))
```

### Capture an XHR response after clicking

```python
from web_view import cdp

with cdp.connect() as (_, context):
    page = cdp.find_page(context, url_contains="dashboard")
    with cdp.network_recorder(page, url_predicate=lambda url: "/api/orders" in url) as recorder:
        with page.expect_response(lambda response: "/api/orders" in response.url) as orders_response:
            cdp.click(page, "button", "Refresh")
        orders_response.value.finished()

    orders = next(
        (entry.response_json for entry in recorder.entries if entry.is_json()),
        None,
    )
    print(orders)
```

### Manual login, then automate

A common pattern for research: open Chrome headed, log in manually (handle 2FA, CAPTCHAs, etc.), then attach a Python script to the live session.

```bash
# Terminal 1
web-view start --port 9222
# Now log into the target site in the visible Chrome window.

# Terminal 2 (after you're logged in)
python my_script.py
```

In `my_script.py`:

```python
from web_view import cdp

with cdp.connect(port=9222) as (_, context):
    page = cdp.find_page(context, url_contains="target-site.com")
    ...
```

### Iterate selector authoring against a live page

```python
from pathlib import Path
from web_view import cdp

with cdp.connect() as (_, context):
    page = cdp.find_page(context, url_contains="target.com")

    # Dump the role/name tree to YAML for offline browsing.
    cdp.aria_snapshot(page, destination=Path("./scratch/tree.yaml"))

    # Inspect a candidate element.
    print(cdp.inspect_element(page, "link", "Sign in"))
```

Open `scratch/tree.yaml` in your editor. Every element shows up as `- role "name"`. Pick the one you want, write the selector, re-run.

<div align="right"><a href="#contents">↑ Back to top</a></div>

---

## Cross-platform notes

- **Chrome path** is auto-detected via `_resolve_chrome_binary()`:
  - macOS: `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`
  - Windows: `C:\Program Files\Google\Chrome\Application\chrome.exe` (and `(x86)`)
  - Linux: `which google-chrome | chromium-browser | chromium | chrome`
  - Override via `cdp.start_chrome(binary="/custom/path")`.
- **Process control** uses `os.kill`/`os.killpg` on Unix and `os.kill`/`process.terminate()` on Windows. No manual platform branching needed in your code.
- **User profile dir**: pick anywhere persistent. `~/.cache/web-view/profile` is the CLI default. Keep one per research project to avoid cross-contaminating logins.

<div align="right"><a href="#contents">↑ Back to top</a></div>

---

## Development

Clone, install in editable mode, hook up `dev-quality`:

```bash
git clone https://github.com/lipex360x/web-view
cd web-view
uv sync --extra dev
uv run pre-commit install
```

The pre-commit config uses [`dev-quality`](https://github.com/lipex360x/dev-quality) `v0.15.3`, the same `check-all` (abbreviation linter, comment linter, complexity / size caps, ruff check, ruff format) that drives the rest of the `lipex360x` ecosystem. Run it manually with:

```bash
uv run pre-commit run --all-files
```

Tests:

```bash
uv run pytest
```

<div align="right"><a href="#contents">↑ Back to top</a></div>

---

## Project links

- **Releases & changelog:** <https://github.com/lipex360x/web-view/releases>
- **Design decisions (ADRs):** [`docs/adr/`](docs/adr/). Start with [`0001-cli-interaction.md`](docs/adr/0001-cli-interaction.md) (records the `web-view do <verb>` family design).
- **Issue tracker:** <https://github.com/lipex360x/web-view/issues>
- **AI contributor guide:** [`AGENTS.md`](AGENTS.md): project conventions for coding agents.

<div align="right"><a href="#contents">↑ Back to top</a></div>

---

## License

MIT. See [LICENSE](LICENSE).
