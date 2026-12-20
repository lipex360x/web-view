# Changelog

All notable changes to this project will be documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Development

- Consolidate project instructions for coding agents in `AGENTS.md`.
- Document the release policy and reconstruct historical release notes.

## [0.25.9] - 2026-12-20

### Fixed

- `web-view -h` says that a path that cannot be written leaves no capture and no
  part of a file. It said that no file is left, but a file that was there before
  and cannot be written stays, with its content. No command changes its behavior.

## [0.25.8] - 2026-12-20

### Fixed

- `download` and `cdp.download_resource` write nothing when the status of the answer
  is not from 200 to 299. A file that exists keeps its content, and no file or
  directory is created. They replaced the file with the body of the error answer.
  The command prints `bytes: 0`, with the same error line and exit status 1 as
  before, and the function returns 0 bytes.
- `download -h`, the README and the bundled skill say it.

## [0.25.7] - 2026-12-20

### Fixed

- `snap` and `cdp.aria_snapshot` no longer give the password typed in a field. A
  filled password field has the value `(hidden)`, also in a frame and in the name
  of an element around the field, such as a table row. An empty one has no value,
  as before. A password field is an `input` with the type `password`, or with
  `autocomplete` equal to `current-password` or `new-password`. The text of the
  other fields stays. When the passwords of a page cannot be hidden, the snapshot
  ends with an error and no tree.
- `snap -h`, the README and the bundled skill say that a snapshot holds the text of
  the fields, except passwords.

## [0.25.6] - 2026-12-20

### Fixed

- The examples of `snap -h`, `do upload -h` and the README name elements that
  exist. `--role alert --name '<text>'` finds no alert by its text, and the name of
  a file input with no label is `Choose File`, not `Choose file`.
- `snap -h`, the README and the bundled skill say that some roles, such as `alert`,
  take their name from an attribute such as `aria-label` and not from their text.

## [0.25.5] - 2026-12-20

### Fixed

- `inspect` never prints the text of a textarea. With `--visibility`, the text of
  an element around a textarea had its default text. For an element that is not
  displayed, and for an SVG, `--text`, `--links` and the labels of `--fields` had it
  too. The options of a select stay in the text.
- `resize` prints a line that starts with `warning: ` on stderr when the page of
  the tab kept its size, because the tab is behind another one. The line gives the
  `web-view tab switch` command that brings the tab to the front. The exit status
  stays 0, and `--quiet` does not hide the line.
- `NetworkEntry.timing_ms` has the time from the start of the request to the end of
  the response, in milliseconds. It was `None` for every entry. It stays `None` for
  a request that failed or did not end.
- The docstring of the `web_view` package shows an example that runs.

## [0.25.4] - 2026-12-19

### Fixed

- `console -h`, the README and the bundled skill say that the entries are in the
  order that Chrome reports them, and that a `csp` entry can come after the
  messages of scripts that ran later. They said that the entries are in the order
  they happened.
- `inspect -h`, the README and the bundled skill say which text of a form
  `inspect` can print: the options of a select and, with `--visibility`, the
  default text of a textarea. They said that these values are left out. Text
  typed in a field is never printed.

## [0.25.3] - 2026-12-19

### Fixed

- A file or a directory that an option names and that cannot be read or written
  prints one line with the option, the path and the reason of the system, with
  exit status 1. `snap`, `download`, `start` and `eval` could print a traceback.
  - `error: cannot write to --destination-dir '<path>': <reason>`, and the same
    form for `download --out`, `start --user-data-dir`, `perf --trace`,
    `install skill --target`, `do upload --file` and `eval --js-file`.
  - The reason for a script that is not UTF-8 is `the file is not UTF-8 text`.
  - `perf --trace`, `install skill --target` and `do upload --file` had a line
    with other words, such as `error: no such file: <path>`.
- A command that fails in this way leaves no capture and no part of a file.
  `install skill` puts back the files that were there.
- `start` prints one line when Chrome does not answer in 15 seconds. The line
  names the port and the profile directory, which another Chrome may use. It
  printed a traceback. Every process that this `start` began is ended.
- The error line of the browser loses the name of the method, such as
  `Page.evaluate: `, only at the start of the message. Words in the middle of the
  message could be removed.

## [0.25.2] - 2026-12-19

### Fixed

- `start -h` and the README say which port `start` refuses: one where a Chrome
  with CDP already listens. They said any port in use.
- `web-view -h` and the README say that `issue check` prints the problems of a
  body on stdout. They said that every failed run prints its error on stderr.

## [0.25.1] - 2026-12-19

### Fixed

- Every command that takes `--port` refuses a number that is not from 1 to
  65535, with one error line and exit status 1, before it looks for an instance.
  - For 0: `error: port 0 means that the port of an instance is not known;
    web-view snap needs a real port`, with the name of the command. A command
    other than `stop` could print a traceback.
  - For any other number: `error: 70000 is not a port; give a number from 1 to
    65535`. `stop` said that the port of an instance is not known, which is true
    only for 0.
- `cdp.stop_chrome(port=...)` raises `ValueError` with the same two reasons.
- `wait`, `state`, `perf` and `console` print one line for a refusal of the
  browser: their own words and the first line of the message, at most 300
  characters. They printed the call log of Playwright below it. The usage log
  keeps the class of the error only, as it does for the other commands.
- `do upload --file` with a file that does not exist prints `error: no such file:
  <path>`, before it connects to the browser. It printed a traceback.
- `snap -h`, the README and the bundled skill say that an element with
  `visibility: visible` inside a parent with `visibility: hidden` is on the
  screen and not in the tree.
- The docstring of `web_view.cdp` says which functions return their
  `destination`. `aria_snapshot` returns the text of the tree.

## [0.25.0] - 2026-12-19

### Changed

- **Breaking:** the package declares `playwright>=1.62`. It declared
  `playwright>=1.59`, but with 1.59 to 1.61 `web-view snap` left out the content
  of a frameset document inside a frame and said nothing. An installer now
  refuses these versions beside `web-view`.
- `cdp.set_cookie` takes `target_url` together with `path`, `domain` or both, and
  keeps them as given. It raised `ValueError`.
- `cdp.set_cookie` with a `target_url` that is not an `http` or `https` URL with
  a host raises `ValueError`. It raised an error of Playwright.

### Fixed

- `cdp.set_cookie` with `target_url` alone stores the same path with every
  allowed Playwright: the default path of RFC 6265, section 5.1.4. For
  `https://example.com/app/page` and `https://example.com/app/` it is `/app`.
  With Playwright 1.65.3 and older it was `/app/`.
- `cdp.set_cookie` with `secure=True` and an `http` `target_url` stores a secure
  cookie. The option was lost.

## [0.24.7] - 2026-12-19

### Fixed

- A mistake of use, or a refusal of the browser, prints one line on stderr and
  exits 1. It printed a Python traceback of 20 to 66 lines.
  - `start` on a port in use: `error: port 9222 already has a CDP-listening
    Chrome`.
  - `snap --image --selector` with a selector that is not valid CSS: the line
    that `inspect` prints.
  - A `do` verb whose target matches more than one element: `error: the target
    matches 2 elements; give a target that matches 1`.
  - `eval` whose page goes away or loads again first: `error: the page went to
    another address before the script ended`.
  - Any other error of the browser library that ended a command with a
    traceback: `error: ` and the first line of its message, at most 300
    characters.
- The usage log keeps these lines in place of `Traceback (most recent call
  last):`. For any other error of the browser library it keeps the class only,
  as in `error: the browser refused the operation (TimeoutError)`, because the
  message can hold text of the page.

`web-view do --debug` still prints the full traceback, and so does an error that
does not come from the browser library: it is a defect to report.

## [0.24.6] - 2026-12-19

### Fixed

- `web-view stop --port 0` ends nothing and exits 1 with one error line. It
  ended every Chrome whose port is not known, all at once, because `web-view
  list` shows each of them with port 0. A negative port, or one above 65535,
  gets the same refusal.
- `cdp.stop_chrome(port=...)` raises `ValueError` for the same ports. `pid=` and
  `process=` do not change.

## [0.24.5] - 2026-12-19

### Fixed

- Correct texts that did not match the code. No command changes its behavior.
  - `console -h`, the README and the bundled skill now say that only the entries
    of the last page are printed when the page goes to another page before the
    load event.
  - `usage -h` said that `--clear` alone always deletes the file. With no run to
    remove, it changes no file.
  - `usage -h` and the bundled skill now say that the usage log also holds the
    JSON of `eval --argument`.

## [0.24.4] - 2026-12-19

### Fixed

- The usage log keeps only the type of the error of a script of `web-view eval`
  that failed, as in `error: the script failed (TypeError)`. Since 0.23.3 it kept
  the message, which can hold text of the page. A thrown value that is not an
  error, or an error with a name that JavaScript does not define, gives `error:
  the script failed`. The line on stderr is the same as before. Lines that are
  already in a log do not change: `web-view usage --clear` removes them.

## [0.24.3] - 2026-12-19

### Fixed

- The docstring of `web_view.cdp` lists every module of the package under
  `PACKAGE LAYOUT`. The lines of `_evaluate` and `_window` were missing.

## [0.24.2] - 2026-12-19

### Fixed

- The package declares `playwright>=1.59`. It declared `playwright>=1.40`, but
  `web-view snap` ended with a traceback on every version below 1.59. An
  installer now refuses an older Playwright beside `web-view`.

## [0.24.1] - 2026-12-19

### Fixed

- `web-view snap --image` with `--selector` or `--role` and `--name` no longer
  saves an empty image of an element with `visibility: hidden`. A match counts as
  visible when its width and height are above 0 and its computed `visibility` is
  `visible`. The other matches are left out of the image, and a target with no
  visible match exits 1 without writing files, as for `display: none`.
  `opacity: 0` and a position outside the viewport still count as visible.
- `cdp.element_boxes` follows the same rule. It also skips an element with only a
  width or only a height, which it returned before.

## [0.24.0] - 2026-12-19

### Added

- `web-view usage --clear` removes every run from the usage log and deletes the
  file. With `--before YYYY-MM-DD` it removes only the runs that started before
  that day, in UTC. No other command removes a line, and a failure leaves the log
  as it was.
- `web-view usage` ends with the path of the log and its size. Over 5 MB, one
  more line gives the command that removes the runs from before last month.
- `web-view usage --json` has a key `log` with `path` and `bytes`.
- `web-view usage -h` ends with the path of the log and its size, or says that
  the log is off.

## [0.23.3] - 2026-12-19

### Fixed

- A script of `web-view eval` that throws, does not parse, or returns a rejected
  promise prints one line, `error: the script failed: <message>`, and no Python
  traceback. The line holds the first line of the message, at most 300
  characters. The exit status is still 1 and stdout is still empty. Other
  failures of `eval` keep their messages.
- With the usage log on, `error` holds that line instead of
  `Traceback (most recent call last):`, up to the 200 characters of every
  `error`. The message comes from the script, so it can quote the page.

## [0.23.2] - 2026-12-19

### Fixed

- With several CDP Chrome instances and no `--port`, a command no longer prints
  `web-view stop --port <port>` lines. It prints one `--port <port>` line for
  each instance, in ascending order, and names `web-view list`. Only
  `web-view stop` prints complete `web-view stop --port <port>` lines.
- An instance whose port is not known (port `0` in `web-view list`) no longer
  counts when `--port` is omitted. One normal instance next to it is used
  without `--port`. When it is the only instance, the command says that no
  instance is running, and `web-view stop` does not stop it.

## [0.23.1] - 2026-12-19

### Fixed

- Correct texts that did not match the code. No command changes its behavior.
  - `snap -h`, the README and the bundled skill now say that a target of
    `snap --image` counts as visible when it has a size, also with
    `visibility: hidden`.
  - `issue check -h` said that only a required section is checked for
    repetition, content and order. Every section is.
  - The README example for a library dependency asks for `playwright>=1.59`.
    Older versions do not have the page snapshot that `snap` uses.

## [0.23.0] - 2026-12-19

### Added

- A usage log, off by default. With `WEB_VIEW_USAGE_LOG` set to a file path,
  each run adds one JSON line to that file: the start, the duration, the
  command, its arguments, the exit status, the first error line and the version.
  The script of `eval` is kept only as a digest, its length and its first 80
  characters. The output of a command is never kept.
- `web-view usage [--since YYYY-MM-DD] [--json]` sums the log: the runs, the
  failures and the time of each command, and the most used scripts of `eval`.

## [0.22.3] - 2026-12-16

### Fixed

- Correct texts that did not match the code. No command changes its behavior.
  - `tab -h` and the `--tab` option of `eval -h` now name
    `unique:<substring>`.
  - The README said that `navigate --tab` and the `tab` verbs accept only an
    index or a URL substring. They also accept `unique:<substring>`.

## [0.22.2] - 2026-12-16

### Fixed

- Name `unique:<substring>` in the help of every command that accepts it. No
  command changes its behavior.
  - `navigate -h`, `resize -h`, `tab close -h` and `do press -h` now say that
    `--tab unique:<substring>` requires exactly one URL match.
  - The `--tab <T>` line of the `do -h` epilogue names `unique:<substring>`.
  - The README command overview and the bundled skill list the selector.
- Remove the em dashes from the `web-view -h` and `web-view start -h` texts
  and from `README.md`.

## [0.22.1] - 2026-12-15

### Fixed

- Correct texts that did not match the code. No command changes its behavior.
  - `do -h` said that with `--role/--name` every action on a visible element
    that is not ready can take 30 seconds more. Since 0.22.0 this does not
    apply to `scroll-into-view`, where `--timeout` limits the whole scroll.
  - The bundled skill said that `--timeout` works only where supported.
    Every element action takes it, and the extra 30 seconds apply only with
    `--role/--name`.
  - The examples of `tab switch -h` and `install skill -h` use generic names.

## [0.22.0] - 2026-12-15

### Fixed

- `--timeout` now works for `do scroll-into-view`, and for `do fill` and
  `do upload` with `--selector`. Before, these commands ignored it and a
  missing element always cost 30 seconds. Without `--timeout` they wait as
  long as before: 30 seconds, or 15 seconds for `fill` and `upload` with
  `--role/--name`. The timeout error gives the wait that was really used.

### Added

- `cdp.scroll_into_view` takes `timeout_s` (default 30).

## [0.21.1] - 2026-12-15

### Fixed

- Correct texts that did not match the code. No command changes its behavior.
  - `do scroll-into-view -h` said that `--timeout` sets the wait for the
    element, with a default of 15 seconds. The option is ignored: the command
    waits up to 30 seconds.
  - `do fill -h` and `do upload -h` say that `--timeout` applies only with
    `--role/--name`. With `--selector` it is ignored and the wait is up to
    30 seconds.
  - The README contents list no longer links to an "Acknowledgements" section
    that does not exist. The "Page load performance" and "Console messages and
    CSP violations" sections move from after the license into the quick start.

## [0.21.0] - 2026-12-15

### Added

- `web-view console` loads a page with `--url`, or reloads the selected tab with
  `--reload`, and prints the console messages, uncaught exceptions and Content
  Security Policy violations seen until the load event, as one JSON object with
  `url` and an ordered `entries` list. It listens before the navigation starts,
  so it sees what a listener added with `eval` after `navigate` misses. It takes
  `--port`, `--tab` and `--timeout` like `perf`, and exits 0 whenever the page
  reached the load event.

## [0.20.1] - 2026-12-14

### Fixed

- Correct the help texts, the bundled skill and the README where they did not
  match the code. No command changes its behavior.
  - `eval` prints `{}` for a `Map` or a `Set`, without an error. The texts said
    that every result that is not plain JSON data is an error.
  - `navigate -h` and `snap -h` say what happens without a running Chrome: the
    command prints how to start one, not a list of ports.
  - `do scroll-into-view -h` says that an element with `display: none` fails
    after up to 30 seconds.
  - The CLI reference in the README does not show 9222 as the default port of
    `navigate` and `snap`. They have no default port.
  - The README says that every command that needs a running Chrome prints
    guidance when there is none.

## [0.20.0] - 2026-12-14

### Changed

- **Breaking:** `web-view eval` fails when the result is not plain JSON data: a
  DOM node, a window, `NaN`, `Infinity` or `-Infinity`, also inside an object or
  an array. It prints nothing to stdout, prints
  `error: eval result is not JSON-serialisable` to stderr and exits 1. Before, a
  node printed the string `"ref: <Node>"` and the numbers printed text that is
  not valid JSON, with exit status 0. A real string `ref: <Node>` still prints,
  and `undefined` still prints `null`. `cdp.evaluate` does not change.

### Fixed

- `web-view eval` prints the same error for an object that contains itself.
  Before, it printed a traceback.

## [0.19.2] - 2026-12-14

### Fixed

- `cdp.set_cookie` works with `target_url`. The call always sent a path, so
  Playwright refused every call with a URL. The default of `path` is now "not
  given": a cookie with `domain` and no `path` still gets the path `/`.
- `cdp.set_cookie` raises a `ValueError` that names the two valid options when
  the call has `target_url` together with `path` or `domain`, or has neither
  `target_url` nor `domain`. Before, these calls failed with an error from
  Playwright.

## [0.19.1] - 2026-12-13

### Fixed

- Correct two texts that did not match the code. No command changes its
  behavior.
  - `eval -h`, the bundled skill and the README say that a DOM node prints the
    string `"ref: <Node>"` and exits 0. A result such as a `Date` is an error.
  - The `cdp.set_cookie` example in the README uses `domain`. With `target_url`
    the call failed.

## [0.19.0] - 2026-12-13

### Added

- `web-view issue guide` prints how to open an issue that a developer can
  implement without more questions: what to do before, the evidence, the
  sections, the rules for the content, privacy and the `gh` command.
  `--skeleton defect` and `--skeleton capability` print only an empty body.
- `web-view issue facts` prints the versions of `web-view`, Python and the
  system. `--port` adds the version of the Chrome on that port, and `visible`,
  `headless` or `unknown`.
- `web-view issue check <file> --type defect|capability` checks the form of an
  issue body: the sections and their order, the checkboxes of `Done when`, and
  paths of a personal home directory.

### Changed

- The bundled skill names `web-view issue guide` for opening an issue, in place
  of its own short rules.

## [0.18.1] - 2026-12-13

### Fixed

- Correct the help texts, the bundled skill and the README where they did not
  match the code. No command changes its behavior.
  - The default tab is the first tab. No tab is skipped as a helper.
  - `do --frame auto` can act on an element in a cross-origin frame.
  - `do --timeout` limits the wait for the element, with the exceptions listed
    in `web-view do -h`.
  - `start` without `--url` shows the New Tab page, not `about:blank`.
  - `do drag -h` names `page.drag_and_drop` for drags by CSS selector.
  - The skill gives the executable path relative to the home directory.
  - The README lists `perf` and `eval --argument` in the CLI reference, passes a
    `Path` as `dest_dir`, and waits for the response in the XHR recipe.

## [0.18.0] - 2026-12-13

### Added

- `--viewport <width>x<height>` on `snap`, `eval`, `inspect`, `state`, `wait`,
  and every `do` verb sets the page size in CSS pixels for that command, for
  example `web-view snap phone --image --viewport 360x740`. It applies before
  the command reads or acts, and the browser window does not change.

### Changed

- The `resize` help gives the minimum window width of Chrome, 500 pixels, for a
  visible and for a headless Chrome.

### Removed

- **Breaking:** `resize --viewport`. Chrome dropped the page size when the
  command ended, so no later command could see it. The flag now fails and names
  the new option. Replace `web-view resize --width 360 --height 740 --viewport`
  with `--viewport 360x740` on each command that reads or acts on the page.
  `resize` without the flag still resizes the window.

## [0.17.1] - 2026-12-13

### Fixed

- `snap` and `cdp.aria_snapshot` include the tree of same-origin child frames
  again instead of ending with an `AttributeError`. This covers `snap`,
  `snap --stdout`, and `snap --image`.
- A frame that cannot be read is marked
  `- iframe "<url>" (could not be read, not captured)` and the rest of the tree
  is kept.
- `srcdoc` and `about:blank` frames are captured as part of their parent's
  origin instead of being annotated as cross-origin.

## [0.17.0] - 2026-12-08

### Added

- `cdp.fetch_resource` returns the HTTP status and body bytes through a browser
  context without writing a file, including for non-2xx responses.

## [0.16.1] - 2026-12-08

### Fixed

- Include the `py.typed` marker so type checkers can use the library's annotations.

## [0.16.0] - 2026-12-07

### Added

- `snap --image` can limit the PNG to elements or a window region. `--selector`
  (repeatable) and `--role` + `--name` pairs capture the box that covers every
  visible match, including targets below the fold, with optional `--padding N`
  or `--padding horizontal,vertical`. `--region x=..,y=..,width=..,height=..`
  reads the viewport size and accepts pixels or percentages; omitted keys stay
  loose, and with targets each key replaces only that edge. A missing target
  exits 1 with a concise error. The library adds `cdp.page_metrics`,
  `cdp.element_boxes`, and a `clip` option on `cdp.screenshot` and
  `cdp.dual_snapshot`.

## [0.15.0] - 2026-11-25

### Added

- `web-view perf` measures one navigation or reload and reports navigation timings,
  resource durations, and observed LCP and CLS through the load event. It can
  also export a Chrome DevTools trace. A navigation timeout stops loading the
  selected tab before the command removes its instrumentation.

## [0.14.0] - 2026-11-24

### Added

- `snap --stdout` prints a bounded accessibility snapshot without saving a file;
  `--max-chars` changes the limit or explicitly requests the complete tree.

## [0.13.1] - 2026-11-24

Version 0.13.0 was never merged into `main`.

### Added

- `inspect --visibility` reports bounded visibility evidence for matching DOM
  elements, including hidden elements and relevant ancestor styles.
- The bundled skill asks agents to identify reusable tool gaps and suggest
  privacy-safe backlog issues when scripts or workarounds are needed.
- Clarified that agents report missing capabilities after using ad hoc scripts,
  including when the user's primary task succeeds.
- Clarified when an existing inspection is sufficient and when to request a
  timeout traceback, and documented navigation's available timeout options.

### Fixed

- Action timeouts now return a concise error with the target and context instead
  of a traceback. Use `web-view do --debug <verb> ...` for full details.
- Element action help now describes unique tab selection and timeout debugging.
- The skill and action help clarify CSS selector syntax for hidden elements.

## [0.12.1] - 2026-11-24

Version 0.12.0 was never merged into `main`.

### Added

- `web-view wait` waits for a URL substring or a visible/hidden element or text
  in the selected tab, with a configurable timeout.

### Changed

- `web-view tab switch` accepts `unique:<substring>` and rejects ambiguous matches.

## [0.11.0] - 2026-11-24

### Added

- `web-view state` reports a selected page's URL, title and document readiness;
  `--text-limit` optionally includes a bounded visible text excerpt.

## [0.10.0] - 2026-11-21

### Added

- `web-view inspect` reports focused text, links and field metadata as JSON for
  a selected page region, with optional frame and tab selection.

## [0.9.0] - 2026-11-19

### Added

- `eval --argument` passes a JSON value to a JavaScript function expression;
  `cdp.evaluate` accepts the same optional argument.
- `unique:<substring>` tab selectors reject ambiguous URL matches. `snap --tab`
  accepts the same selectors as other tab-aware commands.

## [0.8.0] - 2026-11-12

### Changed

- `web-view snap` now generates only ARIA YAML by default. Pass `--image` to retain PNG + YAML output and the previous PNG-first stdout order. Both modes share capture numbering; `cdp.dual_snapshot` is unchanged.

### Development

- Align the quality gate with the configured 100-character line length, complete type annotations, and share tab connection/error handling across CLI actions.

### Added

- A bundled `web-view` agent skill for guided CDP browsing and YAML-first page inspection.
- `web-view install skill` with Codex/Claude selection, local/global scope, explicit destination, and backup-preserving `--force` updates.

## [0.7.0] — 2026-06-18

### Added

- **`web-view eval --js-file <path>` and stdin (`--js -`)** give `eval` two more ways to supply the expression beyond inline `--js "<expr>"`. `--js-file` reads the JavaScript from a file; `--js -` reads it from stdin (`echo "document.title" | web-view eval --js -`, `cat find-media.js | web-view eval --js - --frame index_lms`). `--js` and `--js-file` are a required, mutually exclusive group, so passing both or neither is rejected with a clear argparse error. A missing or unreadable `--js-file` prints a structured error to stderr and exits 1. Inline `--js`, the `--frame` / `--tab` / `--port` behaviour, and the JSON output path are unchanged. This lets reusable multi-line `.js` snippets run natively through the CLI instead of being quoted inline or pushed into separate Playwright scripts. Closes #17.

## [0.6.0] — 2026-06-18

Iframe support (#11): see and act inside same-origin iframes, plus two new
escape-hatch verbs. Three additive parts, all backward-compatible.

### Added

- **`web-view eval --js "<expr>"`** (library: `cdp.evaluate(root, expression)`) runs a JavaScript expression in a tab, or in a chosen frame via `--frame`, and prints the result to stdout as JSON. It is the escape hatch for anything the structured verbs do not cover (read `currentSrc` off every `<video>`, scrape a computed value). A result that cannot be serialised to JSON prints a structured error to stderr and exits 1 instead of leaking a traceback. Part 3 of #11.
- **`web-view download --url <u> --out <path>`** (library: `cdp.download_resource(context, source_url, destination)`) fetches a URL through the browser context (`context.request.get`), so the logged-in session's cookies travel with the request and a resource behind a login is reachable without re-authenticating. Saves the body to `--out` and prints the HTTP status + saved byte count; a non-2xx status prints an error to stderr and exits 1. `cdp.evaluate` and `cdp.download_resource` are exported in `web_view.cdp.__all__`. Part 3 of #11.
- **`--frame` selector for `web-view do <verb>`** lets every element-targeting verb (`click`, `fill`, `check`, `hover`, `dblclick`, `right-click`, `scroll-into-view`, `upload`, `drag`) act on an element inside an iframe. Grammar mirrors `--tab`: an index (`--frame 1`, 0-based, `0` is the top frame), a URL substring (`--frame index_lms`), or `auto` (the default). `auto` cheap-probes the top frame and every same-origin frame with a non-waiting `.count()` and acts on the first that holds the element, so an in-frame button is clicked without naming its frame and the probe never multiplies `--timeout` across frames. An unresolvable `--frame` (out-of-range index, no URL match) prints a structured error to stderr and exits 1. `press` is intentionally excluded: keyboard input targets focus, not a frame. Part 2 of #11.
- **`web-view snap` recurses into same-origin iframes** (and `cdp.aria_snapshot(page, include_frames=True)`). The ARIA YAML now expands each `- iframe` leaf in place: same-origin frames have their accessibility tree inlined under the node and labelled with the frame URL, so content rendered inside an iframe (SCORM / HTML5 courses, embedded players) becomes visible to the structured snapshot instead of stopping at a bare `- iframe`. Cross-origin frames are annotated `- iframe (cross-origin, not captured)` rather than dropped silently, and never raise. `web-view snap --no-frames` (library: `include_frames=False`) reproduces the previous top-frame-only output. `cdp.dual_snapshot` threads `include_frames` through. Part 1 of #11.

## [0.5.0] — 2026-06-18

### Added

- **`web-view --version` / `-v`** — print the installed version and exit. Resolves the version from the installed package metadata (`importlib.metadata`), so it always matches the distribution actually on `PATH` rather than a hardcoded string.

## [0.4.0] — 2026-06-18

### Added

- **`web-view tab new/close/switch`** — tab-lifecycle CLI family under a single `tab` parent. Three verbs graduate from library to CLI: `new` opens a tab (loads `about:blank` by default, or `--url <URL>`); `close --tab <index|substring>` closes a tab (`--tab` is required because closing is destructive, so there is no implicit default); `switch [--tab <index|substring>]` brings a tab to the front (defaults to the first non-helper tab). Every verb accepts `--port` (auto-resolves like `navigate`/`snap`/`stop`) and `--quiet`/`-q`. Tab selection mirrors `navigate` (`--tab` is a 0-based index, negatives allowed, or a URL substring). A thin pass-through over the existing `cdp.open_tab` / `cdp.close_tab` / `cdp.switch_to_tab` helpers. Lands the root command list at 8 (`start | list | stop | navigate | snap | do | resize | tab`), the cap codified in [ADR 0001](docs/adr/0001-cli-interaction.md). The pre-existing `web-view navigate --new-tab` keeps working; `web-view tab new` is the preferred form for new code.

## [0.3.0] — 2026-05-28

### Added

- **`web-view resize --width <W> --height <H>`** — resize the OS Chrome window on a running CDP instance. Uses CDP `Browser.setWindowBounds`. Accepts the standard runtime flags (`--port`, `--tab <index|substring>`, `--quiet`/`-q`) and the resize-specific `--viewport` switch to override only the page viewport (via Playwright `set_viewport_size`) without touching the OS window.
- **`web-view start --window-size WxH`** — initial window size when launching Chrome. Replaces the previously hardcoded `--window-size=1920,1080` Chrome launch flag with one driven from the kwarg. Default unchanged (`1920x1080`).
- **Library helpers** in a new `cdp/_window.py` module:
  - `cdp.set_window_size(page, *, width, height)` — OS-level resize via CDP.
  - `cdp.set_viewport(page, *, width, height)` — page-level viewport override.
- `cdp.start_chrome(*, window_size=(1920, 1080), ...)` — new kwarg threaded through to the Chrome launch flag.

## [0.2.0] — 2026-05-28

### Added

- **`web-view do <verb>`** — element-interaction CLI family. Ten verbs graduate from library to CLI under a single parent: `click`, `fill`, `check`, `press`, `hover`, `dblclick`, `right-click`, `scroll-into-view`, `upload`, `drag`. Element addressing defaults to `--role + --name` (matches the `.aria.yaml` emitted by `web-view snap`); `--selector <css>` is the mutually exclusive escape hatch. Every verb accepts `--port` (auto-resolves like `navigate`/`snap`/`stop`), `--tab <index|substring>` (same semantics as `navigate`), `--timeout <seconds>` (default 15), and `--quiet`/`-q` to silence the success ack. `fill` reads its value from stdin when `--value` is omitted; `press` accepts a comma-separated chord list (`"Control+a,Backspace"`); `drag` uses a `role:name` micro-syntax for `--from`/`--to`. Closes the read-yaml → act loop from `web-view snap` without dropping into a Python REPL. Design recorded in [ADR 0001](docs/adr/0001-cli-interaction.md).
- Shared `cli/_shared.resolve_target_tab(context, selector)` extracted from `cli/_navigate._pick_tab` and reused by every `do <verb>` plus `navigate`.

## [0.1.0] — 2026-05-28

Initial tagged release. Captures the post-refactor stable surface.

### Changed (since last release)

- **`web-view navigate` and `web-view snap`** now treat `--port` as optional, mirroring `web-view stop`. When exactly one CDP Chrome instance is running, the command picks it automatically; with zero or 2+ instances it exits with the same structured error as `stop`, listing the candidate `--port` values. The port-resolution logic is now a single helper (`cli/_shared.resolve_single_port`) reused by all three subcommands.

### Added

- `web-view navigate --url <URL>` loads a URL in an already-running CDP Chrome. Picks the target tab via `--tab <index|substring>` (defaults to the first non-helper tab) or opens a fresh one with `--new-tab`. `--tab` and `--new-tab` are mutually exclusive.
- `web-view start --url <URL>` opens the given URL in the first tab right after Chrome becomes CDP-ready. Omitting the flag preserves the existing `about:blank` behaviour.
- `web-view list` now includes a `TABS` column with a per-tab tree of URLs and titles. Connection failure against a running instance shows `TABS: ?` instead of erroring out.
- `web-view snap` now prints the two output paths (PNG then ARIA YAML) as absolute paths on stdout, enabling shell composition (`web-view snap | head -1 | xargs open`).
- Test suite under `tests/` with full coverage of the new CLI behaviours.

### Changed

- **Library layout** — `web_view.cdp` is now a package split by responsibility: `_lifecycle`, `_connection`, `_navigation`, `_interaction`, `_files`, `_state`, `_snapshots`, `_console`, `_network`, plus a `_shared` module with helpers reused across them (locator + wait, localhost JSON probe, storage-kind guard). The public API is unchanged — `from web_view import cdp; cdp.click(...)` still works for every previous symbol.
- **CLI layout** — `web_view.cli` is now a package: one module per subcommand (`_start`, `_list`, `_stop`, `_navigate`, `_snap`) plus a `_shared` module for error printers and the running-instance guard. Each subcommand owns its own `register(subparsers)` and `EPILOG`.
- **`web-view -h`** follows the git / docker / gh pattern: short top-level listing (commands + library-mode hint, ~20 lines) with details delegated to `web-view <command> -h`. Each subcommand's `-h` carries its own examples, tab-selection cheatsheet (`navigate`), composability notes (`snap`), and `--port` behaviour (`stop`).
- `web-view stop` accepts no `--port` when exactly one CDP Chrome instance is running and stops it; with zero or multiple instances it errors out with explicit guidance.
- `web-view snap` makes the `slug` positional optional (defaults to `snap`) — `web-view snap` now writes `NN-snap.{png,aria.yaml}` using the next free index.
- **API renames** (positional callers unaffected; only kwarg callers need updates):
  - `cdp.goto(page, url=…)` → `cdp.goto(page, target_url=…)`
  - `cdp.open_tab(context, url=…)` → `cdp.open_tab(context, target_url=…)`
  - `cdp.set_cookie(context, …, url=…)` → `cdp.set_cookie(context, …, target_url=…)`
  - `cdp.screenshot(page, dest=…)` → `cdp.screenshot(page, destination=…)`
  - `cdp.aria_snapshot(page, dest=…)` → `cdp.aria_snapshot(page, destination=…)`
  - `cdp.capture_download(page, action, dest=…)` → `cdp.capture_download(page, action, destination=…)`
  - `cdp.dump_network(recorder, dest)` → `cdp.dump_network(recorder, destination)` (also: now returns the destination path, as the type annotation already claimed)
  - `NetworkEntry.url` → `NetworkEntry.request_url`

### Fixed

- `web-view snap` / `web-view stop` / `web-view navigate` against a port with no running CDP Chrome instance now produce a structured error message pointing at `web-view start` and `web-view list` instead of leaking the underlying Playwright traceback.
- `list_cdp_instances` is now split into platform-specific `_list_instances_unix` / `_list_instances_windows` helpers, dropping its previous over-the-limit cyclomatic complexity.
- `cdp` polling now uses `http.client.HTTPConnection` against an explicit `(host, port, path)` triple, replacing the previous `urllib.request.urlopen` call (which triggered linter warnings about unrestricted URL schemes despite always targeting localhost).
