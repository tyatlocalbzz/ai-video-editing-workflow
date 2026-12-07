"""Check a Premiere handoff note against its assignment and fresh package."""

import argparse
import re
from pathlib import Path

LEGACY_DIRECTIVE = re.compile(r"(?im)^[ \t]*Start in \*\*([^*\r\n]+)\*\*")
UNSET = re.compile(
    r"(?i)(?:\[[^\[\]]+\]|(?:tbd|tbc|pending|none|n/a|not set|unknown|to be agreed|same as before)[.!]?)"
)


def declarations(note, *labels):
    names = "|".join(re.escape(label) for label in labels)
    pattern = rf"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*(?:{names}):\*\*|(?:{names}):)[ \t]*([^\r\n]*)"
    return distinct_values(re.findall(pattern, note))


def distinct_values(values):
    return list(dict.fromkeys(value.strip() for value in values if value.strip()))


def concrete_value(value):
    return bool(value and not UNSET.fullmatch(value))


def read_declarations(note):
    return distinct_values(declarations(note, "Starting sequence") + LEGACY_DIRECTIVE.findall(note))


def package_issues(note, project, playback_checked):
    issues = []
    projects = declarations(note, "Project", "Project file")
    if projects != [project.name]:
        issues.append(f"Name only the assigned project {project.name!r}. Found {projects!r}.")
    if not project.is_file() or project.stat().st_size == 0:
        issues.append(f"Locate the editable project in the fresh extraction: {project}.")

    fields = (
        (("Return destination", "Return folder"), "Name one explicit return destination."),
        (("First review",), "Give the agreed first-review date or ask the editor to propose one at first open."),
    )
    for labels, instruction in fields:
        values = declarations(note, *labels)
        if len(values) != 1 or not concrete_value(values[0]):
            issues.append(f"{instruction} Found {values!r}.")

    if not playback_checked:
        issues.append("Verify the named sequence plays picture and dialogue from a fresh local extraction.")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("note", type=Path)
    parser.add_argument("--expected", required=True, help="Exact name from the assignment")
    parser.add_argument("--project", type=Path, help="Run the full check against the editable .prproj from the fresh extraction")
    parser.add_argument("--preparer-playback-checked", action="store_true",
                        help="Attest that you opened that extracted project and verified picture and dialogue in the named sequence")
    args = parser.parse_args()

    expected = args.expected.strip()
    if not concrete_value(expected):
        parser.error("--expected needs the resolved sequence name")
    if args.project and args.project.suffix.lower() != ".prproj":
        parser.error("--project needs the path to a .prproj file")
    if args.preparer_playback_checked and not args.project:
        parser.error("--preparer-playback-checked requires --project")

    try:
        note = args.note.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        parser.exit(2, f"Cannot read the handoff note. {error}\n")

    names = read_declarations(note)
    if not names or (len(names) == 1 and not concrete_value(names[0])):
        print(f"UNREADY: No starting sequence declared. Assignment expects {expected!r}.")
        return 1
    if len(names) > 1:
        print(f"UNREADY: Conflicting starting sequences {names!r}. Assignment expects {expected!r}.")
        return 1
    if names[0] != expected:
        print(f"UNREADY: Note starts in {names[0]!r}. Assignment expects {expected!r}.")
        return 1

    if args.project:
        try:
            issues = package_issues(note, args.project, args.preparer_playback_checked)
        except OSError as error:
            parser.exit(2, f"Cannot check the extracted project. {error}\n")
        if issues:
            for issue in issues:
                print(f"UNREADY: {issue}")
            return 1
        print(f"PACKAGE READY: {args.project.name!r} opens on {expected!r} per preparer check. Record editor playback separately.")
    else:
        print(f"MATCH: The handoff note names {expected!r}. Sequence-only check.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
