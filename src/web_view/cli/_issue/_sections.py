"""The sections of an issue: the only source for the guide, the skeletons and the check."""

from __future__ import annotations

from dataclasses import dataclass

DEFECT = "defect"
CAPABILITY = "capability"
KINDS = (DEFECT, CAPABILITY)

REQUIRED = "yes"
OPTIONAL = "optional"
UNUSED = "no"

DONE_WHEN = "Done when"


@dataclass(frozen=True)
class Section:
    """One row of the table. `defect` and `capability` say when the type uses it."""

    title: str
    defect: str
    capability: str
    content: str
    sample: str

    def need(self, kind: str) -> str:
        return self.defect if kind == DEFECT else self.capability


SECTIONS = (
    Section(
        "Motivation",
        REQUIRED,
        REQUIRED,
        "One short paragraph: the task that was blocked or slow, and why it matters",
        "TODO: one short paragraph with the task that was blocked or slow, and why it matters.",
    ),
    Section(
        "Observed",
        REQUIRED,
        OPTIONAL,
        "Versions, system, commands and measured values, with the date. A table when there are "
        "several. For a new capability: what the tool does today",
        "TODO: the lines of `web-view issue facts`, the date, the exact commands, the output and "
        "the exit status.",
    ),
    Section(
        "Reproduction",
        REQUIRED,
        UNUSED,
        "Numbered steps that start from a new Chrome, then the expected result",
        "1. TODO: the command that starts a new Chrome.\n"
        "2. TODO: the next command, and what it prints.\n\n"
        "Expected: TODO.",
    ),
    Section(
        "Example",
        UNUSED,
        "when it adds a command or an option",
        "The command wanted and its exact output",
        "TODO: the command wanted and its exact output, in a code block.",
    ),
    Section(
        "Scope",
        OPTIONAL,
        REQUIRED,
        "Behavior, limits, defaults and error cases, with exact values",
        "- TODO: one behavior, limit, default or error case, with exact values.",
    ),
    Section(
        "Hypothesis",
        OPTIONAL,
        OPTIONAL,
        "A suspected cause, marked as not confirmed",
        "Not confirmed: TODO.",
    ),
    Section(
        "Decisions",
        REQUIRED,
        REQUIRED,
        "Choices already made, with the rejected option and the reason in one line",
        "- TODO: the choice. Rejected: the other option, because of the reason.",
    ),
    Section(
        "Cases",
        OPTIONAL,
        OPTIONAL,
        "A table of inputs and the expected result of each one",
        "| Input | Expected result |\n| --- | --- |\n| TODO | TODO |",
    ),
    Section(
        "Workaround used",
        OPTIONAL,
        OPTIONAL,
        "What was done instead",
        "TODO: what was done instead.",
    ),
    Section(
        DONE_WHEN,
        REQUIRED,
        REQUIRED,
        "Checkboxes that pass or fail",
        "- [ ] TODO: a command and the expected value.\n"
        "- [ ] TODO: what must not happen.\n"
        "- [ ] The skill, the version, the README and the relevant `-h` text are reviewed for "
        "this change.",
    ),
    Section(
        "Out of scope",
        OPTIONAL,
        REQUIRED,
        "What is left out, with the number of the issue that covers it",
        "- TODO: what is left out, with the number of the issue that covers it.",
    ),
    Section(
        "Depends on",
        REQUIRED,
        REQUIRED,
        'Issue numbers, or "Nothing"',
        "Nothing.",
    ),
)


def sections_of(kind: str) -> tuple[Section, ...]:
    """The sections that the type uses, required or not, in the order of the table."""
    return tuple(section for section in SECTIONS if section.need(kind) != UNUSED)


def render_table() -> str:
    rows = ["| Section | Defect | New capability | Content |", "|---|---|---|---|"]
    rows += [
        f"| {section.title} | {section.defect} | {section.capability} | {section.content} |"
        for section in SECTIONS
    ]
    return "\n".join(rows)


def render_skeleton(kind: str) -> str:
    return "\n\n".join(f"## {section.title}\n\n{section.sample}" for section in sections_of(kind))
