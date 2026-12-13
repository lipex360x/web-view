"""`web-view issue guide`: how to open an issue that a developer can implement alone."""

from __future__ import annotations

import argparse

from ._sections import CAPABILITY, DEFECT, KINDS, render_skeleton, render_table

GUIDE = """\
# How to open an issue about web-view

An issue is for a defect of `web-view` or for a capability that it does not have.
Open an issue only when the user asks for it or agrees with your suggestion. Without that,
tell the user what you found and offer the issue.

## 1. Before opening

- Compare the installed version with the latest release. When the installed version is
  older, read the changelog: the problem may be solved.

  ```bash
  web-view --version
  gh release view --repo lipex360x/web-view --json tagName --jq .tagName
  gh api repos/lipex360x/web-view/contents/CHANGELOG.md -H "Accept: application/vnd.github.raw"
  ```

- Read the `-h` text of the command, for example `web-view snap -h`, to separate a defect
  from a wrong use.
- Search the open and the closed issues. When one covers the problem, offer to add the new
  evidence there as a comment.

  ```bash
  gh issue list --repo lipex360x/web-view --state all --search "<words>"
  ```

## 2. Collect the evidence

Repeat the problem on a separate Chrome, with its own port and its own `--user-data-dir`,
and with no other `web-view` command connected to it. Use a minimal page:
`https://example.com`, a `data:` page or a small local file. Port 9555 is an example: take
a free one. Without `--headless`, the same command starts a visible Chrome.

```bash
web-view start --port 9555 --user-data-dir /tmp/web-view-issue --headless --url https://example.com
web-view issue facts --port 9555
```

Record:

- the `web-view` version, the Chrome version, the operating system, and visible or headless:
  `web-view issue facts` prints them, ready to paste in `Observed`
- the exact command, its output and its exit status (`echo $?` right after the command)
- the date

Then stop only the Chrome started for this check, with its port:

```bash
web-view stop --port 9555
```

## 3. Write the issue

Write it in English. The issue is the only specification the developer gets. It says *what*
and *why*. The `AGENTS.md` file of the repository says *how to work*. So an issue has
no branch name, no list of source files to change, no test-first steps and
no implementation plan. A suspected cause in the code goes in `Hypothesis`.

The title says the result or the symptom, without a type prefix such as `fix:`.

Each section is a level-2 heading (`## Motivation`), in this order. `yes` is required, `no`
is not used for that type, and an optional section with no content is left out.

{table}

To start from an empty body, run the command of your type:

```bash
web-view issue guide --skeleton defect > body.md
web-view issue guide --skeleton capability > body.md
```

### Rules for the content

- Exact values, not adjectives: "fails within 2 seconds with exit status 1", not
  "fails fast".
- Measured facts and guesses are in separate sections. A fact that was checked has its
  date, so the developer does not repeat the research.
- When a rule has edge cases, the issue gives each case and its result.
- `Decisions` has no open questions. Ask the user about a choice that belongs to the user
  before you open the issue. Without an answer, take the simplest option and say that
  another choice is a new issue. Only when there are several real designs, and the choice
  changes the commands or the library, list them and use the label `needs-design`.
- Each `Done when` item can become a test, with the command and the expected value. At
  least one item says what must not happen, such as a refused value or a file that is not
  written. The last item is always the review of the skill, the version, the README and the
  relevant `-h` text.
- One issue is one pull request. Two parts that can be merged alone are two issues, linked
  in `Depends on` when the order matters.
- When the work needs something that only the user has, such as an account or a login, say
  so, and give a local page that shows the same problem when that is possible.

## 4. Check before opening

- Read the text as a developer who did not see the conversation. Each step, value and
  decision that this person would have to ask about goes in the issue.
- Privacy. The repository is public. The issue has no name of a project, client or
  employer, no private URL, account or page data, no screenshot of a private page, and no
  path of the machine.
- Check the form, with the type of your issue. Correct each line it prints, until the exit
  status is 0:

  ```bash
  web-view issue check body.md --type defect
  web-view issue check body.md --type capability
  ```

## 5. Open it

```bash
gh issue create --repo lipex360x/web-view --title "<title>" --body-file <file> --label <label>
```

The label is `bug` for a defect, `enhancement` for a new capability, `documentation` for a
text, or `needs-design` for an issue with several real designs. For two labels, repeat
`--label`.

Then give the user the number and the link of the issue. When `gh` is missing or
not signed in, give the user the title and the body, ready to paste.

## Skeleton: defect

Replace each `TODO`, and remove the optional sections with no content.

```markdown
{defect}
```

## Skeleton: new capability

Replace each `TODO`, and remove the optional sections with no content.

```markdown
{capability}
```"""


def handle(arguments: argparse.Namespace) -> int:
    if arguments.skeleton:
        print(render_skeleton(arguments.skeleton))
        return 0
    print(
        GUIDE.format(
            table=render_table(),
            defect=render_skeleton(DEFECT),
            capability=render_skeleton(CAPABILITY),
        )
    )
    return 0


EPILOG = """\
Examples:
  web-view issue guide                                # the instructions
  web-view issue guide --skeleton defect > body.md
  web-view issue guide --skeleton capability > body.md

Read the guide before you open an issue about web-view. It covers the search
for an existing issue, the evidence, the sections, the rules for the content,
privacy and the `gh` command that opens the issue.
The command needs no Chrome and uses no network.
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "guide",
        help="print how to write and open an issue",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--skeleton",
        choices=KINDS,
        default=None,
        help="print only the empty body of this type, ready to redirect to a file",
    )
    parser.set_defaults(func=handle)
