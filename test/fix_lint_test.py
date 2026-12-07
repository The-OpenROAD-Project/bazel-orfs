#!/usr/bin/env python3
"""Unit tests for fix_lint.py."""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fix_lint


class TestLoadBazelignore(unittest.TestCase):
    def _write(self, content):
        f = tempfile.NamedTemporaryFile(mode="w", suffix=".bazelignore", delete=False)
        f.write(content)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_parses_entries(self):
        path = self._write("mock/chisel\ngallery\n")
        self.assertEqual(fix_lint.load_bazelignore(path), {"mock/chisel", "gallery"})

    def test_skips_comments_and_blanks(self):
        path = self._write("# comment\n\nmock/chisel\n")
        self.assertEqual(fix_lint.load_bazelignore(path), {"mock/chisel"})

    def test_strips_trailing_slash(self):
        path = self._write("mock/chisel/\n")
        self.assertEqual(fix_lint.load_bazelignore(path), {"mock/chisel"})

    def test_missing_file_returns_empty(self):
        self.assertEqual(fix_lint.load_bazelignore("/nonexistent"), set())


class TestFindBuildifier(unittest.TestCase):
    """@buildifier_prebuilt//:buildifier changed shape between 6.x and 8.x."""

    def _runfiles(self, relpath):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        tool = os.path.join(root, relpath)
        os.makedirs(os.path.dirname(tool))
        with open(tool, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(tool, 0o755)
        return root, tool

    def test_finds_6x_prebuilt_binary(self):
        root, tool = self._runfiles("buildifier_prebuilt+/buildifier/buildifier")
        self.assertEqual(fix_lint.find_buildifier(root), tool)

    def test_finds_8x_bash_runner(self):
        """8.5.1.4 ships a generated runner, not the binary (PR #862)."""
        root, tool = self._runfiles("buildifier_prebuilt+/buildifier/buildifier.bash")
        self.assertEqual(fix_lint.find_buildifier(root), tool)

    def test_finds_pre_bazel_7_1_tilde_separator(self):
        root, tool = self._runfiles("buildifier_prebuilt~/buildifier/buildifier")
        self.assertEqual(fix_lint.find_buildifier(root), tool)

    def test_missing_buildifier_exits(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        with self.assertRaises(SystemExit):
            fix_lint.find_buildifier(root)


class TestBuildifierEnv(unittest.TestCase):
    def test_anchors_working_directory_at_cwd(self):
        """The 8.x runner chdirs to $BUILD_WORKING_DIRECTORY before running."""
        with mock.patch.dict(os.environ, {"BUILD_WORKING_DIRECTORY": "/elsewhere"}):
            env = fix_lint.buildifier_env()
        self.assertEqual(env["BUILD_WORKING_DIRECTORY"], os.getcwd())


class TestFilterIgnored(unittest.TestCase):
    def test_filters_bazelignored_paths(self):
        """mock/chisel/MODULE.bazel must be excluded (the CI failure from PR #593)."""
        ignored = {"mock/chisel", "gallery"}
        paths = [
            "MODULE.bazel",
            "mock/chisel/MODULE.bazel",
            "gallery/MODULE.bazel",
        ]
        self.assertEqual(fix_lint.filter_ignored(paths, ignored), ["MODULE.bazel"])

    def test_root_module_always_passes(self):
        self.assertEqual(
            fix_lint.filter_ignored(["MODULE.bazel"], {"mock/chisel"}),
            ["MODULE.bazel"],
        )

    def test_empty_ignored_passes_all(self):
        paths = ["MODULE.bazel", "mock/chisel/MODULE.bazel"]
        self.assertEqual(fix_lint.filter_ignored(paths, set()), paths)

    def test_no_paths(self):
        self.assertEqual(fix_lint.filter_ignored([], {"mock/chisel"}), [])

    def test_multiple_ignored_entries(self):
        ignored = {"mock/chisel", "chisel", "lec", "gallery"}
        paths = [
            "MODULE.bazel",
            "mock/chisel/MODULE.bazel",
            "chisel/MODULE.bazel",
            "lec/MODULE.bazel",
            "gallery/MODULE.bazel",
            "verilog/MODULE.bazel",
        ]
        self.assertEqual(
            fix_lint.filter_ignored(paths, ignored),
            ["MODULE.bazel", "verilog/MODULE.bazel"],
        )

    def test_exact_match_filtered(self):
        """A path equal to an ignored prefix (no trailing /) is also filtered."""
        self.assertEqual(fix_lint.filter_ignored(["chisel"], {"chisel"}), [])

    def test_partial_name_not_filtered(self):
        """'chisel2/foo' must NOT be filtered by 'chisel'."""
        self.assertEqual(
            fix_lint.filter_ignored(["chisel2/foo"], {"chisel"}),
            ["chisel2/foo"],
        )


class TestRunBuildifier(unittest.TestCase):
    @mock.patch("fix_lint.subprocess.call", return_value=0)
    @mock.patch("fix_lint.subprocess.check_call")
    def test_formats_and_lints(self, mock_check_call, mock_call):
        fix_lint.run_buildifier("/path/to/buildifier", ["a.bzl", "BUILD"])
        env = fix_lint.buildifier_env()
        mock_check_call.assert_called_once_with(
            ["/path/to/buildifier", "a.bzl", "BUILD"], env=env
        )
        mock_call.assert_called_once_with(
            ["/path/to/buildifier", "-lint", "warn", "a.bzl", "BUILD"], env=env
        )

    @mock.patch("fix_lint.subprocess.call", return_value=4)
    @mock.patch("fix_lint.subprocess.check_call")
    def test_lint_warnings_tolerated(self, _mock_check_call, mock_call):
        """Exit code 4 (lint warnings) should not raise."""
        fix_lint.run_buildifier("/path/to/buildifier", ["a.bzl"])
        mock_call.assert_called_once()

    @mock.patch("fix_lint.subprocess.call", return_value=1)
    @mock.patch("fix_lint.subprocess.check_call")
    def test_lint_error_raises(self, _mock_check_call, mock_call):
        """Non-zero exit codes other than 4 should raise."""
        with self.assertRaises(subprocess.CalledProcessError):
            fix_lint.run_buildifier("/path/to/buildifier", ["a.bzl"])

    @mock.patch("fix_lint.subprocess.check_call")
    def test_no_files_is_noop(self, mock_call):
        fix_lint.run_buildifier("/path/to/buildifier", [])
        mock_call.assert_not_called()


class TestRunBlack(unittest.TestCase):
    @mock.patch("fix_lint.subprocess.check_call")
    def test_formats_python_files(self, mock_call):
        fix_lint.run_black(["a.py", "b.py"])
        mock_call.assert_called_once()
        args, kwargs = mock_call.call_args
        # black from this binary's own dependencies, not the host's PATH
        self.assertEqual(
            args[0], [sys.executable, "-m", "black", "--quiet", "a.py", "b.py"]
        )
        self.assertEqual(kwargs["env"]["PYTHONPATH"], os.pathsep.join(sys.path))

    @mock.patch("fix_lint.subprocess.check_call")
    def test_no_files_is_noop(self, mock_call):
        fix_lint.run_black([])
        mock_call.assert_not_called()

    def test_black_formats_a_file(self):
        """The pinned black, run for real: no host install needed."""
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        path = os.path.join(root, "x.py")
        with open(path, "w") as f:
            f.write('x = {  "a":1,"b" :2 }\n')
        fix_lint.run_black([path])
        with open(path) as f:
            self.assertEqual(f.read(), 'x = {"a": 1, "b": 2}\n')


def _completed(returncode, stdout=b"", stderr=b""):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


class TestGetMergeBase(unittest.TestCase):
    @mock.patch(
        "fix_lint.subprocess.run",
        return_value=_completed(0, b"abc123\n"),
    )
    def test_returns_merge_base(self, _):
        self.assertEqual(fix_lint.get_merge_base(), "abc123")

    @mock.patch(
        "fix_lint.subprocess.run",
        return_value=_completed(
            128, stderr=b"fatal: Not a valid object name origin/main"
        ),
    )
    def test_error_exits(self, _):
        # No guess at a base (HEAD~1 linted only the last commit).
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            with self.assertRaises(SystemExit) as cm:
                fix_lint.get_merge_base()
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("Not a valid object name origin/main", err.getvalue())


def git_repo():
    """A repository with a committed, an untracked and an ignored file."""
    root = tempfile.mkdtemp()
    env = dict(os.environ, HOME=root, GIT_CONFIG_NOSYSTEM="1")

    def git(*args):
        subprocess.run(
            ["git", "-C", root] + list(args),
            check=True,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    git("init", "-q")
    for name, content in (
        ("committed.bzl", ""),
        (".gitignore", "ignored.bzl\n"),
    ):
        with open(os.path.join(root, name), "w") as f:
            f.write(content)
    git("add", ".")
    git(
        "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "x"
    )
    for name in ("untracked.bzl", "ignored.bzl"):
        open(os.path.join(root, name), "w").close()
    return root


class TestChangedFiles(unittest.TestCase):
    def test_includes_files_git_does_not_track_yet(self):
        root = git_repo()
        cwd = os.getcwd()
        os.chdir(root)
        try:
            files = fix_lint.changed_files("HEAD", "*.bzl")
        finally:
            os.chdir(cwd)
        self.assertEqual(files, ["untracked.bzl"])

    @mock.patch(
        "fix_lint.subprocess.run",
        return_value=_completed(0, b"a.bzl\nBUILD\n"),
    )
    def test_returns_changed_files(self, _):
        self.assertEqual(
            fix_lint.changed_files("abc", "*.bzl", "BUILD"),
            ["a.bzl", "BUILD"],
        )

    @mock.patch(
        "fix_lint.subprocess.run",
        return_value=_completed(128, stderr=b"fatal: bad revision 'abc'"),
    )
    def test_error_exits(self, _):
        # Not an empty list: that formatted nothing and passed.
        with mock.patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as cm:
                fix_lint.changed_files("abc", "*.bzl")
        self.assertEqual(cm.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
