"""The carried ORFS patches follow ORFS's Tcl contract (TclContract.md).

A variable a patch adds is declared in variables.yaml with a default and
read as plain $::env(NAME): no env_var_equals, env_var_exists_and_non_empty,
env_var_or_empty or `info exists ::env(...)` guard. A guard stands in for
the missing default, so a variable a typo or a lost export never set
reads as off, silently; with a default, a missing variable fails at the
line that reads it.

Checks the lines each patch adds, in its .tcl files and its
variables.yaml entries, so a patch ORFS itself carries guards in is not
this test's business.
"""

import os
import re
import sys
import unittest

# A guard a patch keeps, and why; each one is a follow-up, not a pattern.
KEPT_GUARDS = {
    # SYNTH_POST_HIERARCHY_SCRIPTS is not in variables.yaml: its callers
    # (test/xs_clockgate, the XiangShan and VeeR flows, tools/carve) pass
    # it as user_arguments, which orfs_flow refuses for a variable ORFS
    # declares. Declaring it, with its empty default, needs them moved to
    # arguments= first.
    "0068-orfs-synth-techmap-hook.patch": "SYNTH_POST_HIERARCHY_SCRIPTS",
}

GUARD = re.compile(
    r"env_var_equals|env_var_exists_and_non_empty|env_var_or_empty"
    r"|info\s+exists\s+:*env\("
)


def added_lines(patch_text):
    """{path: [added line, ...]} of a unified diff."""
    files = {}
    path = None
    for line in patch_text.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            if path.startswith("b/"):
                path = path[2:]
            files.setdefault(path, [])
        elif path and line.startswith("+") and not line.startswith("+++"):
            files[path].append(line[1:])
    return files


def yaml_entries_without_default(lines):
    """Top-level variables.yaml entries among added lines that set no default."""
    entries = {}
    current = None
    for line in lines:
        m = re.match(r"^([A-Z][A-Z0-9_]*):\s*$", line)
        if m:
            current = m.group(1)
            entries[current] = False
        elif current and re.match(r"^  default:", line):
            entries[current] = True
    return sorted(name for name, has in entries.items() if not has)


class OrfsPatchesTclContractTest(unittest.TestCase):
    def setUp(self):
        self.patches = sys.argv[1:] or os.environ["ORFS_PATCHES"].split()
        self.assertTrue(self.patches, "no patches given")

    def test_no_env_guards(self):
        found = []
        for patch in self.patches:
            with open(patch) as f:
                files = added_lines(f.read())
            for path, lines in files.items():
                if not path.endswith(".tcl"):
                    continue
                for line in lines:
                    kept = KEPT_GUARDS.get(os.path.basename(patch))
                    if GUARD.search(line) and not (kept and kept in line):
                        found.append(
                            f"{os.path.basename(patch)}: {path}: {line.strip()}"
                        )
        self.assertEqual(found, [], "env guards in added Tcl:\n" + "\n".join(found))

    def test_variables_read_plainly_have_defaults(self):
        # A variable a patch declares and its Tcl reads as $::env(NAME)
        # has a default, or the read fails on every flow that does not
        # set it. (One passed on through ORFS's append_env_var, which
        # leaves an unset flag out, is not read plainly.)
        found = []
        for patch in self.patches:
            with open(patch) as f:
                files = added_lines(f.read())
            read = set()
            for path, lines in files.items():
                if path.endswith(".tcl"):
                    for line in lines:
                        read.update(re.findall(r"\$::env\(([A-Z][A-Z0-9_]*)\)", line))
            for path, lines in files.items():
                if path.endswith("variables.yaml"):
                    for name in yaml_entries_without_default(lines):
                        if name in read:
                            found.append(f"{os.path.basename(patch)}: {name}")
        self.assertEqual(
            found, [], "variables read without a default:\n" + "\n".join(found)
        )


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
