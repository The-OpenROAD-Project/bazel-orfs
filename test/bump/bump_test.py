#!/usr/bin/env python3
"""Unit tests for bump.py."""

import base64
import os
import re
import shutil
import sys
import tempfile
import unittest

# Add repo root to path so we can import bump_impl as bump
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import bump_impl as bump

# Mock values matching the original bash tests
BAZEL_ORFS_COMMIT = "new_bazel_orfs_aaa111"
OPENROAD_COMMIT = "new_openroad_bbb222"
ORFS_COMMIT = "new_orfs_ccc333"
YOSYS_TOOLS_COMMIT = "new_yosys_ddd444"
UPSTREAM_HEAD_COMMIT = "upstream_head_fff666"
MOCK_INTEGRITY = "sha256-MOCKMOCKMOCKMOCKMOCKMOCKMOCKMOCKMOCKMOCKMOCK="

# OpenROAD submodule mocks: SHAs and sha256 hex digests for the two
# submodules the openroad archive_override patch_cmds vendor in
# (src/sta=OpenSTA, third-party/abc=abc, third-party/slang-elab=yosys-slang).
# Real bumps fetch these from GitHub; tests substitute these constants via
# the injection points.
OPENROAD_SUBMODULE_SHAS = {
    "src/sta": "new_opensta_sha_aaaa",
    "third-party/abc": "new_abc_sha_bbbb",
    "third-party/slang-elab": "new_slang_elab_sha_cccc",
}
MOCK_SUB_SHA256_HEX = "deadbeef" * 8  # 64-char hex matches sha256sum -c shape

# ORFS pins tools/yosys to a 0.64-dev commit; BCR has up to 0.63.
MOCK_ORFS_YOSYS_VERSION = (0, 64)
MOCK_BCR_YOSYS_VERSIONS = [
    "0.57",
    "0.57.bcr.3",
    "0.62",
    "0.62.bcr.2",
    "0.63",
]
EXPECTED_YOSYS_BCR_VERSION = "0.63"

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def mock_fetch_commit(repo, branch):
    if "bazel-orfs" in repo:
        return BAZEL_ORFS_COMMIT
    if "OpenROAD-flow-scripts" in repo:
        return ORFS_COMMIT
    # --head=openroad resolves to the tool's upstream HEAD.
    return UPSTREAM_HEAD_COMMIT


def mock_fetch_orfs_tool_sha(_orfs_commit, tool):
    return {
        "yosys": YOSYS_TOOLS_COMMIT,
        "OpenROAD": OPENROAD_COMMIT,
    }[tool]


def mock_fetch_yosys_makefile_version(_sha):
    return MOCK_ORFS_YOSYS_VERSION


def mock_fetch_bcr_versions(_module_name):
    return list(MOCK_BCR_YOSYS_VERSIONS)


def mock_fetch_integrity(_url):
    return MOCK_INTEGRITY


def mock_fetch_sha256_hex(_url):
    return MOCK_SUB_SHA256_HEX


def mock_fetch_submodule_sha(_parent_repo, _parent_commit, path):
    return OPENROAD_SUBMODULE_SHAS.get(path)


# --- Fake ORFS tree for the ORFS_PATCHES pairing check -------------------
#
# The pairing check reads every ORFS file that ORFS_PATCHES touches at the
# target commit and looks for each hunk's pre-image. The tree it reads is
# synthesized from the patches themselves rather than vendored from ORFS:
# a patched path gets a file holding that patch's pre-image lines, so every
# hunk finds its context by construction. The fixture therefore follows
# whatever ORFS_PATCHES lists instead of going stale at the next ORFS bump,
# and the check still runs against the real carried patches -- a patch that
# stops parsing, or is named but missing, fails these tests.
#
# Files a patch creates are deliberately left out: the check requires those
# to be absent.

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def carried_orfs_patches():
    """{patch path: text} for every patch ORFS_PATCHES names in this repo."""
    source = bump.read_local_text(REPO_ROOT, bump.ORFS_SOURCE_BZL)
    assert source is not None, "no orfs_source.bzl at the repo root"
    paths = bump.parse_orfs_patch_labels(source)
    assert paths, "ORFS_PATCHES parsed as empty"
    patches = {}
    for path in paths:
        text = bump.read_local_text(REPO_ROOT, path)
        assert text is not None, f"{path} is named in ORFS_PATCHES but absent"
        patches[path] = text
    return patches


def created_paths(patch_texts):
    """Files some carried patch creates; the tree must not hold them."""
    return {
        path
        for text in patch_texts.values()
        for path, creates, _hunks in bump.parse_unified_diff(text)
        if creates
    }


def fake_orfs_tree(patch_texts):
    """{ORFS path: text} that every patch in ``patch_texts`` applies to.

    A file one patch creates is left out even when a later patch edits it:
    its content comes from applying the creating patch, which is what the
    pairing check does, and synthesizing it here would make the creation
    look like a collision.
    """
    created = created_paths(patch_texts)
    tree = {}
    for text in patch_texts.values():
        for path, creates, hunks in bump.parse_unified_diff(text):
            if creates or path in created:
                continue
            lines = tree.setdefault(path, [])
            for _header, pre, _post in hunks:
                lines.extend(pre)
    return {path: "\n".join(lines) + "\n" for path, lines in tree.items()}


CARRIED_ORFS_PATCHES = carried_orfs_patches()
FAKE_ORFS_TREE = fake_orfs_tree(CARRIED_ORFS_PATCHES)


# The OpenROAD the pinned bazel-orfs's own archive_override names, distinct
# from ORFS's tools/OpenROAD (OPENROAD_COMMIT) and OpenROAD's HEAD.
PINNED_OPENROAD_COMMIT = "pinned_openroad_eee555"
PINNED_OPENROAD_INTEGRITY = "sha256-PINNEDPINNEDPINNEDPINNEDPINNEDPINNEDPINNEDP="
PINNED_SUBMODULES = {
    "src/sta": ("The-OpenROAD-Project/OpenSTA", "pinned_opensta_sha"),
    "third-party/slang-elab": ("povik/yosys-slang", "pinned_slang_elab_sha"),
}
PINNED_SUB_SHA256_HEX = "feedface" * 8

# The ORFS the pinned bazel-orfs's own orfs.source() names, distinct from
# ORFS's master HEAD (ORFS_COMMIT).
PINNED_ORFS_COMMIT = "0123456789abcdef0123456789abcdef01234567"
PINNED_ORFS_SHA256_HEX = "11" * 32
PINNED_ORFS_INTEGRITY = (
    "sha256-" + base64.b64encode(bytes.fromhex(PINNED_ORFS_SHA256_HEX)).decode()
)
PINNED_ORFS_SOURCE_TAG = (
    "orfs.source(\n"
    f'    commit = "{PINNED_ORFS_COMMIT}",\n'
    f'    integrity = "{PINNED_ORFS_INTEGRITY}",\n'
    ")\n"
)


def _pinned_submodule_cmd(path):
    repo, sha = PINNED_SUBMODULES[path]
    stage = f".openroad-submodule-{path.replace('/', '-')}-{sha}.tar.gz"
    return (
        f"curl -sSfL --retry 5 --retry-all-errors --retry-delay 5 -o {stage} "
        f"https://github.com/{repo}/archive/{sha}.tar.gz && "
        f"echo '{PINNED_SUB_SHA256_HEX}  {stage}' | sha256sum -c - && "
        f"tar xzf {stage} --strip-components=1 -C {path} && rm {stage}"
    )


# The pinned bazel-orfs's MODULE.bazel as the bump reads it: one that applies
# no patch to a shared dependency, so a consumer's lists stay as they are,
# and pins OpenROAD where its patches are tested.
FAKE_BAZEL_ORFS_MODULE = (
    'module(name = "bazel-orfs")\n'
    'bazel_dep(name = "openroad")\n'
    "archive_override(\n"
    '    module_name = "openroad",\n'
    f'    integrity = "{PINNED_OPENROAD_INTEGRITY}",\n'
    "    patch_cmds = [\n"
    + "".join(f'        "{_pinned_submodule_cmd(p)}",\n' for p in PINNED_SUBMODULES)
    + "    ],\n"
    f'    strip_prefix = "OpenROAD-{PINNED_OPENROAD_COMMIT}",\n'
    '    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD/archive/'
    f'{PINNED_OPENROAD_COMMIT}.tar.gz"],\n'
    ")\n" + PINNED_ORFS_SOURCE_TAG
)


def mock_fetch_raw_text(repo, _ref, path):
    """Raw file reads, served locally.

    bazel-orfs files come from this checkout -- the real orfs_source.bzl and
    the real patches -- and ORFS files from the synthesized tree. Any other
    repo is a network access these mocks do not cover, and raising here is
    how a new one gets noticed before CI reaches for GitHub.
    """
    if repo == bump.BAZEL_ORFS_REPO:
        if path == "MODULE.bazel":
            return FAKE_BAZEL_ORFS_MODULE
        return bump.read_local_text(REPO_ROOT, path)
    if repo == bump.ORFS_REPO:
        return FAKE_ORFS_TREE.get(path)
    raise AssertionError(f"unmocked raw fetch: {repo}/{path}")


def setUpModule():
    """Make the temp dir the fixtures land in look like a bazel-orfs checkout.

    For a bazel-orfs project the pairing check reads orfs_source.bzl and the
    patches it names from the directory holding MODULE.bazel, not over the
    network. Every fixture here is copied to tempfile.gettempdir(), so the
    real files are copied in beside them.
    """
    tmp = tempfile.gettempdir()
    shutil.copyfile(
        os.path.join(REPO_ROOT, bump.ORFS_SOURCE_BZL),
        os.path.join(tmp, bump.ORFS_SOURCE_BZL),
    )
    for path in CARRIED_ORFS_PATCHES:
        dest = os.path.join(tmp, path)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(os.path.join(REPO_ROOT, path), dest)


def apply_bump(
    fixture_name,
    workspace_dir=None,
    head_tools=None,
    openroad_source=None,
    orfs_source=None,
    fetch_integrity_fn=mock_fetch_integrity,
    fetch_sha256_hex_fn=mock_fetch_sha256_hex,
):
    """Copy a fixture, run bump on it, return the result content."""
    src = os.path.join(FIXTURES_DIR, fixture_name)
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".MODULE.bazel", delete=False)
    tmp.close()
    shutil.copyfile(src, tmp.name)

    bump.bump(
        tmp.name,
        fetch_commit_fn=mock_fetch_commit,
        fetch_integrity_fn=fetch_integrity_fn,
        fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
        fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
        fetch_bcr_versions_fn=mock_fetch_bcr_versions,
        fetch_sha256_hex_fn=fetch_sha256_hex_fn,
        fetch_submodule_sha_fn=mock_fetch_submodule_sha,
        workspace_dir=workspace_dir,
        head_tools=head_tools,
        fetch_raw_text_fn=mock_fetch_raw_text,
        openroad_source=openroad_source,
        orfs_source=orfs_source,
    )

    with open(tmp.name) as f:
        content = f.read()
    os.unlink(tmp.name)
    return content


class TestOrfsPatchPairingThroughBump(unittest.TestCase):
    """The pairing check reached through a real bump.

    bump_impl_test covers the checker itself on synthetic diffs. What is
    covered here is the wiring plus the real carried set: the patches
    ORFS_PATCHES names today, parsed for real, against an ORFS tree that
    either fits them or does not.
    """

    def test_the_synthesized_tree_holds_every_patched_path(self):
        """Guards against a vacuous fixture.

        If parse_unified_diff stopped finding files, the tree would come out
        empty, every patch would report a missing file, and the pairing check
        would be doing nothing while the rest of this suite still passed.
        """
        self.assertTrue(CARRIED_ORFS_PATCHES, "no carried ORFS patches found")
        created = created_paths(CARRIED_ORFS_PATCHES)
        for text in CARRIED_ORFS_PATCHES.values():
            for path, creates, _hunks in bump.parse_unified_diff(text):
                if not creates and path not in created:
                    self.assertIn(path, FAKE_ORFS_TREE)

    def test_carried_patches_fit_the_synthesized_tree(self):
        problems = bump.check_orfs_patches(
            lambda path: bump.read_local_text(REPO_ROOT, path),
            FAKE_ORFS_TREE.get,
        )
        self.assertEqual(problems, [])

    def test_a_drifted_orfs_tree_makes_the_bump_refuse(self):
        """The failure this check exists for: ORFS moved out from under a patch."""
        victim = sorted(FAKE_ORFS_TREE)[0]
        drifted = dict(FAKE_ORFS_TREE, **{victim: "not what the patch expects\n"})

        def drifted_raw_text(repo, ref, path):
            if repo == bump.ORFS_REPO:
                return drifted.get(path)
            return mock_fetch_raw_text(repo, ref, path)

        src = os.path.join(FIXTURES_DIR, "downstream.MODULE.bazel")
        tmp = tempfile.NamedTemporaryFile(suffix=".MODULE.bazel", delete=False)
        tmp.close()
        shutil.copyfile(src, tmp.name)
        try:
            with open(tmp.name) as f:
                before = f.read()
            with self.assertRaises(bump.BumpError) as cm:
                bump.bump(
                    tmp.name,
                    fetch_commit_fn=mock_fetch_commit,
                    fetch_integrity_fn=mock_fetch_integrity,
                    fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                    fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                    fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                    fetch_sha256_hex_fn=mock_fetch_sha256_hex,
                    fetch_submodule_sha_fn=mock_fetch_submodule_sha,
                    fetch_raw_text_fn=drifted_raw_text,
                    orfs_source="head",
                )
            message = str(cm.exception)
            self.assertIn(victim, message)
            self.assertIn(ORFS_COMMIT[:12], message)
            self.assertRegex(message, r"patches/\d+-orfs-")
            # A refusal writes nothing: MODULE.bazel is read once and
            # written once at the end.
            with open(tmp.name) as f:
                self.assertEqual(f.read(), before)
        finally:
            os.unlink(tmp.name)

    def test_a_refused_bump_leaves_the_consumer_tree_untouched(self):
        """The pairing check refuses after the patches are staged.

        The consumer's bazel-orfs-patches/ holds a patch the pin drops and an
        older copy of one it keeps; both, and MODULE.bazel, must survive the
        refusal byte for byte, or the next bazel command sees a half bump.
        """
        module = """
bazel_dep(name = "openroad")
archive_override(
    module_name = "openroad",
    patches = ["//patches:0182-openroad-new-at-the-pin.patch"],
    strip_prefix = "OpenROAD-pinned_openroad_eee555",
    urls = ["https://example.invalid/openroad.tar.gz"],
)
"""
        victim = sorted(FAKE_ORFS_TREE)[0]
        drifted = dict(FAKE_ORFS_TREE, **{victim: "not what the patch expects\n"})

        def raw_text(repo, ref, path):
            if repo == bump.BAZEL_ORFS_REPO:
                if path == "MODULE.bazel":
                    return module
                if path == "patches/0182-openroad-new-at-the-pin.patch":
                    return "--- a/new\n"
            if repo == bump.ORFS_REPO:
                return drifted.get(path)
            return mock_fetch_raw_text(repo, ref, path)

        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws)
        shutil.copyfile(
            os.path.join(FIXTURES_DIR, "downstream.MODULE.bazel"),
            os.path.join(ws, "MODULE.bazel"),
        )
        dst = os.path.join(ws, bump.BAZEL_ORFS_PATCHES_DIR)
        os.makedirs(dst)
        for name, text in (
            ("0182-openroad-new-at-the-pin.patch", "--- a/old\n"),
            ("0050-orfs-dropped-at-the-pin.patch", "--- a/dropped\n"),
        ):
            with open(os.path.join(dst, name), "w") as fh:
                fh.write(text)

        def snapshot():
            files = {"MODULE.bazel": os.path.join(ws, "MODULE.bazel")}
            for name in os.listdir(dst):
                files[name] = os.path.join(dst, name)
            out = {}
            for name, path in files.items():
                with open(path, "rb") as fh:
                    out[name] = fh.read()
            return out

        before = snapshot()
        with self.assertRaisesRegex(bump.BumpError, re.escape(victim)):
            bump.bump(
                os.path.join(ws, "MODULE.bazel"),
                fetch_commit_fn=mock_fetch_commit,
                fetch_integrity_fn=mock_fetch_integrity,
                fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                fetch_sha256_hex_fn=mock_fetch_sha256_hex,
                fetch_submodule_sha_fn=mock_fetch_submodule_sha,
                fetch_raw_text_fn=raw_text,
                workspace_dir=ws,
                orfs_source="head",
            )
        self.assertEqual(snapshot(), before)


class TestBazelOrfsProject(unittest.TestCase):
    """Test 1: bazel-orfs project (self)."""

    def setUp(self):
        self.content = apply_bump("self.MODULE.bazel")

    def test_openroad_commit_updated(self):
        self.assertIn(OPENROAD_COMMIT, self.content)

    def test_orfs_commit_updated(self):
        self.assertIn(ORFS_COMMIT, self.content)

    def test_old_orfs_commit_replaced(self):
        self.assertNotIn("old_orfs_commit", self.content)

    def test_bazel_orfs_commit_not_updated(self):
        self.assertNotIn(
            BAZEL_ORFS_COMMIT,
            self.content,
            "bazel-orfs should not update its own commit",
        )


class TestOpenroadProject(unittest.TestCase):
    """Test 2: OpenROAD project (uses variable-reference commit pattern)."""

    def setUp(self):
        self.content = apply_bump("openroad.MODULE.bazel")

    def test_bazel_orfs_commit_variable_updated(self):
        self.assertIn(f'BAZEL_ORFS_COMMIT = "{BAZEL_ORFS_COMMIT}"', self.content)

    def test_old_commit_removed(self):
        self.assertNotIn("old_bazel_orfs_commit", self.content)

    def test_variable_reference_preserved(self):
        """git_override blocks should still use the variable, not inline the value."""
        self.assertIn("commit = BAZEL_ORFS_COMMIT,", self.content)

    def test_openroad_commit_not_updated(self):
        self.assertNotIn(
            OPENROAD_COMMIT, self.content, "OpenROAD should not update its own commit"
        )

    def test_openroad_label_preserved(self):
        self.assertIn('openroad = "//:openroad"', self.content)

    def test_orfs_commit_variable_updated(self):
        self.assertIn(f'ORFS_COMMIT = "{PINNED_ORFS_COMMIT}"', self.content)
        self.assertNotIn('ORFS_COMMIT = "old_orfs_commit"', self.content)

    def test_orfs_variable_not_clobbering_bazel_orfs_variable(self):
        # ``BAZEL_ORFS_COMMIT = "`` contains ``ORFS_COMMIT = "`` as a
        # substring; an unanchored assignment rewrite would overwrite the
        # just-bumped bazel-orfs pin with the ORFS sha.
        self.assertNotIn(f'BAZEL_ORFS_COMMIT = "{PINNED_ORFS_COMMIT}"', self.content)

    def test_orfs_concatenation_preserved(self):
        """The commit stays in the variable; the concatenated fields keep it."""
        self.assertIn(
            'strip_prefix = "OpenROAD-flow-scripts-" + ORFS_COMMIT', self.content
        )
        self.assertIn('+ ORFS_COMMIT + ".tar.gz"', self.content)

    def test_orfs_sha256_updated(self):
        self.assertIn(f'sha256 = "{PINNED_ORFS_SHA256_HEX}"', self.content)
        self.assertNotIn("oldsolds", self.content)

    def test_yosys_bumped_with_dev_dependency_preserved(self):
        self.assertIn(
            f'bazel_dep(name = "yosys", version = "{EXPECTED_YOSYS_BCR_VERSION}", '
            "dev_dependency = True)",
            self.content,
        )

    def test_qt_bazel_commit_updated(self):
        self.assertNotIn("old_qt_commit", self.content)


class TestDetectProject(unittest.TestCase):
    def test_bazel_orfs(self):
        content = 'module(\n    name = "bazel-orfs",\n)'
        self.assertEqual(bump.detect_project(content), "bazel-orfs")

    def test_openroad(self):
        content = 'module(\n    name = "openroad",\n)'
        self.assertEqual(bump.detect_project(content), "openroad")

    def test_downstream(self):
        content = 'module(\n    name = "my-chip",\n)'
        self.assertEqual(bump.detect_project(content), "downstream")

    def test_no_module(self):
        self.assertEqual(bump.detect_project("# empty"), "downstream")

    def test_module_with_version(self):
        content = 'module(\n    name = "bazel-orfs",\n    version = "1.0",\n)'
        self.assertEqual(bump.detect_project(content), "bazel-orfs")

    def test_module_single_line(self):
        content = 'module(name = "openroad")'
        self.assertEqual(bump.detect_project(content), "openroad")


class TestUpdateGitOverride(unittest.TestCase):
    def test_updates_matching_block(self):
        content = (
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            '    commit = "old_commit",\n'
            '    remote = "https://...",\n'
            ")"
        )
        result = bump.update_git_override_commit(content, "bazel-orfs", "new_commit")
        self.assertIn('commit = "new_commit"', result)

    def test_does_not_update_other_block(self):
        content = (
            "git_override(\n"
            '    module_name = "other",\n'
            '    commit = "keep_this",\n'
            ")"
        )
        result = bump.update_git_override_commit(content, "bazel-orfs", "new_commit")
        self.assertIn('commit = "keep_this"', result)

    def test_updates_commented_block(self):
        content = (
            "# git_override(\n"
            '#     module_name = "openroad",\n'
            '#     commit = "old_commit",\n'
            "# )"
        )
        result = bump.update_git_override_commit(content, "openroad", "new_commit")
        self.assertIn('commit = "new_commit"', result)

    def test_multiple_blocks_only_target_updated(self):
        content = (
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            '    commit = "aaa",\n'
            ")\n"
            "git_override(\n"
            '    module_name = "bazel-orfs-verilog",\n'
            '    commit = "bbb",\n'
            '    strip_prefix = "verilog",\n'
            ")\n"
        )
        result = bump.update_git_override_commit(content, "bazel-orfs-verilog", "new")
        self.assertIn('commit = "aaa"', result)
        self.assertIn('commit = "new"', result)
        self.assertIn('strip_prefix = "verilog"', result)

    def test_variable_reference_updates_assignment(self):
        content = (
            'MY_COMMIT = "old_commit"\n'
            "\n"
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            "    commit = MY_COMMIT,\n"
            '    remote = "https://...",\n'
            ")"
        )
        result = bump.update_git_override_commit(content, "bazel-orfs", "new_commit")
        self.assertIn('MY_COMMIT = "new_commit"', result)
        self.assertIn("commit = MY_COMMIT,", result)

    def test_variable_reference_shared_by_multiple_blocks(self):
        content = (
            'SHARED = "old"\n'
            "\n"
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            "    commit = SHARED,\n"
            ")\n"
            "git_override(\n"
            '    module_name = "bazel-orfs-verilog",\n'
            "    commit = SHARED,\n"
            '    strip_prefix = "verilog",\n'
            ")"
        )
        result = bump.update_git_override_commit(content, "bazel-orfs", "new")
        self.assertIn('SHARED = "new"', result)
        # Second block still uses the variable (updated via separate call or shared var)
        self.assertIn("commit = SHARED,", result)

    def test_variable_reference_does_not_touch_other_module(self):
        content = (
            'A_COMMIT = "aaa"\n'
            'B_COMMIT = "bbb"\n'
            "\n"
            "git_override(\n"
            '    module_name = "mod-a",\n'
            "    commit = A_COMMIT,\n"
            ")\n"
            "git_override(\n"
            '    module_name = "mod-b",\n'
            "    commit = B_COMMIT,\n"
            ")"
        )
        result = bump.update_git_override_commit(content, "mod-a", "new")
        self.assertIn('A_COMMIT = "new"', result)
        self.assertIn('B_COMMIT = "bbb"', result)

    def test_no_matching_block_is_noop(self):
        content = (
            "git_override(\n"
            '    module_name = "other",\n'
            '    commit = "keep",\n'
            ")"
        )
        result = bump.update_git_override_commit(content, "bazel-orfs", "new")
        self.assertEqual(result, content)

    def test_preserves_other_fields_in_block(self):
        content = (
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            '    commit = "old",\n'
            "    init_submodules = True,\n"
            '    remote = "https://github.com/...",\n'
            ")"
        )
        result = bump.update_git_override_commit(content, "bazel-orfs", "new")
        self.assertIn("init_submodules = True", result)
        self.assertIn("remote =", result)


class TestBazelOrfsSkipsSelfCommit(unittest.TestCase):
    """bazel-orfs project must not update its own git_override commit."""

    def setUp(self):
        self.content = apply_bump("self.MODULE.bazel")

    def test_orfs_commit_updated(self):
        self.assertIn(
            ORFS_COMMIT, self.content, "ORFS commit should be updated for bazel-orfs"
        )


class TestOpenroadSkipsSelfCommit(unittest.TestCase):
    """OpenROAD project must not update its own commit."""

    def setUp(self):
        self.content = apply_bump("openroad.MODULE.bazel")

    def test_does_not_self_update(self):
        self.assertNotIn(
            OPENROAD_COMMIT, self.content, "OpenROAD must not bump its own commit"
        )

    def test_updates_bazel_orfs(self):
        self.assertIn(f'BAZEL_ORFS_COMMIT = "{BAZEL_ORFS_COMMIT}"', self.content)


class TestOpenroadDoubleBumpIdempotent(unittest.TestCase):
    """Two bumps in a row on the OpenROAD shape must produce identical output.

    Also regression-covers the yosys already-pinned check: the second run
    rewrites ``version = "0.63"`` to itself, and with the trailing
    ``dev_dependency = True`` the old exact-string fallback raised a
    spurious BumpError.
    """

    def test_double_bump_idempotent(self):
        src = os.path.join(FIXTURES_DIR, "openroad.MODULE.bazel")
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.close()
        shutil.copyfile(src, tmp.name)

        kwargs = dict(
            fetch_commit_fn=mock_fetch_commit,
            fetch_integrity_fn=mock_fetch_integrity,
            fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
            fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
            fetch_bcr_versions_fn=mock_fetch_bcr_versions,
            fetch_sha256_hex_fn=mock_fetch_sha256_hex,
            fetch_submodule_sha_fn=mock_fetch_submodule_sha,
            fetch_raw_text_fn=mock_fetch_raw_text,
        )
        bump.bump(tmp.name, **kwargs)
        with open(tmp.name) as f:
            first = f.read()

        bump.bump(tmp.name, **kwargs)
        with open(tmp.name) as f:
            second = f.read()

        os.unlink(tmp.name)
        self.assertEqual(first, second, "Second bump should produce identical output")


class TestUnchangedPinSkipsRehash(unittest.TestCase):
    """A re-bump at an unchanged commit must not re-download any tarball.

    Hashing the ORFS, OpenROAD and OpenROAD-submodule archives is the bulk
    of a bump's wall clock, and at an unchanged commit every digest already
    in MODULE.bazel describes the very tarball we would fetch.
    """

    def test_second_bump_fetches_no_archives(self):
        src = os.path.join(FIXTURES_DIR, "self.MODULE.bazel")
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.close()
        shutil.copyfile(src, tmp.name)

        calls = []

        def counting_integrity(url):
            calls.append(url)
            return MOCK_INTEGRITY

        def counting_sha256(url):
            calls.append(url)
            return MOCK_SUB_SHA256_HEX

        kwargs = dict(
            fetch_commit_fn=mock_fetch_commit,
            fetch_integrity_fn=counting_integrity,
            fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
            fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
            fetch_bcr_versions_fn=mock_fetch_bcr_versions,
            fetch_sha256_hex_fn=counting_sha256,
            fetch_submodule_sha_fn=mock_fetch_submodule_sha,
            fetch_raw_text_fn=mock_fetch_raw_text,
        )
        try:
            bump.bump(tmp.name, **kwargs)
            self.assertTrue(calls, "first bump must hash the archives")
            calls.clear()
            bump.bump(tmp.name, **kwargs)
            self.assertEqual(
                calls, [], "re-bump at an unchanged commit must hash nothing"
            )
        finally:
            os.unlink(tmp.name)


class TestParseSubmoduleDigests(unittest.TestCase):
    """The generated patch_cmds must be readable back for digest reuse."""

    def test_roundtrips_generated_patch_cmd(self):
        cmd = bump._openroad_submodule_patch_cmd(
            "src/sta",
            "The-OpenROAD-Project/OpenSTA",
            "abc123",
            MOCK_SUB_SHA256_HEX,
        )
        block = (
            'archive_override(\n    patch_cmds = [\n        "' + cmd + '",\n    ],\n)'
        )
        self.assertEqual(
            bump._parse_submodule_digests(block),
            {"src/sta": ("abc123", MOCK_SUB_SHA256_HEX)},
        )

    def test_parent_commit_read_from_strip_prefix(self):
        block = 'archive_override(\n    strip_prefix = "OpenROAD-deadbeef",\n)'
        self.assertEqual(bump._parse_openroad_parent_commit(block), "deadbeef")


class TestNetworkErrorHandling(unittest.TestCase):
    """Test 7: verify clear error messages on failures."""

    def test_commit_fetch_failure(self):
        def bad_commit(_repo, _branch):
            raise RuntimeError("API error")

        with self.assertRaises(RuntimeError):
            src = os.path.join(FIXTURES_DIR, "self.MODULE.bazel")
            tmp = tempfile.NamedTemporaryFile(suffix=".MODULE.bazel", delete=False)
            tmp.close()
            shutil.copyfile(src, tmp.name)
            try:
                bump.bump(
                    tmp.name,
                    fetch_commit_fn=bad_commit,
                    fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                    fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                    fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                    fetch_raw_text_fn=mock_fetch_raw_text,
                )
            finally:
                os.unlink(tmp.name)


class TestBumpWrapperFetch(unittest.TestCase):
    """bump.py runs the bump_impl.py it fetched, or fails: no stale fallback."""

    def _run(self, url):
        import subprocess

        d = tempfile.mkdtemp()
        wrapper = os.path.join(d, "bump.py")
        shutil.copyfile(
            os.path.join(os.path.dirname(bump.__file__), "bump.py"), wrapper
        )
        marker = os.path.join(d, "stale_ran")
        # The bump_impl.py beside the wrapper, as a consumer's pin has it.
        with open(os.path.join(d, "bump_impl.py"), "w") as f:
            f.write(f"open({marker!r}, 'w').close()\n")
        env = dict(os.environ, BUMP_IMPL_URL=url)
        result = subprocess.run(
            [sys.executable, wrapper], env=env, capture_output=True, text=True
        )
        return result, os.path.exists(marker), d

    def test_fetch_failure_fails(self):
        result, stale_ran, d = self._run("file:///nonexistent/bump_impl.py")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertFalse(stale_ran, "ran the stale local bump_impl.py")
        self.assertIn("BUMP_IMPL_URL=file://", result.stderr)

    def test_explicit_file_url_runs(self):
        d = tempfile.mkdtemp()
        impl = os.path.join(d, "chosen_impl.py")
        with open(impl, "w") as f:
            f.write("import sys\nsys.exit(7)\n")
        result, stale_ran, _ = self._run("file://" + impl)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertFalse(stale_ran)


class TestNoOverridesFromTheBumpersCheckout(unittest.TestCase):
    """A bump reads bazel-orfs's overrides from the pinned commit only.

    The bump_impl.py that runs sits in a temporary file (bump.py) or in a
    checkout of some other commit: a MODULE.bazel beside it is not the
    one being pinned, and nothing of it reaches the consumer.
    """

    def test_local_module_bazel_not_read(self):
        import importlib.util

        d = tempfile.mkdtemp()
        impl = os.path.join(d, "bump_impl.py")
        shutil.copyfile(bump.__file__, impl)
        with open(os.path.join(d, "MODULE.bazel"), "w") as f:
            f.write(
                'bazel_dep(name = "sv-elab")\n'
                "git_override(\n"
                '    module_name = "sv-elab",\n'
                '    commit = "STALE_LOCAL_CHECKOUT",\n'
                '    remote = "https://example.invalid/sv-elab.git",\n'
                ")\n"
            )
        spec = importlib.util.spec_from_file_location("bump_impl_copy", impl)
        copy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(copy)

        tmp = os.path.join(d, "consumer.MODULE.bazel")
        shutil.copyfile(os.path.join(FIXTURES_DIR, "downstream.MODULE.bazel"), tmp)
        copy.bump(
            tmp,
            fetch_commit_fn=mock_fetch_commit,
            fetch_integrity_fn=mock_fetch_integrity,
            fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
            fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
            fetch_bcr_versions_fn=mock_fetch_bcr_versions,
            fetch_sha256_hex_fn=mock_fetch_sha256_hex,
            fetch_submodule_sha_fn=mock_fetch_submodule_sha,
            fetch_raw_text_fn=mock_fetch_raw_text,
        )
        with open(tmp) as f:
            self.assertNotIn("STALE_LOCAL_CHECKOUT", f.read())


class TestBazelOrfsArchiveOverride(unittest.TestCase):
    """bazel-orfs project bumping ORFS pinned via archive_override.

    Mirrors TestBazelOrfsProject but expects archive_override-shape rewrites:
    urls, integrity, and strip_prefix all change; patches stay put.
    """

    def setUp(self):
        self.content = apply_bump("self.MODULE.bazel")

    def test_urls_contain_new_commit(self):
        expected_url = (
            "https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/"
            f"archive/{ORFS_COMMIT}.tar.gz"
        )
        self.assertIn(expected_url, self.content)

    def test_old_url_replaced(self):
        self.assertNotIn("old_orfs_commit.tar.gz", self.content)

    def test_integrity_updated(self):
        self.assertIn(f'integrity = "{MOCK_INTEGRITY}"', self.content)
        self.assertNotIn("OLDOLDOLDOLDOLDOLDOLDOLDOLDOLDOLDOLDOLDOLDA=", self.content)

    def test_strip_prefix_updated(self):
        self.assertIn(
            f'strip_prefix = "OpenROAD-flow-scripts-{ORFS_COMMIT}"',
            self.content,
        )
        self.assertNotIn(
            'strip_prefix = "OpenROAD-flow-scripts-old_orfs_commit"',
            self.content,
        )

    def test_patches_preserved(self):
        self.assertIn(
            "//patches:0036-fix-bazel-orfs-bazel_dep-non-dev-for-load-visibility.patch",
            self.content,
        )
        self.assertIn("patch_strip = 1", self.content)

    def test_openroad_override_still_updated(self):
        """Rewriting the ORFS block mustn't disturb the openroad one."""
        self.assertIn(OPENROAD_COMMIT, self.content)
        self.assertNotIn("old_openroad_commit", self.content)


class TestArchiveOverrideDoubleBumpIdempotent(unittest.TestCase):
    """Two bumps in a row on the bazel-orfs shape must be identical."""

    def test_double_bump_idempotent(self):
        src = os.path.join(FIXTURES_DIR, "self.MODULE.bazel")
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.close()
        shutil.copyfile(src, tmp.name)

        kwargs = dict(
            fetch_commit_fn=mock_fetch_commit,
            fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
            fetch_integrity_fn=mock_fetch_integrity,
            fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
            fetch_bcr_versions_fn=mock_fetch_bcr_versions,
            fetch_sha256_hex_fn=mock_fetch_sha256_hex,
            fetch_submodule_sha_fn=mock_fetch_submodule_sha,
            fetch_raw_text_fn=mock_fetch_raw_text,
        )
        bump.bump(tmp.name, **kwargs)
        with open(tmp.name) as f:
            first = f.read()

        bump.bump(tmp.name, **kwargs)
        with open(tmp.name) as f:
            second = f.read()

        os.unlink(tmp.name)
        self.assertEqual(first, second)


class TestUpdateArchiveOverride(unittest.TestCase):
    """Unit tests for the archive_override block rewriter."""

    def _block(self, **overrides):
        defaults = dict(
            url="https://github.com/Owner/Repo/archive/oldsha.tar.gz",
            integrity="sha256-OLD=",
            strip_prefix="Repo-oldsha",
        )
        defaults.update(overrides)
        return (
            "archive_override(\n"
            '    module_name = "orfs",\n'
            f'    urls = ["{defaults["url"]}"],\n'
            f'    integrity = "{defaults["integrity"]}",\n'
            f'    strip_prefix = "{defaults["strip_prefix"]}",\n'
            ")"
        )

    def test_rewrites_url_integrity_strip_prefix(self):
        result = bump.update_archive_override(
            self._block(),
            "orfs",
            "Owner/Repo",
            "newsha",
            "sha256-NEW=",
        )
        self.assertIn(
            'urls = ["https://github.com/Owner/Repo/archive/newsha.tar.gz"]', result
        )
        self.assertIn('integrity = "sha256-NEW="', result)
        self.assertIn('strip_prefix = "Repo-newsha"', result)

    def test_no_match_is_noop(self):
        content = (
            "archive_override(\n"
            '    module_name = "other",\n'
            '    urls = ["https://example/x.tar.gz"],\n'
            '    integrity = "sha256-X=",\n'
            '    strip_prefix = "x",\n'
            ")"
        )
        result = bump.update_archive_override(
            content, "orfs", "Owner/Repo", "newsha", "sha256-NEW="
        )
        self.assertEqual(result, content)

    def test_other_modules_block_untouched(self):
        content = (
            "archive_override(\n"
            '    module_name = "other",\n'
            '    urls = ["https://example/x.tar.gz"],\n'
            '    integrity = "sha256-X=",\n'
            '    strip_prefix = "x",\n'
            ")\n" + self._block()
        )
        result = bump.update_archive_override(
            content, "orfs", "Owner/Repo", "newsha", "sha256-NEW="
        )
        self.assertIn('integrity = "sha256-X="', result)
        self.assertIn("https://example/x.tar.gz", result)
        self.assertIn(
            'urls = ["https://github.com/Owner/Repo/archive/newsha.tar.gz"]', result
        )


class TestUpdateOrfsArchiveOverride(unittest.TestCase):
    """Unit tests for the shape-dispatching orfs archive_override updater."""

    NEW_COMMIT = "newsha"
    NEW_URL = (
        "https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/"
        "archive/newsha.tar.gz"
    )

    def _stub_integrity(self, _url):
        return "sha256-NEW="

    def _stub_sha256(self, _url):
        return "f" * 64

    def _update(self, content, **kwargs):
        return bump.update_orfs_archive_override(
            content,
            self.NEW_COMMIT,
            fetch_integrity_fn=self._stub_integrity,
            fetch_sha256_hex_fn=self._stub_sha256,
            **kwargs,
        )

    def test_variable_shape(self):
        content = (
            'BAZEL_ORFS_COMMIT = "keep_this"\n'
            "\n"
            'ORFS_COMMIT = "oldsha"\n'
            "\n"
            "archive_override(\n"
            '    module_name = "orfs",\n'
            '    sha256 = "oldhexoldhex",\n'
            '    strip_prefix = "OpenROAD-flow-scripts-" + ORFS_COMMIT,\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/'
            'OpenROAD-flow-scripts/archive/" + ORFS_COMMIT + ".tar.gz"],\n'
            ")\n"
        )
        result = self._update(content)
        self.assertIn('ORFS_COMMIT = "newsha"', result)
        self.assertIn(f'sha256 = "{"f" * 64}"', result)
        # Concatenations stay; the anchored rewrite leaves the other var alone.
        self.assertIn('"OpenROAD-flow-scripts-" + ORFS_COMMIT', result)
        self.assertIn('+ ORFS_COMMIT + ".tar.gz"', result)
        self.assertIn('BAZEL_ORFS_COMMIT = "keep_this"', result)

    def test_literal_shape_with_integrity(self):
        content = (
            "archive_override(\n"
            '    module_name = "orfs",\n'
            '    integrity = "sha256-OLD=",\n'
            '    strip_prefix = "OpenROAD-flow-scripts-oldsha",\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/'
            'OpenROAD-flow-scripts/archive/oldsha.tar.gz"],\n'
            ")\n"
        )
        result = self._update(content)
        self.assertIn(f'urls = ["{self.NEW_URL}"]', result)
        self.assertIn('integrity = "sha256-NEW="', result)
        self.assertIn('strip_prefix = "OpenROAD-flow-scripts-newsha"', result)

    def test_literal_shape_with_sha256(self):
        content = (
            "archive_override(\n"
            '    module_name = "orfs",\n'
            '    sha256 = "oldhexoldhex",\n'
            '    strip_prefix = "OpenROAD-flow-scripts-oldsha",\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/'
            'OpenROAD-flow-scripts/archive/oldsha.tar.gz"],\n'
            ")\n"
        )
        result = self._update(content)
        self.assertIn(f'urls = ["{self.NEW_URL}"]', result)
        self.assertIn(f'sha256 = "{"f" * 64}"', result)
        self.assertIn('strip_prefix = "OpenROAD-flow-scripts-newsha"', result)

    def test_absent_block_is_noop(self):
        content = 'git_override(\n    module_name = "orfs",\n    commit = "x",\n)\n'
        self.assertEqual(self._update(content), content)

    def test_mixed_shape_raises(self):
        # strip_prefix uses the variable but urls is a stale literal —
        # updating the variable alone would silently half-update.
        content = (
            'ORFS_COMMIT = "oldsha"\n'
            "archive_override(\n"
            '    module_name = "orfs",\n'
            '    sha256 = "oldhexoldhex",\n'
            '    strip_prefix = "OpenROAD-flow-scripts-" + ORFS_COMMIT,\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/'
            'OpenROAD-flow-scripts/archive/oldsha.tar.gz"],\n'
            ")\n"
        )
        with self.assertRaises(bump.BumpError):
            self._update(content)

    def test_mixed_shape_warns_under_ignore(self):
        content = (
            'ORFS_COMMIT = "oldsha"\n'
            "archive_override(\n"
            '    module_name = "orfs",\n'
            '    sha256 = "oldhexoldhex",\n'
            '    strip_prefix = "OpenROAD-flow-scripts-" + ORFS_COMMIT,\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/'
            'OpenROAD-flow-scripts/archive/oldsha.tar.gz"],\n'
            ")\n"
        )
        result = self._update(content, ignore_errors=True)
        self.assertIn('ORFS_COMMIT = "newsha"', result)


class TestFindArchiveOverrideBlock(unittest.TestCase):
    def test_finds_block(self):
        content = (
            "archive_override(\n"
            '    module_name = "orfs",\n'
            '    urls = ["https://example/x.tar.gz"],\n'
            ")"
        )
        span = bump.find_archive_override_block(content, "orfs")
        self.assertIsNotNone(span)
        self.assertIn("orfs", content[span[0] : span[1]])

    def test_returns_none_when_absent(self):
        content = 'git_override(\n    module_name = "orfs",\n    commit = "x",\n)'
        self.assertIsNone(bump.find_archive_override_block(content, "orfs"))

    def test_ignores_match_inside_comment_before_real_block(self):
        # A prose comment that wraps an ``archive_override(`` mention across
        # lines — opening paren on one comment line, closing paren on a
        # *subsequent* comment line — is the realistic shape this guard
        # protects against.  ``find_starlark_call_end`` skips comment-line
        # interiors when it encounters ``#``, so the closing ``)`` on the
        # next comment line is silently consumed; without the comment
        # filter on ``re.finditer`` matches, the scan would then walk on,
        # increment depth at the real ``archive_override(`` below, and only
        # exit at some later stray ``)`` — wrapping the real block (and
        # everything between) inside one runaway "block" that the rewriter
        # then either no-ops or corrupts.
        content = (
            "# Pinned via archive_override (GitHub /archive/<sha>.tar.gz +\n"
            "# patch_cmds for submodules) rather than git_override +\n"
            "# init_submodules — the latter has a non-atomic-fetch bug.\n"
            "archive_override(\n"
            '    module_name = "orfs",\n'
            '    urls = ["https://example/x.tar.gz"],\n'
            ")"
        )
        span = bump.find_archive_override_block(content, "orfs")
        self.assertIsNotNone(span)
        block = content[span[0] : span[1]]
        self.assertTrue(block.startswith("archive_override("))
        self.assertTrue(block.endswith(")"))
        self.assertNotIn("Pinned via", block)
        self.assertNotIn("# patch_cmds for submodules", block)

    def test_ignores_match_in_indented_comment(self):
        # Comments aren't always at column 0 — buildifier preserves leading
        # whitespace before ``#``.  Indented prose with an unbalanced ``(``
        # on the same line as the call mention must still be skipped.
        comment = (
            "    # see archive_override( above for the parent pin;\n"
            "    # the close-paren is on this trailing comment line ).\n"
        )
        active = 'archive_override(\n    module_name = "orfs",\n)'
        content = comment + active
        span = bump.find_archive_override_block(content, "orfs")
        self.assertIsNotNone(span)
        # The span must start at the active block, not at the comment.
        self.assertEqual(span[0], len(comment))
        block = content[span[0] : span[1]]
        self.assertEqual(block, active)

    def test_only_commented_block_returns_none(self):
        # If every occurrence is inside a comment, the finder must return
        # None.  Returning a runaway span (or a bogus in-comment span) would
        # make ``update_openroad_archive_override`` either rewrite the
        # comment in place or corrupt unrelated code below it.
        content = (
            "# archive_override(\n"
            '#     module_name = "orfs",\n'
            "# )\n"
            'git_override(\n    module_name = "other",\n    commit = "x",\n)'
        )
        self.assertIsNone(bump.find_archive_override_block(content, "orfs"))


class TestFindGitOverrideBlock(unittest.TestCase):
    def test_ignores_match_inside_comment_before_real_block(self):
        # Same hazard as the archive_override case: a commented-out
        # ``# git_override(`` ahead of the real block must be skipped so the
        # finder doesn't return a span that begins inside the comment.
        content = (
            "# Worker-wrapper fork — swap the git_override( above to enable.\n"
            "# git_override(\n"
            '#     module_name = "bazel-orfs",\n'
            '#     commit = "old",\n'
            "# )\n"
            "\n"
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            '    commit = "real",\n'
            ")"
        )
        span = bump.find_git_override_block(content, "bazel-orfs")
        self.assertIsNotNone(span)
        block = content[span[0] : span[1]]
        self.assertTrue(block.startswith("git_override("))
        self.assertIn('commit = "real"', block)
        self.assertNotIn("Worker-wrapper", block)
        self.assertNotIn('commit = "old"', block)

    def test_only_commented_block_returns_none(self):
        content = (
            "# git_override(\n"
            '#     module_name = "bazel-orfs",\n'
            '#     commit = "old",\n'
            "# )\n"
        )
        self.assertIsNone(bump.find_git_override_block(content, "bazel-orfs"))


class TestUpdateOpenroadArchiveOverrideAroundComments(unittest.TestCase):
    """Regression: comments mentioning ``archive_override(`` next to the
    real block must not derail the openroad rewriter.

    The original bug: a downstream MODULE.bazel with a leading prose
    comment ``# Pinned via archive_override (...)`` caused
    ``find_archive_override_block`` to match inside the comment.
    ``find_starlark_call_end`` then walked from the ``#`` line into the
    real block and beyond, returning a runaway span.  The rewriter then
    either no-oped (because depth tracking landed at the wrong ``)``) or
    corrupted everything between the comment and the next stray ``)`` in
    the file.
    """

    def test_rewrite_targets_active_block_not_comment(self):
        # Realistic comment shape: ``(`` on one comment line, ``)`` on a
        # later one — Starlark-call-end skips the inner ``#`` lines, so the
        # unbalanced ``(`` in the comment used to leak into the real block
        # below and produce a runaway span.
        content = (
            "# Pinned via archive_override (GitHub /archive/<sha>.tar.gz +\n"
            "# patch_cmds for submodules) so the submodule-fetch race in\n"
            "# git_override + init_submodules can't strand us.\n"
            "archive_override(\n"
            '    module_name = "openroad",\n'
            '    integrity = "sha256-OLD=",\n'
            "    patches = [],\n"
            '    strip_prefix = "OpenROAD-old_openroad_commit",\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD/archive/old_openroad_commit.tar.gz"],\n'
            ")\n"
        )

        def fake_int(_url):
            return "sha256-NEW="

        def fake_hex(_url):
            return "f" * 64

        def fake_sub(_repo, _commit, path):
            return OPENROAD_SUBMODULE_SHAS.get(path)

        new_content = bump.update_openroad_archive_override(
            content,
            "new_openroad_commit",
            fetch_integrity_fn=fake_int,
            fetch_sha256_hex_fn=fake_hex,
            fetch_submodule_sha_fn=fake_sub,
        )
        # The active block was actually rewritten — old SHA is gone.
        self.assertNotIn("old_openroad_commit", new_content)
        self.assertIn('strip_prefix = "OpenROAD-new_openroad_commit"', new_content)
        self.assertIn("new_openroad_commit.tar.gz", new_content)
        # And the comment block is intact (not consumed by a runaway span).
        self.assertIn("# Pinned via archive_override (GitHub", new_content)
        self.assertIn(
            "# patch_cmds for submodules) so the submodule-fetch race",
            new_content,
        )


class TestUpdateOpenroadArchiveOverrideFailEarly(unittest.TestCase):

    def test_custom_patch_cmds_fail_early(self):
        content = """archive_override(
    module_name = "openroad",
    patch_cmds = [
        "echo custom",
    ],
)"""
        with self.assertRaisesRegex(
            bump.BumpError, "Manual submodule patch_cmds found in archive_override"
        ):
            bump.update_openroad_archive_override(
                content,
                "new_commit",
                lambda x: "int",
                lambda x: "hex",
                lambda x, y, z: "sha",
            )

    def test_base64_generation_for_submodules(self):
        import tempfile
        import os

        with tempfile.TemporaryDirectory() as d:
            patch_path = "test.patch"
            full_path = os.path.join(d, patch_path)
            with open(full_path, "w") as f:
                f.write("--- a/src/sta/foo\n+++ b/src/sta/foo\n")

            content = f"""archive_override(
    module_name = "openroad",
    patches = ["//:{patch_path}"],
)"""
            new_content = bump.update_openroad_archive_override(
                content,
                "new_commit",
                lambda x: "int",
                lambda x: "hex",
                lambda x, y, z: "sha",
                workspace_dir=d,
            )
            self.assertIn("echo ", new_content)
            self.assertIn("| base64 -d | patch -p1", new_content)
            self.assertIn("ERROR: Patch", new_content)
            self.assertIn(f"Extracted from //:{patch_path}", new_content)


class TestDownstreamOrfsToolsFlow(unittest.TestCase):
    """--openroad=orfs: openroad commit and yosys BCR version follow ORFS tools/."""

    def setUp(self):
        self.content = apply_bump(
            "downstream.MODULE.bazel", openroad_source="orfs", orfs_source="head"
        )

    def test_orfs_commit_updated(self):
        # New: downstream bumps ORFS too (used to be bazel-orfs-project only).
        self.assertIn(ORFS_COMMIT, self.content)
        self.assertNotIn("old_orfs_commit", self.content)

    def test_yosys_bcr_version_bumped(self):
        # ORFS pins yosys to YOSYS_VER 0.64; latest BCR <= 0.64 is 0.63.
        self.assertIn(
            f'bazel_dep(name = "yosys", version = "{EXPECTED_YOSYS_BCR_VERSION}")',
            self.content,
        )
        # No git_override block should be written for yosys.
        self.assertNotIn('module_name = "yosys"', self.content)

    def test_openroad_pinned_to_orfs_tools_sha(self):
        self.assertIn(OPENROAD_COMMIT, self.content)
        self.assertNotIn("old_openroad_commit", self.content)


class TestYosysPinAheadOfOrfsKept(unittest.TestCase):
    """A yosys pin newer than ORFS's tools/yosys is never lowered."""

    def test_newer_pin_kept(self):
        with open(os.path.join(FIXTURES_DIR, "downstream.MODULE.bazel")) as f:
            fixture = f.read()
        old = re.search(r'bazel_dep\(name = "yosys", version = "[^"]+"', fixture)
        self.assertIsNotNone(old)
        ahead = fixture.replace(
            old.group(0), 'bazel_dep(name = "yosys", version = "0.71"'
        )
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        ) as f:
            f.write(ahead)
        try:
            content = apply_bump(f.name, openroad_source="orfs", orfs_source="head")
        finally:
            os.unlink(f.name)
        self.assertIn('bazel_dep(name = "yosys", version = "0.71")', content)
        self.assertNotIn(
            f'bazel_dep(name = "yosys", version = "{EXPECTED_YOSYS_BCR_VERSION}")',
            content,
        )


class TestHeadFlagOverrides(unittest.TestCase):
    """--head=openroad bypasses the ORFS-tools sha, using the tool's own HEAD."""

    def test_head_openroad_uses_upstream_head(self):
        # openroad is pinned via archive_override (not git_override) after the
        # switch to fix submodule-fetch races — see OPENROAD_REPO in bump.py.
        content = apply_bump(
            "downstream.MODULE.bazel",
            head_tools={"openroad"},
        )
        span = bump.find_archive_override_block(content, "openroad")
        self.assertIsNotNone(span)
        block = content[span[0] : span[1]]
        self.assertIn(UPSTREAM_HEAD_COMMIT, block)
        self.assertNotIn(OPENROAD_COMMIT, block)


class TestOpenroadFollowsPinnedBazelOrfs(unittest.TestCase):
    """By default a consumer's OpenROAD is the pinned bazel-orfs's own.

    bazel-orfs's OpenROAD patches are tested on that commit only; ORFS's
    tools/OpenROAD and OpenROAD's HEAD are other commits.
    """

    def setUp(self):
        self.hashed = []

        def integrity(url):
            self.hashed.append(url)
            return MOCK_INTEGRITY

        def sha256(url):
            self.hashed.append(url)
            return MOCK_SUB_SHA256_HEX

        self.content = apply_bump(
            "downstream.MODULE.bazel",
            fetch_integrity_fn=integrity,
            fetch_sha256_hex_fn=sha256,
        )
        span = bump.find_archive_override_block(self.content, "openroad")
        self.block = self.content[span[0] : span[1]]

    def test_commit_is_bazel_orfs_pin(self):
        self.assertIn(f'strip_prefix = "OpenROAD-{PINNED_OPENROAD_COMMIT}"', self.block)
        self.assertIn(f"OpenROAD/archive/{PINNED_OPENROAD_COMMIT}.tar.gz", self.block)
        self.assertNotIn(OPENROAD_COMMIT, self.block)
        self.assertNotIn(UPSTREAM_HEAD_COMMIT, self.block)
        self.assertNotIn("old_openroad_commit", self.block)

    def test_integrity_is_bazel_orfs_pin(self):
        self.assertIn(f'integrity = "{PINNED_OPENROAD_INTEGRITY}"', self.block)

    def test_submodule_pins_are_bazel_orfs_pins(self):
        self.assertEqual(
            bump._parse_submodule_digests(self.block),
            {
                path: (sha, PINNED_SUB_SHA256_HEX)
                for path, (_repo, sha) in PINNED_SUBMODULES.items()
            },
        )

    def test_no_openroad_archive_is_hashed(self):
        self.assertEqual(
            [url for url in self.hashed if "OpenROAD-flow-scripts" not in url], []
        )

    def test_patch_list_kept(self):
        self.assertIn('"find . -name BUILD -exec sed', self.block)


class TestOpenroadPinnedPatchesInlined(unittest.TestCase):
    """The pinned commit comes with the pinned bazel-orfs's patch list."""

    def test_patches_and_submodule_patch_follow_the_pin(self):
        module = 'module(name = "bazel-orfs")\n' + FAKE_BAZEL_ORFS_MODULE.split(
            "\n", 1
        )[1].replace(
            "    patch_cmds = [\n",
            "    patch_strip = 1,\n    patches = [\n"
            '        "//patches:0001-top.patch",\n'
            '        "//patches:0002-sta.patch",\n'
            "    ],\n    patch_cmds = [\n",
        )
        patches = {
            "patches/0001-top.patch": "--- a/x.cc\n+++ b/x.cc\n@@ -1 +1 @@\n-a\n+b\n",
            "patches/0002-sta.patch": "--- a/src/sta/y.cc\n+++ b/src/sta/y.cc\n@@ -1 +1 @@\n-c\n+d\n",
        }

        def raw_text(repo, ref, path):
            if repo == bump.BAZEL_ORFS_REPO and path == "MODULE.bazel":
                return module
            if repo == bump.BAZEL_ORFS_REPO and path in patches:
                return patches[path]
            return mock_fetch_raw_text(repo, ref, path)

        with tempfile.TemporaryDirectory() as ws:
            target = os.path.join(ws, "MODULE.bazel")
            shutil.copyfile(
                os.path.join(FIXTURES_DIR, "downstream.MODULE.bazel"), target
            )
            bump.bump(
                target,
                fetch_commit_fn=mock_fetch_commit,
                fetch_integrity_fn=mock_fetch_integrity,
                fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                fetch_sha256_hex_fn=mock_fetch_sha256_hex,
                fetch_submodule_sha_fn=mock_fetch_submodule_sha,
                fetch_raw_text_fn=raw_text,
                workspace_dir=ws,
            )
            with open(target) as f:
                content = f.read()
        span = bump.find_archive_override_block(content, "openroad")
        block = content[span[0] : span[1]]
        self.assertIn(f'strip_prefix = "OpenROAD-{PINNED_OPENROAD_COMMIT}"', block)
        self.assertIn('"//bazel-orfs-patches:0001-top.patch"', block)
        self.assertNotIn('0002-sta.patch",', block)
        self.assertIn("Extracted from //bazel-orfs-patches:0002-sta.patch", block)


class TestOpenroadPinnedSubmodulePatchesReachConsumer(unittest.TestCase):
    """bazel-orfs's submodule patches, inlined in its patch_cmds, reach a consumer.

    bazel-orfs's own MODULE.bazel names an OpenSTA patch only in the
    ``# Extracted from`` comment above its base64 patch_cmds entry, not in
    ``patches``; the consumer's openroad must apply it all the same, below
    the consumer's own patches, through bump after bump.
    """

    TOP = "--- a/x.cc\n+++ b/x.cc\n@@ -1 +1 @@\n-a\n+b\n"
    STA = "--- a/src/sta/y.cc\n+++ b/src/sta/y.cc\n@@ -1 +1 @@\n-c\n+d\n"
    OWN_TOP = "--- a/z.cc\n+++ b/z.cc\n@@ -1 +1 @@\n-e\n+f\n"
    OWN_STA = "--- a/src/sta/w.cc\n+++ b/src/sta/w.cc\n@@ -1 +1 @@\n-g\n+h\n"

    @staticmethod
    def _inlined(label, text):
        b64 = base64.b64encode(text.encode()).decode()
        return (
            f"        # Extracted from {label}\n"
            f"        \"echo {b64} | base64 -d | patch -p1 || (echo 'ERROR' && exit 1)\",\n"
        )

    def _pinned_module(self, with_sta):
        inlined = (
            self._inlined("//patches:0002-sta.patch", self.STA) if with_sta else ""
        )
        return 'module(name = "bazel-orfs")\n' + FAKE_BAZEL_ORFS_MODULE.split("\n", 1)[
            1
        ].replace(
            "    ],\n    strip_prefix",
            inlined + "    ],\n    patch_strip = 1,\n    patches = [\n"
            '        "//patches:0001-top.patch",\n'
            "    ],\n    strip_prefix",
        )

    def _bump(self, ws, with_sta=True):
        module = self._pinned_module(with_sta)
        patches = {
            "patches/0001-top.patch": self.TOP,
            "patches/0002-sta.patch": self.STA,
        }

        def raw_text(repo, ref, path):
            if repo == bump.BAZEL_ORFS_REPO and path == "MODULE.bazel":
                return module
            if repo == bump.BAZEL_ORFS_REPO and path in patches:
                return patches[path]
            return mock_fetch_raw_text(repo, ref, path)

        target = os.path.join(ws, "MODULE.bazel")
        bump.bump(
            target,
            fetch_commit_fn=mock_fetch_commit,
            fetch_integrity_fn=mock_fetch_integrity,
            fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
            fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
            fetch_bcr_versions_fn=mock_fetch_bcr_versions,
            fetch_sha256_hex_fn=mock_fetch_sha256_hex,
            fetch_submodule_sha_fn=mock_fetch_submodule_sha,
            fetch_raw_text_fn=raw_text,
            workspace_dir=ws,
        )
        with open(target) as f:
            content = f.read()
        span = bump.find_archive_override_block(content, "openroad")
        return content, content[span[0] : span[1]]

    def _consumer(self, ws):
        with open(os.path.join(FIXTURES_DIR, "downstream.MODULE.bazel")) as f:
            content = f.read()
        content = content.replace(
            '    strip_prefix = "OpenROAD-old_openroad_commit",\n',
            "    patch_strip = 1,\n    patches = [\n"
            '        "//orfs-patches:0901-own.patch",\n'
            '        "//orfs-patches:0900-own-sta.patch",\n'
            "    ],\n"
            '    strip_prefix = "OpenROAD-old_openroad_commit",\n',
        )
        with open(os.path.join(ws, "MODULE.bazel"), "w") as f:
            f.write(content)
        os.makedirs(os.path.join(ws, "orfs-patches"))
        for name, text in (
            ("0901-own.patch", self.OWN_TOP),
            ("0900-own-sta.patch", self.OWN_STA),
        ):
            with open(os.path.join(ws, "orfs-patches", name), "w") as f:
                f.write(text)

    @staticmethod
    def _applied(block):
        """Labels in the order the block applies them, decoded where inlined."""
        inlined = []
        for label, cmd in re.findall(
            r"# Extracted from (\S+)\n\s*\"echo (\S+) \| base64 -d", block
        ):
            inlined.append((label, base64.b64decode(cmd).decode()))
        return bump._extract_patches(block), inlined

    def test_submodule_patch_applied_below_the_consumers(self):
        with tempfile.TemporaryDirectory() as ws:
            self._consumer(ws)
            _, block = self._bump(ws)
            with open(os.path.join(ws, "bazel-orfs-patches", "0002-sta.patch")) as f:
                self.assertEqual(f.read(), self.STA)
        listed, inlined = self._applied(block)
        self.assertEqual(
            listed,
            ["//bazel-orfs-patches:0001-top.patch", "//orfs-patches:0901-own.patch"],
        )
        self.assertEqual(
            inlined,
            [
                ("//bazel-orfs-patches:0002-sta.patch", self.STA),
                ("//orfs-patches:0900-own-sta.patch", self.OWN_STA),
            ],
        )

    def test_second_bump_is_idempotent(self):
        with tempfile.TemporaryDirectory() as ws:
            self._consumer(ws)
            first, _ = self._bump(ws)
            second, _ = self._bump(ws)
        self.assertEqual(first, second)

    def test_retired_submodule_patch_leaves_the_consumer(self):
        with tempfile.TemporaryDirectory() as ws:
            self._consumer(ws)
            self._bump(ws)
            _, block = self._bump(ws, with_sta=False)
            self.assertFalse(
                os.path.exists(os.path.join(ws, "bazel-orfs-patches", "0002-sta.patch"))
            )
        _, inlined = self._applied(block)
        self.assertEqual(inlined, [("//orfs-patches:0900-own-sta.patch", self.OWN_STA)])


class TestOpenroadSourceResolution(unittest.TestCase):
    def test_consumer_defaults_to_bazel_orfs(self):
        self.assertEqual(
            bump.resolve_openroad_source("downstream", None, set()), "bazel-orfs"
        )

    def test_bazel_orfs_defaults_to_orfs(self):
        self.assertEqual(
            bump.resolve_openroad_source("bazel-orfs", None, set()), "orfs"
        )

    def test_head_flag_is_head(self):
        self.assertEqual(
            bump.resolve_openroad_source("downstream", None, {"openroad"}), "head"
        )

    def test_head_flag_contradicting_openroad_refused(self):
        with self.assertRaises(bump.BumpError):
            bump.resolve_openroad_source("downstream", "orfs", {"openroad"})

    def test_bazel_orfs_cannot_follow_itself(self):
        with self.assertRaises(bump.BumpError):
            bump.resolve_openroad_source("bazel-orfs", "bazel-orfs", set())

    def test_pinned_module_without_openroad_refused(self):
        with self.assertRaisesRegex(bump.BumpError, "--openroad=orfs"):
            bump.pinned_openroad_override('module(name = "bazel-orfs")\n', "c" * 40)


class TestOrfsFollowsPinnedBazelOrfs(unittest.TestCase):
    """By default a consumer's ORFS is the pinned bazel-orfs's own.

    bazel-orfs's ORFS_PATCHES are guaranteed to fit that commit only, so
    the default needs neither ORFS master, a download, nor the pairing check.
    """

    def bump_downstream(self, orfs_source=None):
        self.hashed = []
        self.orfs_reads = []

        def integrity(url):
            self.hashed.append(url)
            return MOCK_INTEGRITY

        def sha256(url):
            self.hashed.append(url)
            return MOCK_SUB_SHA256_HEX

        def raw_text(repo, ref, path):
            if repo == bump.ORFS_REPO:
                self.orfs_reads.append(path)
            return mock_fetch_raw_text(repo, ref, path)

        src = os.path.join(FIXTURES_DIR, "downstream.MODULE.bazel")
        tmp = tempfile.NamedTemporaryFile(suffix=".MODULE.bazel", delete=False)
        tmp.close()
        self.addCleanup(os.unlink, tmp.name)
        shutil.copyfile(src, tmp.name)
        bump.bump(
            tmp.name,
            fetch_commit_fn=mock_fetch_commit,
            fetch_integrity_fn=integrity,
            fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
            fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
            fetch_bcr_versions_fn=mock_fetch_bcr_versions,
            fetch_sha256_hex_fn=sha256,
            fetch_submodule_sha_fn=mock_fetch_submodule_sha,
            fetch_raw_text_fn=raw_text,
            orfs_source=orfs_source,
        )
        with open(tmp.name) as f:
            content = f.read()
        span = bump.find_archive_override_block(content, "orfs")
        return content[span[0] : span[1]]

    def test_default_takes_the_pinned_commit_and_integrity(self):
        block = self.bump_downstream()
        self.assertIn(f"OpenROAD-flow-scripts-{PINNED_ORFS_COMMIT}", block)
        self.assertIn(f'integrity = "{PINNED_ORFS_INTEGRITY}"', block)
        self.assertNotIn(ORFS_COMMIT, block)

    def test_default_downloads_and_hashes_no_orfs(self):
        self.bump_downstream()
        self.assertEqual(
            [url for url in self.hashed if "OpenROAD-flow-scripts" in url], []
        )

    def test_default_skips_the_pairing_check(self):
        self.bump_downstream()
        self.assertEqual(self.orfs_reads, [])

    def test_head_follows_orfs_master(self):
        block = self.bump_downstream("head")
        self.assertIn(f"OpenROAD-flow-scripts-{ORFS_COMMIT}", block)
        self.assertIn(f'integrity = "{MOCK_INTEGRITY}"', block)
        self.assertTrue(self.orfs_reads)

    def test_orfs_source_tag_takes_the_pinned_pin(self):
        module = (
            'bazel_dep(name = "bazel-orfs")\n'
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            '    commit = "old_bazel_orfs_commit",\n'
            '    remote = "https://github.com/The-OpenROAD-Project/bazel-orfs.git",\n'
            ")\n"
            'orfs = use_extension("@bazel-orfs//:extension.bzl", "orfs_repositories")\n'
            "orfs.source(\n"
            '    commit = "' + "a" * 40 + '",\n'
            '    integrity = "sha256-OLD=",\n'
            ")\n"
        )
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.write(module)
        tmp.close()
        self.addCleanup(os.unlink, tmp.name)
        out = bump.bump(
            tmp.name,
            fetch_commit_fn=mock_fetch_commit,
            fetch_integrity_fn=lambda url: self.fail(f"hashed {url}"),
            fetch_raw_text_fn=mock_fetch_raw_text,
        )
        self.assertIn(f'commit = "{PINNED_ORFS_COMMIT}"', out)
        self.assertIn(f'integrity = "{PINNED_ORFS_INTEGRITY}"', out)

    def test_refuses_before_writing_without_a_pinned_orfs(self):
        def raw_text(repo, ref, path):
            if repo == bump.BAZEL_ORFS_REPO and path == "MODULE.bazel":
                return FAKE_BAZEL_ORFS_MODULE.replace(PINNED_ORFS_SOURCE_TAG, "")
            return mock_fetch_raw_text(repo, ref, path)

        src = os.path.join(FIXTURES_DIR, "downstream.MODULE.bazel")
        tmp = tempfile.NamedTemporaryFile(suffix=".MODULE.bazel", delete=False)
        tmp.close()
        self.addCleanup(os.unlink, tmp.name)
        shutil.copyfile(src, tmp.name)
        with open(tmp.name) as f:
            before = f.read()
        with self.assertRaisesRegex(bump.BumpError, "--orfs=head"):
            bump.bump(
                tmp.name,
                fetch_commit_fn=mock_fetch_commit,
                fetch_integrity_fn=mock_fetch_integrity,
                fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                fetch_sha256_hex_fn=mock_fetch_sha256_hex,
                fetch_submodule_sha_fn=mock_fetch_submodule_sha,
                fetch_raw_text_fn=raw_text,
            )
        with open(tmp.name) as f:
            self.assertEqual(f.read(), before)


class TestOrfsSourceResolution(unittest.TestCase):
    def test_consumer_defaults_to_bazel_orfs(self):
        self.assertEqual(bump.resolve_orfs_source("downstream", None), "bazel-orfs")
        self.assertEqual(bump.resolve_orfs_source("openroad", None), "bazel-orfs")

    def test_bazel_orfs_defaults_to_head(self):
        self.assertEqual(bump.resolve_orfs_source("bazel-orfs", None), "head")

    def test_explicit_head(self):
        self.assertEqual(bump.resolve_orfs_source("downstream", "head"), "head")

    def test_bazel_orfs_cannot_follow_itself(self):
        with self.assertRaises(bump.BumpError):
            bump.resolve_orfs_source("bazel-orfs", "bazel-orfs")

    def test_unknown_source(self):
        with self.assertRaises(bump.BumpError):
            bump.resolve_orfs_source("downstream", "orfs")

    def test_sri_to_sha256_hex(self):
        self.assertEqual(
            bump.sri_to_sha256_hex(PINNED_ORFS_INTEGRITY), PINNED_ORFS_SHA256_HEX
        )


class TestPickBcrYosysVersion(unittest.TestCase):
    """Unit tests for pick_bcr_yosys_version()."""

    BCR = ["0.57", "0.57.bcr.3", "0.62", "0.62.bcr.1", "0.62.bcr.2", "0.63"]

    def test_picks_highest_at_or_below_target(self):
        # ORFS pins YOSYS_VER 0.64; latest BCR <= 0.64 is 0.63.
        self.assertEqual(bump.pick_bcr_yosys_version(self.BCR, (0, 64)), "0.63")

    def test_exact_match_prefers_highest_bcr_variant(self):
        # ORFS pins 0.62; 0.62.bcr.2 outranks 0.62.bcr.1 and bare 0.62.
        self.assertEqual(bump.pick_bcr_yosys_version(self.BCR, (0, 62)), "0.62.bcr.2")

    def test_below_minimum_raises(self):
        # Nothing in BCR is <= 0.56.
        with self.assertRaises(RuntimeError):
            bump.pick_bcr_yosys_version(self.BCR, (0, 56))


class TestUpdateBazelDepVersion(unittest.TestCase):
    """Unit tests for update_bazel_dep_version()."""

    def test_rewrites_matching_version(self):
        content = 'bazel_dep(name = "yosys", version = "0.62.bcr.2")\n'
        self.assertEqual(
            bump.update_bazel_dep_version(content, "yosys", "0.63"),
            'bazel_dep(name = "yosys", version = "0.63")\n',
        )

    def test_leaves_other_deps_alone(self):
        content = (
            'bazel_dep(name = "abc", version = "0.64-yosyshq.bcr.1")\n'
            'bazel_dep(name = "yosys", version = "0.62.bcr.2")\n'
        )
        result = bump.update_bazel_dep_version(content, "yosys", "0.63")
        self.assertIn('bazel_dep(name = "abc", version = "0.64-yosyshq.bcr.1")', result)
        self.assertIn('bazel_dep(name = "yosys", version = "0.63")', result)

    def test_noop_when_module_absent(self):
        content = 'bazel_dep(name = "abc", version = "0.64-yosyshq.bcr.1")\n'
        self.assertEqual(
            bump.update_bazel_dep_version(content, "yosys", "0.63"),
            content,
        )


class TestStrictModeFailures(unittest.TestCase):
    """Default mode: missing expected MODULE.bazel block -> BumpError."""

    def _run_on(self, content):
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.write(content)
        tmp.close()
        try:
            bump.bump(
                tmp.name,
                fetch_commit_fn=mock_fetch_commit,
                fetch_integrity_fn=mock_fetch_integrity,
                fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                fetch_raw_text_fn=mock_fetch_raw_text,
            )
            with open(tmp.name) as f:
                return f.read()
        finally:
            os.unlink(tmp.name)

    def test_missing_bazel_orfs_git_override_raises(self):
        # bazel_dep without matching git_override.
        content = (
            'module(name = "my-chip", version = "0.0.1")\n'
            'bazel_dep(name = "bazel-orfs")\n'
        )
        with self.assertRaises(bump.BumpError) as cm:
            self._run_on(content)
        self.assertIn("bazel-orfs", str(cm.exception))

    def test_missing_orfs_archive_override_raises(self):
        # bazel-orfs handled, but orfs bazel_dep has no override block.
        content = (
            'module(name = "my-chip", version = "0.0.1")\n'
            'bazel_dep(name = "bazel-orfs")\n'
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            '    commit = "old",\n'
            '    remote = "https://github.com/The-OpenROAD-Project/bazel-orfs.git",\n'
            ")\n"
            'bazel_dep(name = "orfs")\n'
        )
        with self.assertRaises(bump.BumpError) as cm:
            self._run_on(content)
        self.assertIn("orfs", str(cm.exception))

    def test_unexpected_yosys_version_shape_raises(self):
        # yosys bazel_dep present but version is variable-bound (not inline).
        content = (
            'module(name = "my-chip", version = "0.0.1")\n'
            'bazel_dep(name = "bazel-orfs")\n'
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            '    commit = "old",\n'
            '    remote = "https://github.com/The-OpenROAD-Project/bazel-orfs.git",\n'
            ")\n"
            'bazel_dep(name = "orfs")\n'
            "archive_override(\n"
            '    module_name = "orfs",\n'
            '    integrity = "sha256-OLD=",\n'
            '    strip_prefix = "OpenROAD-flow-scripts-old",\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/archive/old.tar.gz"],\n'
            ")\n"
            'YOSYS_VERSION = "0.62.bcr.2"\n'
            'bazel_dep(name = "yosys", version = YOSYS_VERSION)\n'
        )
        with self.assertRaises(bump.BumpError) as cm:
            self._run_on(content)
        self.assertIn("yosys", str(cm.exception))


class TestLegacyShapesRejected(unittest.TestCase):
    """Shapes the bumper no longer rewrites fail loudly, not silently.

    bump does not convert git_override(orfs) or
    git_override(openroad, init_submodules = True) into archive_override:
    those migration paths are gone.  A file still carrying them must stop
    the bumper rather than get half-rewritten — which is what makes the
    _expect guards, and not a dated policy check, the safety net.
    """

    HEADER = (
        'module(name = "my-chip", version = "0.0.1")\n'
        'bazel_dep(name = "bazel-orfs")\n'
        "git_override(\n"
        '    module_name = "bazel-orfs",\n'
        '    commit = "old_bazel_orfs_commit",\n'
        '    remote = "https://github.com/The-OpenROAD-Project/bazel-orfs.git",\n'
        ")\n"
    )

    ORFS_ARCHIVE = (
        'bazel_dep(name = "orfs")\n'
        "archive_override(\n"
        '    module_name = "orfs",\n'
        '    integrity = "sha256-OLD=",\n'
        '    strip_prefix = "OpenROAD-flow-scripts-old",\n'
        '    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/archive/old.tar.gz"],\n'
        ")\n"
    )

    def _run_on(self, content):
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.write(content)
        tmp.close()
        try:
            bump.bump(
                tmp.name,
                fetch_commit_fn=mock_fetch_commit,
                fetch_integrity_fn=mock_fetch_integrity,
                fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                fetch_sha256_hex_fn=mock_fetch_sha256_hex,
                fetch_submodule_sha_fn=mock_fetch_submodule_sha,
                fetch_raw_text_fn=mock_fetch_raw_text,
            )
            with open(tmp.name) as f:
                return f.read()
        finally:
            os.unlink(tmp.name)

    def test_legacy_orfs_git_override_raises(self):
        content = (
            self.HEADER + 'bazel_dep(name = "orfs")\n'
            "git_override(\n"
            '    module_name = "orfs",\n'
            '    commit = "old_orfs_commit",\n'
            '    remote = "https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts.git",\n'
            ")\n"
        )
        with self.assertRaises(bump.BumpError) as cm:
            self._run_on(content)
        self.assertIn('archive_override(module_name = "orfs")', str(cm.exception))

    def test_legacy_openroad_git_override_raises(self):
        content = (
            self.HEADER + self.ORFS_ARCHIVE + 'bazel_dep(name = "openroad")\n'
            "git_override(\n"
            '    module_name = "openroad",\n'
            '    commit = "old_openroad_commit",\n'
            "    init_submodules = True,\n"
            '    remote = "https://github.com/The-OpenROAD-Project/OpenROAD.git",\n'
            ")\n"
        )
        with self.assertRaises(bump.BumpError) as cm:
            self._run_on(content)
        self.assertIn('archive_override(module_name = "openroad")', str(cm.exception))

    def test_legacy_openroad_left_untouched_under_ignore(self):
        """--ignore warns; the unrecognized block must not be half-rewritten."""
        content = (
            self.HEADER + self.ORFS_ARCHIVE + 'bazel_dep(name = "openroad")\n'
            "git_override(\n"
            '    module_name = "openroad",\n'
            '    commit = "old_openroad_commit",\n'
            "    init_submodules = True,\n"
            '    remote = "https://github.com/The-OpenROAD-Project/OpenROAD.git",\n'
            ")\n"
        )
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.write(content)
        tmp.close()
        try:
            bump.bump(
                tmp.name,
                fetch_commit_fn=mock_fetch_commit,
                fetch_integrity_fn=mock_fetch_integrity,
                fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                fetch_sha256_hex_fn=mock_fetch_sha256_hex,
                fetch_submodule_sha_fn=mock_fetch_submodule_sha,
                ignore_errors=True,
                fetch_raw_text_fn=mock_fetch_raw_text,
            )
            with open(tmp.name) as f:
                result = f.read()
        finally:
            os.unlink(tmp.name)
        self.assertIn('commit = "old_openroad_commit"', result)
        self.assertIn(BAZEL_ORFS_COMMIT, result)

    def test_refusal_leaves_the_file_byte_identical(self):
        """A refused bump writes nothing at all.

        bump reads MODULE.bazel once and writes it once, at the end, so a
        BumpError from any _expect aborts before the write.  That is why an
        unrecognized shape cannot be half-rewritten, and why no dated
        pre-flight check is needed to protect the file.
        """
        content = (
            self.HEADER + 'bazel_dep(name = "orfs")\n'
            "git_override(\n"
            '    module_name = "orfs",\n'
            '    commit = "old_orfs_commit",\n'
            '    remote = "https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts.git",\n'
            ")\n"
        )
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.write(content)
        tmp.close()
        try:
            with self.assertRaises(bump.BumpError):
                bump.bump(
                    tmp.name,
                    fetch_commit_fn=mock_fetch_commit,
                    fetch_integrity_fn=mock_fetch_integrity,
                    fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                    fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                    fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                    fetch_sha256_hex_fn=mock_fetch_sha256_hex,
                    fetch_submodule_sha_fn=mock_fetch_submodule_sha,
                    fetch_raw_text_fn=mock_fetch_raw_text,
                )
            with open(tmp.name) as f:
                self.assertEqual(f.read(), content)
        finally:
            os.unlink(tmp.name)


class TestYosysAlreadyPinnedWithExtraAttrs(unittest.TestCase):
    """A yosys pin already at the picked BCR version must be a no-op.

    OpenROAD's line carries a trailing ``dev_dependency = True``; the old
    exact-string already-pinned fallback didn't match it and raised a
    spurious BumpError whenever the version didn't change.
    """

    def test_no_error_when_pinned_with_dev_dependency(self):
        content = (
            'module(name = "my-chip", version = "0.0.1")\n'
            'bazel_dep(name = "bazel-orfs")\n'
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            '    commit = "old",\n'
            '    remote = "https://github.com/The-OpenROAD-Project/bazel-orfs.git",\n'
            ")\n"
            'bazel_dep(name = "orfs")\n'
            "archive_override(\n"
            '    module_name = "orfs",\n'
            '    integrity = "sha256-OLD=",\n'
            '    strip_prefix = "OpenROAD-flow-scripts-old",\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/archive/old.tar.gz"],\n'
            ")\n"
            f'bazel_dep(name = "yosys", version = "{EXPECTED_YOSYS_BCR_VERSION}", '
            "dev_dependency = True)\n"
        )
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.write(content)
        tmp.close()
        try:
            bump.bump(
                tmp.name,
                fetch_commit_fn=mock_fetch_commit,
                fetch_integrity_fn=mock_fetch_integrity,
                fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                fetch_sha256_hex_fn=mock_fetch_sha256_hex,
                fetch_submodule_sha_fn=mock_fetch_submodule_sha,
                fetch_raw_text_fn=mock_fetch_raw_text,
            )
            with open(tmp.name) as f:
                result = f.read()
            self.assertIn(
                f'bazel_dep(name = "yosys", version = "{EXPECTED_YOSYS_BCR_VERSION}", '
                "dev_dependency = True)",
                result,
            )
        finally:
            os.unlink(tmp.name)


class TestIgnoreModeWarnsAndContinues(unittest.TestCase):
    """--ignore: missing blocks become warnings, recognizable parts still update."""

    def test_missing_orfs_block_warns_and_updates_bazel_orfs(self):
        content = (
            'module(name = "my-chip", version = "0.0.1")\n'
            'bazel_dep(name = "bazel-orfs")\n'
            "git_override(\n"
            '    module_name = "bazel-orfs",\n'
            '    commit = "old_bazel_orfs_commit",\n'
            '    remote = "https://github.com/The-OpenROAD-Project/bazel-orfs.git",\n'
            ")\n"
            'bazel_dep(name = "orfs")\n'  # orfs lacks a git_override block
        )
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".MODULE.bazel", delete=False
        )
        tmp.write(content)
        tmp.close()
        try:
            # Captures warnings via stderr; primary check is no exception.
            bump.bump(
                tmp.name,
                fetch_commit_fn=mock_fetch_commit,
                fetch_integrity_fn=mock_fetch_integrity,
                fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                ignore_errors=True,
                fetch_raw_text_fn=mock_fetch_raw_text,
            )
            with open(tmp.name) as f:
                result = f.read()
            # bazel-orfs was bumped; orfs left as-is.
            self.assertIn(BAZEL_ORFS_COMMIT, result)
            self.assertNotIn("old_bazel_orfs_commit", result)
        finally:
            os.unlink(tmp.name)


class TestCheckYosysAbcPair(unittest.TestCase):
    """Cover check_yosys_abc_pair — lockstep guard for downstream MODULE.bazel.

    YosysHQ/yosys's abc submodule pins a specific abc revision per yosys
    release; mixing an unrelated abc override has caused real synthesis
    quality regressions, so the bumper treats it as a hard error.
    """

    def test_neither_declared_is_ok(self):
        ok, msg = bump.check_yosys_abc_pair('module(name = "x")\n')
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_only_yosys_is_ok_with_skip_note(self):
        content = 'bazel_dep(name = "yosys", version = "0.63")\n'
        ok, msg = bump.check_yosys_abc_pair(content)
        self.assertTrue(ok)
        self.assertIn("only one of yosys/abc", msg)

    def test_only_abc_is_ok_with_skip_note(self):
        content = 'bazel_dep(name = "abc", version = "0.62-yosyshq")\n'
        ok, msg = bump.check_yosys_abc_pair(content)
        self.assertTrue(ok)
        self.assertIn("only one of yosys/abc", msg)

    def test_matched_pair_is_ok(self):
        content = (
            'bazel_dep(name = "yosys", version = "0.62")\n'
            'bazel_dep(name = "abc", version = "0.62-yosyshq")\n'
        )
        ok, msg = bump.check_yosys_abc_pair(content)
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_yosys_bcr_suffix_reduces_to_series(self):
        # 0.62.bcr.2 must collapse to series 0.62 -> abc 0.62-yosyshq.
        content = (
            'bazel_dep(name = "yosys", version = "0.62.bcr.2")\n'
            'bazel_dep(name = "abc", version = "0.62-yosyshq")\n'
        )
        ok, msg = bump.check_yosys_abc_pair(content)
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_mismatched_pair_fails_with_hint(self):
        content = (
            'bazel_dep(name = "yosys", version = "0.64")\n'
            'bazel_dep(name = "abc", version = "0.62-yosyshq")\n'
        )
        ok, msg = bump.check_yosys_abc_pair(content)
        self.assertFalse(ok)
        self.assertIn("expects abc", msg)
        self.assertIn("'0.64-yosyshq.bcr.2'", msg)
        self.assertIn("'0.62-yosyshq'", msg)

    def test_yosys_version_without_bcr_abc_fails_as_unknown_series(self):
        # yosys 0.63 is on BCR but no matching abc is — the table omits 0.63
        # deliberately, so the check yields the 'no known pairing' error
        # rather than a misleading 'expected 0.63-yosyshq' suggestion.
        content = (
            'bazel_dep(name = "yosys", version = "0.63")\n'
            'bazel_dep(name = "abc", version = "0.64-yosyshq.bcr.1")\n'
        )
        ok, msg = bump.check_yosys_abc_pair(content)
        self.assertFalse(ok)
        self.assertIn("no known abc pairing", msg)

    def test_unknown_yosys_series_fails(self):
        content = (
            'bazel_dep(name = "yosys", version = "9.99")\n'
            'bazel_dep(name = "abc", version = "9.99-yosyshq")\n'
        )
        ok, msg = bump.check_yosys_abc_pair(content)
        self.assertFalse(ok)
        self.assertIn("no known abc pairing", msg)
        self.assertIn("YOSYS_ABC_PAIRS", msg)

    def test_abc_via_single_version_override_is_read(self):
        # downstream sometimes overrides via single_version_override.
        content = (
            'bazel_dep(name = "yosys", version = "0.62")\n'
            'bazel_dep(name = "abc")\n'
            "single_version_override(\n"
            '    module_name = "abc",\n'
            '    version = "0.62-yosyshq",\n'
            ")\n"
        )
        ok, msg = bump.check_yosys_abc_pair(content)
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_single_version_override_paren_in_patch_cmds_does_not_confuse_parser(self):
        # A patch_cmds triple-quoted string can contain ')' on its own line;
        # the parser must only treat ')' at column 0 as block end.
        content = (
            'bazel_dep(name = "yosys", version = "0.62")\n'
            'bazel_dep(name = "abc")\n'
            "single_version_override(\n"
            '    module_name = "abc",\n'
            '    version = "0.62-yosyshq",\n'
            '    patch_cmds = ["""sed -i \'s/foo(.*)/foo()/g\' file"""],\n'
            ")\n"
        )
        ok, msg = bump.check_yosys_abc_pair(content)
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_single_version_override_for_other_module_ignored(self):
        # An override on yosys (not abc) must not be picked up as abc's pin.
        content = (
            'bazel_dep(name = "yosys", version = "0.62")\n'
            "single_version_override(\n"
            '    module_name = "yosys",\n'
            '    version = "0.62",\n'
            ")\n"
        )
        ok, msg = bump.check_yosys_abc_pair(content)
        # yosys declared, abc not -> ok with skip note.
        self.assertTrue(ok)
        self.assertIn("only one of yosys/abc", msg)


class TestReadModuleHelpers(unittest.TestCase):
    """Cover the small parsing helpers feeding check_yosys_abc_pair."""

    def test_read_bazel_dep_version_basic(self):
        content = 'bazel_dep(name = "yosys", version = "0.63")\n'
        self.assertEqual(bump._read_bazel_dep_version(content, "yosys"), "0.63")

    def test_read_bazel_dep_version_missing(self):
        self.assertIsNone(bump._read_bazel_dep_version("", "yosys"))

    def test_read_bazel_dep_version_multiline(self):
        content = (
            "bazel_dep(\n" '    name = "yosys",\n' '    version = "0.62.bcr.2",\n' ")\n"
        )
        self.assertEqual(
            bump._read_bazel_dep_version(content, "yosys"),
            "0.62.bcr.2",
        )

    def test_read_bazel_dep_version_does_not_match_substring_module_name(self):
        # "yosys" must not match "yosys-slang".
        content = 'bazel_dep(name = "yosys-slang", version = "0.1")\n'
        self.assertIsNone(bump._read_bazel_dep_version(content, "yosys"))

    def test_read_single_version_override_basic(self):
        content = (
            "single_version_override(\n"
            '    module_name = "abc",\n'
            '    version = "0.65-yosyshq",\n'
            ")\n"
        )
        self.assertEqual(
            bump._read_single_version_override(content, "abc"),
            "0.65-yosyshq",
        )

    def test_read_single_version_override_missing(self):
        self.assertIsNone(bump._read_single_version_override("", "abc"))

    def test_yosys_major_minor_strips_bcr_suffix(self):
        self.assertEqual(bump._yosys_major_minor("0.62.bcr.2"), "0.62")

    def test_yosys_major_minor_plain(self):
        self.assertEqual(bump._yosys_major_minor("0.65"), "0.65")

    def test_yosys_major_minor_bad_input(self):
        self.assertIsNone(bump._yosys_major_minor("not-a-version"))


class TestOpenstaPath(unittest.TestCase):
    """OpenSTA is vendored where the pinned OpenROAD carries it.

    OpenROAD moved src/ to openroad/, OpenSTA with it: a commit carries
    exactly one of openroad/sta and src/sta.
    """

    def resolve(self, shas):
        return bump._resolve_openroad_archives(
            OPENROAD_COMMIT,
            lambda _url: MOCK_INTEGRITY,
            lambda _url: MOCK_SUB_SHA256_HEX,
            lambda _repo, _commit, path: shas.get(path),
        )

    def test_openroad_sta(self):
        _, subs = self.resolve({"openroad/sta": "sta_sha"})
        self.assertEqual([(s[0], s[2]) for s in subs], [("openroad/sta", "sta_sha")])

    def test_src_sta(self):
        _, subs = self.resolve({"src/sta": "sta_sha"})
        self.assertEqual([(s[0], s[2]) for s in subs], [("src/sta", "sta_sha")])

    def test_no_opensta_stops(self):
        with self.assertRaisesRegex(RuntimeError, "OpenSTA"):
            self.resolve({})


class TestOpenroadSubmoduleVendoring(unittest.TestCase):
    """archive_override(openroad) + curl-and-extract submodule patch_cmds.

    archive_override avoids the non-atomic submodule-fetch bug (where an
    interrupted git fetch leaves empty ``src/sta/`` and Bazel reuses the
    broken state), at the cost of vendoring OpenSTA / abc / slang-elab from
    their own GitHub auto-archives — which bump regenerates every time.
    """

    def setUp(self):
        self.content = apply_bump("self.MODULE.bazel")
        span = bump.find_archive_override_block(self.content, "openroad")
        self.assertIsNotNone(span, "openroad must end up as archive_override")
        self.block = self.content[span[0] : span[1]]

    def test_no_git_override_emitted(self):
        self.assertIsNone(
            bump.find_git_override_block(self.content, "openroad"),
            "openroad must stay an archive_override",
        )

    def test_parent_url_uses_github_archive(self):
        self.assertIn(
            f"https://github.com/The-OpenROAD-Project/OpenROAD/archive/{OPENROAD_COMMIT}.tar.gz",
            self.block,
        )

    def test_parent_strip_prefix(self):
        self.assertIn(f'strip_prefix = "OpenROAD-{OPENROAD_COMMIT}"', self.block)

    def test_parent_integrity(self):
        self.assertIn(f'integrity = "{MOCK_INTEGRITY}"', self.block)

    def test_patch_cmds_vendors_opensta(self):
        sta_sha = OPENROAD_SUBMODULE_SHAS["src/sta"]
        self.assertIn(
            f"https://github.com/The-OpenROAD-Project/OpenSTA/archive/{sta_sha}.tar.gz",
            self.block,
        )
        # sha256sum -c verification line.
        self.assertIn(MOCK_SUB_SHA256_HEX, self.block)
        # Extracted into the empty src/sta/ directory left by the parent.
        self.assertIn("-C src/sta", self.block)

    def test_patch_cmds_vendors_abc(self):
        abc_sha = OPENROAD_SUBMODULE_SHAS["third-party/abc"]
        self.assertIn(
            f"https://github.com/The-OpenROAD-Project/abc/archive/{abc_sha}.tar.gz",
            self.block,
        )
        self.assertIn("-C third-party/abc", self.block)

    def test_curl_has_retry(self):
        # --retry guards against transient network blips during fetch.
        self.assertIn("--retry 5", self.block)
        # --retry-connrefused is curl 7.52 (2016).
        self.assertIn("--retry-connrefused", self.block)

    def test_curl_flags_reach_old_hosts(self):
        # patch_cmds run in the host shell, so a flag newer than the distro's
        # curl is a hard fetch failure, not a degraded fetch.
        # --retry-all-errors is curl 7.71 (2020); RHEL 8 ships 7.61.
        # The fixture this rewrites still carries the old flag, so this also
        # proves the regenerated block replaces it rather than preserving it.
        self.assertNotIn("--retry-all-errors", self.block)

    def test_existing_patches_preserved(self):
        self.assertIn(
            "//patches:openroad-10384-example.patch",
            self.block,
        )
        self.assertIn("patch_strip = 1", self.block)

    def test_old_commit_gone(self):
        self.assertNotIn("old_openroad_commit", self.content)


class TestQtBazelRemoved(unittest.TestCase):
    """A consumer's qt-bazel override goes: bazel-orfs's OpenROAD builds no Qt."""

    def test_downstream_override_removed(self):
        content = apply_bump("downstream.MODULE.bazel")
        self.assertFalse(bump.has_bazel_dep(content, "qt-bazel"))
        self.assertIsNone(bump.find_git_override_block(content, "qt-bazel"))
        self.assertNotIn("old_qt_commit", content)
        # Everything around it stays.
        self.assertTrue(bump.has_bazel_dep(content, "openroad"))
        self.assertIn("orfs_repositories", content)

    def test_remove_leaves_neighbours(self):
        content = (
            'bazel_dep(name = "a")\n'
            "\n"
            'bazel_dep(name = "qt-bazel")\n'
            "git_override(\n"
            '    module_name = "qt-bazel",\n'
            '    commit = "c",\n'
            '    remote = "https://example.invalid/qt",\n'
            ")\n"
            "\n"
            'bazel_dep(name = "b")\n'
        )
        self.assertEqual(
            bump.remove_qt_bazel(content),
            'bazel_dep(name = "a")\n\nbazel_dep(name = "b")\n',
        )

    def test_openroad_keeps_its_own_qt(self):
        """OpenROAD's repository builds its Qt GUI; its pin is bumped."""
        content = apply_bump("openroad.MODULE.bazel")
        self.assertTrue(bump.has_bazel_dep(content, "qt-bazel"))
        self.assertNotIn("old_qt_commit", content)


class TestOpenroadPreservesAbsentPatches(unittest.TestCase):
    """downstream.MODULE.bazel has no openroad patches — none must appear."""

    def setUp(self):
        self.content = apply_bump("downstream.MODULE.bazel")
        span = bump.find_archive_override_block(self.content, "openroad")
        self.assertIsNotNone(span)
        self.block = self.content[span[0] : span[1]]

    def test_no_patches_attribute(self):
        self.assertNotIn("patches = [", self.block)
        self.assertNotIn("patch_strip", self.block)


class TestOpenroadOverrideKeepsConsumerComments(unittest.TestCase):
    """A bump leaves the comments in a consumer's openroad override in place.

    The header above patch_cmds is the bump's own and names the OpenSTA
    path the commit vendors; every other comment stays with the entry it
    sits above, or at the end of the list it closes.
    """

    STA_PATCH = (
        "--- a/openroad/sta/x.cc\n+++ b/openroad/sta/x.cc\n@@ -1 +1 @@\n-a\n+b\n"
    )
    TOP_PATCH = (
        "--- a/openroad/rsz/y.cc\n+++ b/openroad/rsz/y.cc\n@@ -1 +1 @@\n-c\n+d\n"
    )
    OWNED = {"openroad": ["0001-openroad-fix.patch", "0002-opensta-fix.patch"]}

    def _consumer(self):
        sta = bump._openroad_submodule_patch_cmd(
            "openroad/sta", "The-OpenROAD-Project/OpenSTA", "stasha", "f" * 64
        )
        b64 = base64.b64encode(self.STA_PATCH.encode()).decode()
        return f"""bazel_dep(name = "openroad")
archive_override(
    module_name = "openroad",
    integrity = "sha256-OLD=",
    # GitHub /archive/<sha>.tar.gz tarballs don't carry submodules,
    # so vendor openroad/sta (OpenSTA) and the other submodules from their own
    # GitHub auto-archives at the SHAs OpenROAD's .gitmodules pins
    # to.  sha256sum -c verifies each tarball since patch_cmds bytes
    # aren't covered by archive_override's integrity.  Regenerated
    # by bump.py on every commit bump; do not edit by hand.
    patch_cmds = [
        {sta!r},
        # Speeds up the timing model search.
        # Extracted from //bazel-orfs-patches:0002-opensta-fix.patch
        "echo {b64} | base64 -d | patch -p1",
        # Extracted from //patches:site-sta.patch
        "echo {b64} | base64 -d | patch -p1",
    ],
    patch_strip = 1,
    patches = [
        # bazel-orfs' own carries.
        "//bazel-orfs-patches:0001-openroad-fix.patch",
        # The site's own carry.
        "//patches:site.patch",
        # The end of the list.
    ],
    strip_prefix = "OpenROAD-oldsha",
    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD/archive/oldsha.tar.gz"],
)
"""

    def _bump(self, content):
        content, _ = bump.reconcile_patch_labels(content, self.OWNED)
        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws)
        os.makedirs(os.path.join(ws, "patches"))
        with open(os.path.join(ws, "patches", "site.patch"), "w") as fh:
            fh.write(self.TOP_PATCH)
        with open(os.path.join(ws, "patches", "site-sta.patch"), "w") as fh:
            fh.write(self.STA_PATCH)
        return bump.update_openroad_archive_override(
            content,
            "newsha",
            fetch_integrity_fn=lambda _url: "sha256-PARENT=",
            fetch_sha256_hex_fn=lambda _url: "f" * 64,
            fetch_submodule_sha_fn=lambda _repo, _commit, path: (
                "stasha" if path == "openroad/sta" else None
            ),
            workspace_dir=ws,
            staged_patches={
                "bazel-orfs-patches/0001-openroad-fix.patch": self.TOP_PATCH,
                "bazel-orfs-patches/0002-opensta-fix.patch": self.STA_PATCH,
            },
        )

    def _list(self, block, name):
        start = block.index(f"    {name} = [\n")
        return block[start : block.index("\n    ]", start)]

    def test_header_names_the_vendored_opensta_path(self):
        out = self._bump(self._consumer())
        self.assertEqual(out.count("# so vendor openroad/sta (OpenSTA)"), 1)
        self.assertNotIn("src/sta", out)

    def test_header_is_not_copied(self):
        out = self._bump(self._consumer())
        self.assertEqual(out.count("vendor"), 1)
        self.assertNotIn("vendor", self._list(out, "patch_cmds"))

    def test_comments_stay_with_their_entries(self):
        out = self._bump(self._consumer())
        self.assertIn(
            "        # Speeds up the timing model search.\n"
            "        # Extracted from //bazel-orfs-patches:0002-opensta-fix.patch\n",
            self._list(out, "patch_cmds"),
        )
        self.assertIn(
            "        # bazel-orfs' own carries.\n"
            '        "//bazel-orfs-patches:0001-openroad-fix.patch",\n'
            "        # The site's own carry.\n"
            '        "//patches:site.patch",\n'
            "        # The end of the list.",
            self._list(out, "patches"),
        )

    def test_rebump_is_a_fixed_point(self):
        once = self._bump(self._consumer())
        self.assertEqual(self._bump(once), once)


class TestUpdateOpenroadArchiveOverride(unittest.TestCase):
    """Direct unit test of the conversion function — no bump() orchestration."""

    def _stub_integrity(self, _url):
        return "sha256-PARENT="

    def _stub_sha256(self, _url):
        return "f" * 64

    def _stub_submodule_sha(self, _parent_repo, _parent_commit, path):
        return {
            "src/sta": "stasha",
            "third-party/abc": "abcsha",
            "third-party/slang-elab": "slangsha",
        }.get(path)

    def test_legacy_git_override_is_not_rewritten(self):
        """git_override(openroad) is outside the window: left for _expect."""
        content = (
            "git_override(\n"
            '    module_name = "openroad",\n'
            '    commit = "oldsha",\n'
            "    init_submodules = True,\n"
            '    remote = "https://github.com/The-OpenROAD-Project/OpenROAD.git",\n'
            ")\n"
        )
        self.assertEqual(
            bump.update_openroad_archive_override(
                content,
                "newsha",
                fetch_integrity_fn=self._stub_integrity,
                fetch_sha256_hex_fn=self._stub_sha256,
                fetch_submodule_sha_fn=self._stub_submodule_sha,
            ),
            content,
        )

    def test_regenerates_archive_override(self):
        content = (
            "archive_override(\n"
            '    module_name = "openroad",\n'
            '    integrity = "sha256-OLD=",\n'
            "    patch_cmds = [\n"
            '        "curl -sSfL ... tar xzf ...",\n'
            "    ],\n"
            '    strip_prefix = "OpenROAD-oldsha",\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD/archive/oldsha.tar.gz"],\n'
            ")\n"
        )
        result = bump.update_openroad_archive_override(
            content,
            "newsha",
            fetch_integrity_fn=self._stub_integrity,
            fetch_sha256_hex_fn=self._stub_sha256,
            fetch_submodule_sha_fn=self._stub_submodule_sha,
        )
        self.assertIn("archive_override(", result)
        self.assertNotIn("git_override(", result)
        self.assertIn(
            "https://github.com/The-OpenROAD-Project/OpenROAD/archive/newsha.tar.gz",
            result,
        )
        self.assertIn("OpenSTA/archive/stasha.tar.gz", result)
        self.assertIn("abc/archive/abcsha.tar.gz", result)
        self.assertIn('integrity = "sha256-PARENT="', result)

    def test_no_op_when_openroad_absent(self):
        content = 'bazel_dep(name = "yosys", version = "0.63")\n'
        result = bump.update_openroad_archive_override(
            content,
            "newsha",
            fetch_integrity_fn=self._stub_integrity,
            fetch_sha256_hex_fn=self._stub_sha256,
            fetch_submodule_sha_fn=self._stub_submodule_sha,
        )
        self.assertEqual(result, content)

    def test_updates_existing_archive_override(self):
        # Pre-existing archive_override — must be regenerated against new commit.
        content = (
            "archive_override(\n"
            '    module_name = "openroad",\n'
            '    integrity = "sha256-OLD=",\n'
            "    patch_cmds = [\n"
            '        "curl -sSfL ... tar xzf ...",\n'
            "    ],\n"
            '    strip_prefix = "OpenROAD-oldsha",\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD/archive/oldsha.tar.gz"],\n'
            ")\n"
        )
        result = bump.update_openroad_archive_override(
            content,
            "newsha",
            fetch_integrity_fn=self._stub_integrity,
            fetch_sha256_hex_fn=self._stub_sha256,
            fetch_submodule_sha_fn=self._stub_submodule_sha,
        )
        self.assertIn("newsha.tar.gz", result)
        self.assertNotIn("oldsha", result)
        self.assertIn("stasha", result)
        self.assertIn("abcsha", result)

    def test_preserves_patches(self):
        content = (
            "archive_override(\n"
            '    module_name = "openroad",\n'
            '    integrity = "sha256-OLD=",\n'
            "    patch_strip = 1,\n"
            "    patches = [\n"
            '        "//patches:openroad-foo.patch",\n'
            "    ],\n"
            '    strip_prefix = "OpenROAD-old",\n'
            '    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD/archive/old.tar.gz"],\n'
            ")\n"
        )
        result = bump.update_openroad_archive_override(
            content,
            "new",
            fetch_integrity_fn=self._stub_integrity,
            fetch_sha256_hex_fn=self._stub_sha256,
            fetch_submodule_sha_fn=self._stub_submodule_sha,
        )
        self.assertIn("//patches:openroad-foo.patch", result)
        self.assertIn("patch_strip = 1", result)


class TestOpenroadOnSvElab(unittest.TestCase):
    """OpenROAD replaced third-party/slang-elab with third-party/sv-elab.

    A bump onto ORFS's OpenROAD pin may land on either side of that change:
    slang-elab is vendored, with its sed lines, only while the commit has
    it.  sv-elab itself comes from the BCR, and the bump leaves it alone.
    """

    OPENROAD_BLOCK = (
        "archive_override(\n"
        '    module_name = "openroad",\n'
        '    integrity = "sha256-OLD=",\n'
        "    patch_cmds = [\n"
        '        "curl -sSfL ... tar xzf ...",\n'
        "    ],\n"
        '    strip_prefix = "OpenROAD-oldsha",\n'
        '    urls = ["https://github.com/The-OpenROAD-Project/OpenROAD/archive/oldsha.tar.gz"],\n'
        ")\n"
    )
    SV_ELAB_BLOCK = (
        'bazel_dep(name = "sv-elab", version = "2026-10-29")\n'
        "single_version_override(\n"
        '    module_name = "sv-elab",\n'
        "    patch_strip = 1,\n"
        '    patches = ["//patches:sv-elab-0001-redefinition-shares-wire.patch"],\n'
        '    version = "2026-10-29",\n'
        ")\n"
    )

    def _integrity(self, url):
        return "sha256-ELAB=" if "sv-elab" in url else "sha256-PARENT="

    def _sha256(self, _url):
        return "f" * 64

    def _on_sv_elab(self, _parent_repo, _parent_commit, path):
        return {
            "src/sta": "stasha",
            "third-party/abc": "abcsha",
            "third-party/sv-elab": "elabsha",
        }.get(path)

    def _on_slang_elab(self, _parent_repo, _parent_commit, path):
        return {
            "src/sta": "stasha",
            "third-party/abc": "abcsha",
            "third-party/slang-elab": "slangsha",
        }.get(path)

    def _openroad(self, submodule_sha):
        return bump.update_openroad_archive_override(
            self.OPENROAD_BLOCK,
            "newsha",
            fetch_integrity_fn=self._integrity,
            fetch_sha256_hex_fn=self._sha256,
            fetch_submodule_sha_fn=submodule_sha,
        )

    def test_openroad_on_sv_elab_vendors_no_frontend(self):
        result = self._openroad(self._on_sv_elab)
        self.assertIn("OpenSTA/archive/stasha.tar.gz", result)
        self.assertIn("abc/archive/abcsha.tar.gz", result)
        self.assertNotIn("slang-elab", result)
        self.assertNotIn("sv-elab", result)
        self.assertNotIn("@sv-lang", result)
        self.assertNotIn("fmt/format.h", result)

    def test_openroad_on_slang_elab_keeps_vendoring_it(self):
        result = self._openroad(self._on_slang_elab)
        self.assertIn("yosys-slang/archive/slangsha.tar.gz", result)
        self.assertIn("@sv-lang//:libsvlang", result)
        self.assertIn("fmt/format.h", result)

    def test_missing_required_submodule_is_an_error(self):
        def no_sta(parent_repo, parent_commit, path):
            if path == "src/sta":
                return None
            return self._on_sv_elab(parent_repo, parent_commit, path)

        with self.assertRaises(RuntimeError):
            self._openroad(no_sta)

    def test_openroad_without_abc_submodule_vendors_no_abc(self):
        # OpenROAD dropped third-party/abc with its CMake build.
        def no_abc(parent_repo, parent_commit, path):
            if path == "third-party/abc":
                return None
            return self._on_sv_elab(parent_repo, parent_commit, path)

        result = self._openroad(no_abc)
        self.assertIn("OpenSTA/archive/stasha.tar.gz", result)
        self.assertNotIn("third-party/abc", result)

    def test_bump_leaves_a_bcr_sv_elab_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            module = os.path.join(tmp, "MODULE.bazel")
            with open(module, "w") as f:
                f.write(
                    'module(name = "bazel-orfs")\n'
                    'bazel_dep(name = "orfs")\n'
                    'bazel_dep(name = "openroad")\n'
                    + self.OPENROAD_BLOCK
                    + self.SV_ELAB_BLOCK
                )
            bump.bump(
                module,
                fetch_commit_fn=mock_fetch_commit,
                fetch_integrity_fn=self._integrity,
                fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
                fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
                fetch_bcr_versions_fn=mock_fetch_bcr_versions,
                fetch_sha256_hex_fn=self._sha256,
                fetch_submodule_sha_fn=self._on_sv_elab,
                ignore_errors=True,
            )
            with open(module) as f:
                content = f.read()
        self.assertIn(f"OpenROAD/archive/{OPENROAD_COMMIT}.tar.gz", content)
        self.assertIn(self.SV_ELAB_BLOCK, content)


class TestExtractPatchCmds(unittest.TestCase):
    def test_comment_between_commands_is_not_a_command(self):
        block = (
            "archive_override(\n"
            "    patch_cmds = [\n"
            '        "echo one",\n'
            '        # a phrase, "N unconstrained input ports", in a comment\n'
            '        "echo two",\n'
            "    ],\n"
            ")\n"
        )
        self.assertEqual(bump._extract_patch_cmds(block), ["echo one", "echo two"])

    def test_bracket_inside_a_command_does_not_end_the_list(self):
        block = (
            "archive_override(\n"
            "    patch_cmds = [\n"
            '        "sed -i \'s|copts = [\\"x\\"], |b|\' f",\n'
            '        "echo two",\n'
            "    ],\n"
            ")\n"
        )
        self.assertEqual(len(bump._extract_patch_cmds(block)), 2)


class PatchSyncTest(unittest.TestCase):
    """bazel-orfs' patches are carried as files in each consumer's tree."""

    BAZEL_ORFS_MODULE = """
bazel_dep(name = "openroad")
archive_override(
    module_name = "openroad",
    patch_strip = 1,
    patches = [
        "//patches:0001-openroad-example.patch",
        "//patches:0002-openroad-openroad-lib-public.patch",
    ],
    strip_prefix = "OpenROAD-pinned_openroad_eee555",
    urls = ["https://example.invalid/openroad.tar.gz"],
)

bazel_dep(name = "sv-elab", version = "2026-10-29")
single_version_override(
    module_name = "sv-elab",
    patch_strip = 1,
    patches = ["//patches:sv-elab-0001-redefinition-shares-wire.patch"],
)
"""

    def _reader(self, d):
        return lambda path: bump.read_local_text(d, path)

    def _owned(self, d):
        return bump.bazel_orfs_owned_patches(self._reader(d)("MODULE.bazel"))

    def _bazel_orfs_dir(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        os.makedirs(os.path.join(d, "patches"))
        with open(os.path.join(d, "MODULE.bazel"), "w") as fh:
            fh.write(self.BAZEL_ORFS_MODULE)
        for name in (
            "0001-openroad-example.patch",
            "0002-openroad-openroad-lib-public.patch",
            "sv-elab-0001-redefinition-shares-wire.patch",
            "0099-unreferenced.patch",
        ):
            with open(os.path.join(d, "patches", name), "w") as fh:
                fh.write(f"--- a/{name}\n")
        return d

    def test_owned_patches_span_every_override_shape(self):
        d = self._bazel_orfs_dir()
        owned = self._owned(d)
        self.assertEqual(
            owned,
            {
                "openroad": [
                    "0001-openroad-example.patch",
                    "0002-openroad-openroad-lib-public.patch",
                ],
                "sv-elab": ["sv-elab-0001-redefinition-shares-wire.patch"],
            },
        )

    def test_write_patches_copies_only_what_is_applied(self):
        d = self._bazel_orfs_dir()
        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws)
        bump.write_patches(ws, bump.stage_patches(self._reader(d), self._owned(d)))
        dst = os.path.join(ws, bump.BAZEL_ORFS_PATCHES_DIR)
        self.assertEqual(
            sorted(f for f in os.listdir(dst) if f.endswith(".patch")),
            [
                "0001-openroad-example.patch",
                "0002-openroad-openroad-lib-public.patch",
                "sv-elab-0001-redefinition-shares-wire.patch",
            ],
        )
        self.assertTrue(os.path.exists(os.path.join(dst, "BUILD.bazel")))

    def test_write_patches_prunes_a_patch_that_reached_upstream(self):
        d = self._bazel_orfs_dir()
        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws)
        dst = os.path.join(ws, bump.BAZEL_ORFS_PATCHES_DIR)
        os.makedirs(dst)
        stale = os.path.join(dst, "0050-orfs-set-rc-tcl-load.patch")
        with open(stale, "w") as fh:
            fh.write("carried by an older bump\n")
        bump.write_patches(ws, bump.stage_patches(self._reader(d), self._owned(d)))
        self.assertFalse(os.path.exists(stale))

    def test_stage_patches_refuses_an_applied_patch_it_cannot_find(self):
        d = self._bazel_orfs_dir()
        os.remove(os.path.join(d, "patches", "0001-openroad-example.patch"))
        with self.assertRaisesRegex(bump.BumpError, "0001-openroad-example.patch"):
            bump.stage_patches(self._reader(d), self._owned(d))

    def test_bump_syncs_the_patches_of_the_commit_it_pins(self):
        pinned = mock_fetch_commit(bump.BAZEL_ORFS_REPO, "main")
        module = """
bazel_dep(name = "openroad")
archive_override(
    module_name = "openroad",
    patches = ["//patches:0182-openroad-new-at-the-pin.patch"],
    strip_prefix = "OpenROAD-pinned_openroad_eee555",
    urls = ["https://example.invalid/openroad.tar.gz"],
)
""" + PINNED_ORFS_SOURCE_TAG
        reads = []

        def raw_text(repo, ref, path):
            if repo == bump.BAZEL_ORFS_REPO:
                reads.append((ref, path))
                if path == "MODULE.bazel":
                    return module
                if path == "patches/0182-openroad-new-at-the-pin.patch":
                    return "--- a/new\n"
            return mock_fetch_raw_text(repo, ref, path)

        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws)
        shutil.copyfile(
            os.path.join(FIXTURES_DIR, "downstream.MODULE.bazel"),
            os.path.join(ws, "MODULE.bazel"),
        )
        bump.bump(
            os.path.join(ws, "MODULE.bazel"),
            fetch_commit_fn=mock_fetch_commit,
            fetch_integrity_fn=mock_fetch_integrity,
            fetch_orfs_tool_sha_fn=mock_fetch_orfs_tool_sha,
            fetch_yosys_makefile_version_fn=mock_fetch_yosys_makefile_version,
            fetch_bcr_versions_fn=mock_fetch_bcr_versions,
            fetch_sha256_hex_fn=mock_fetch_sha256_hex,
            fetch_submodule_sha_fn=mock_fetch_submodule_sha,
            fetch_raw_text_fn=raw_text,
            workspace_dir=ws,
        )
        with open(os.path.join(ws, "MODULE.bazel")) as fh:
            out = fh.read()
        self.assertIn('"//bazel-orfs-patches:0182-openroad-new-at-the-pin.patch"', out)
        self.assertIn((pinned, "MODULE.bazel"), reads)
        with open(
            os.path.join(
                ws, bump.BAZEL_ORFS_PATCHES_DIR, "0182-openroad-new-at-the-pin.patch"
            )
        ) as fh:
            self.assertEqual(fh.read(), "--- a/new\n")

    def test_owned_patches_include_inlined_submodule_patches(self):
        text = """
bazel_dep(name = "openroad")
archive_override(
    module_name = "openroad",
    patch_cmds = [
        # Extracted from //patches:0145-opensta-a.patch
        "echo AAAA | base64 -d | patch -p1",
        # Extracted from //patches:0230-opensta-b.patch
        "echo BBBB | base64 -d | patch -p1",
    ],
    patches = [
        "//patches:0004-openroad-c.patch",
    ],
)
"""
        self.assertEqual(
            bump.bazel_orfs_owned_patches(text)["openroad"],
            [
                "0145-opensta-a.patch",
                "0230-opensta-b.patch",
                "0004-openroad-c.patch",
            ],
        )

    def test_reconcile_relabels_and_leaves_consumer_patches_alone(self):
        d = self._bazel_orfs_dir()
        owned = self._owned(d)
        consumer = """
bazel_dep(name = "openroad")
archive_override(
    module_name = "openroad",
    patch_strip = 1,
    patches = [
        "//orfs-patches:0001-openroad-example.patch",
        "//orfs-patches:0002-openroad-openroad-lib-public.patch",
        "//orfs-patches:site-specific.patch",
    ],
    urls = ["https://example.invalid/openroad.tar.gz"],
)
"""
        out, changed = bump.reconcile_patch_labels(consumer, owned)
        self.assertEqual(changed, ["openroad"])
        self.assertIn('"//bazel-orfs-patches:0001-openroad-example.patch"', out)
        self.assertIn('"//orfs-patches:site-specific.patch"', out)
        self.assertNotIn('"//orfs-patches:0001-openroad-example.patch"', out)

    def test_reconcile_relabels_a_bcr_module_patch(self):
        owned = self._owned(self._bazel_orfs_dir())
        consumer = """
bazel_dep(name = "sv-elab", version = "2026-10-29")
single_version_override(
    module_name = "sv-elab",
    patch_strip = 1,
    patches = ["//patches:sv-elab-0001-redefinition-shares-wire.patch"],
)
"""
        out, changed = bump.reconcile_patch_labels(consumer, owned)
        self.assertEqual(changed, ["sv-elab"])
        self.assertIn(
            '"//bazel-orfs-patches:sv-elab-0001-redefinition-shares-wire.patch"', out
        )

    def test_reconcile_adds_a_newly_carried_patch(self):
        owned = {"openroad": ["0001-a.patch", "0002-new.patch"]}
        consumer = """
archive_override(
    module_name = "openroad",
    patches = [
        "//bazel-orfs-patches:0001-a.patch",
        "//orfs-patches:mine.patch",
    ],
)
"""
        out, changed = bump.reconcile_patch_labels(consumer, owned)
        self.assertEqual(changed, ["openroad"])
        self.assertIn('"//bazel-orfs-patches:0002-new.patch"', out)
        self.assertIn('"//orfs-patches:mine.patch"', out)

    def test_reconcile_drops_a_patch_bazel_orfs_retired(self):
        owned = {"openroad": ["0001-a.patch", "0003-c.patch"]}
        consumer = """
archive_override(
    module_name = "openroad",
    patches = [
        "//bazel-orfs-patches:0001-a.patch",
        "//bazel-orfs-patches:0002-retired.patch",
        "//bazel-orfs-patches:0003-c.patch",
        "//orfs-patches:mine.patch",
        "//orfs-patches:also-mine.patch",
    ],
)
"""
        out, changed = bump.reconcile_patch_labels(consumer, owned)
        self.assertEqual(changed, ["openroad"])
        self.assertNotIn("0002-retired.patch", out)
        self.assertIn(
            '        "//bazel-orfs-patches:0001-a.patch",\n'
            '        "//bazel-orfs-patches:0003-c.patch",\n'
            '        "//orfs-patches:mine.patch",\n'
            '        "//orfs-patches:also-mine.patch",\n',
            out,
        )

    def test_reconcile_drops_every_patch_when_bazel_orfs_carries_none(self):
        consumer = """
archive_override(
    module_name = "openroad",
    patches = [
        "//bazel-orfs-patches:0002-retired.patch",
        "//orfs-patches:mine.patch",
    ],
)
"""
        out, changed = bump.reconcile_patch_labels(consumer, {})
        self.assertEqual(changed, ["openroad"])
        self.assertNotIn("0002-retired.patch", out)
        self.assertIn('"//orfs-patches:mine.patch"', out)

    def test_reconcile_leaves_a_module_bazel_orfs_never_patched_alone(self):
        consumer = """
archive_override(
    module_name = "orfs",
    patches = ["//orfs-patches:mine.patch"],
)
"""
        out, changed = bump.reconcile_patch_labels(consumer, {})
        self.assertEqual(out, consumer)
        self.assertEqual(changed, [])

    def test_reconcile_is_idempotent(self):
        owned = {"openroad": ["0001-a.patch"]}
        consumer = """
archive_override(
    module_name = "openroad",
    patches = [
        "//bazel-orfs-patches:0001-a.patch",
        "//orfs-patches:mine.patch",
    ],
)
"""
        once, first = bump.reconcile_patch_labels(consumer, owned)
        twice, second = bump.reconcile_patch_labels(once, owned)
        self.assertEqual(once, twice)
        self.assertEqual(second, [])

    def test_reconcile_gives_an_override_without_a_list_one(self):
        d = self._bazel_orfs_dir()
        text = self._reader(d)("MODULE.bazel")
        owned = bump.bazel_orfs_owned_patches(text)
        strips = bump.bazel_orfs_patch_strips(text)
        consumer = """
bazel_dep(name = "sv-elab", version = "2026-10-29")
single_version_override(
    module_name = "sv-elab",
    version = "2026-10-29",
)
"""
        once, first = bump.reconcile_patch_labels(consumer, owned, strips)
        self.assertEqual(first, ["sv-elab"])
        self.assertIn(
            "    patch_strip = 1,\n"
            "    patches = [\n"
            '        "//bazel-orfs-patches:sv-elab-0001-redefinition-shares-wire.patch",\n'
            "    ],\n"
            ")\n",
            once,
        )
        twice, second = bump.reconcile_patch_labels(once, owned, strips)
        self.assertEqual(once, twice)
        self.assertEqual(second, [])


if __name__ == "__main__":
    unittest.main()
