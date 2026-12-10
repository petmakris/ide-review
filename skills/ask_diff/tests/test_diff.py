import pytest
from skills.ask_diff.diff import parse_unified_diff, FileChange, Hunk, Line


def test_parse_empty_diff_returns_empty_list():
    assert parse_unified_diff("") == []


def test_parse_single_file_single_hunk():
    diff = """diff --git a/src/foo.py b/src/foo.py
index abc..def 100644
--- a/src/foo.py
+++ b/src/foo.py
@@ -1,3 +1,4 @@
 def existing():
     pass
+def new():
+    return 1
"""
    files = parse_unified_diff(diff)
    assert len(files) == 1
    assert files[0].path == "src/foo.py"
    assert len(files[0].hunks) == 1
    h = files[0].hunks[0]
    assert h.old_start == 1 and h.old_lines == 3
    assert h.new_start == 1 and h.new_lines == 4
    sides = [l.side for l in h.lines]
    assert sides == ["context", "context", "added", "added"]


def test_parse_handles_removals():
    diff = """diff --git a/x b/x
--- a/x
+++ b/x
@@ -1,3 +1,2 @@
 a
-b
 c
"""
    files = parse_unified_diff(diff)
    assert len(files[0].hunks[0].lines) == 3
    sides = [l.side for l in files[0].hunks[0].lines]
    assert sides == ["context", "removed", "context"]


def test_parse_assigns_old_and_new_line_numbers():
    diff = """diff --git a/x b/x
--- a/x
+++ b/x
@@ -10,3 +10,4 @@
 a
+new
 b
 c
"""
    files = parse_unified_diff(diff)
    lines = files[0].hunks[0].lines
    assert (lines[0].old, lines[0].new) == (10, 10)
    assert (lines[1].old, lines[1].new) == (None, 11)
    assert (lines[2].old, lines[2].new) == (11, 12)
    assert (lines[3].old, lines[3].new) == (12, 13)


def test_parse_multi_file():
    diff = """diff --git a/a b/a
--- a/a
+++ b/a
@@ -1 +1,2 @@
 x
+y
diff --git a/b b/b
--- a/b
+++ b/b
@@ -1 +1 @@
-old
+new
"""
    files = parse_unified_diff(diff)
    assert [f.path for f in files] == ["a", "b"]
    assert len(files[1].hunks[0].lines) == 2


def test_validate_pr_ref_accepts_number_url_branch():
    from skills.ask_diff.diff import validate_pr_ref
    for ref in ["123", "https://github.com/org/repo/pull/123",
                "feature/foo-bar", "release-1.2_x"]:
        assert validate_pr_ref(ref) == ref


def test_validate_pr_ref_rejects_flag_injection_and_junk():
    from skills.ask_diff.diff import validate_pr_ref
    for ref in ["--web", "-w", "", "foo bar", "foo;rm -rf /",
                "https://evil.com/org/repo/pull/1", "$(id)", "a\nb"]:
        with pytest.raises(ValueError):
            validate_pr_ref(ref)


# ---- fetch_pr_diff, against a stand-in `gh` --------------------------------

META = {"title": "T", "headRefName": "feature/x", "baseRefName": "main",
        "author": {"login": "alex"}, "url": "https://example.org/pull/7", "headRefOid": "0" * 40}


def _fake_gh(tmp_path, monkeypatch, *, diff=b"", patch=b"", diff_rc=0, **meta):
    """A `gh` first on PATH: `pr view` prints the metadata, `pr diff` one file and `pr diff --patch` the other."""
    import json
    import os
    d = tmp_path / "gh-bin"
    d.mkdir()
    (d / "meta").write_text(json.dumps(dict(META, **meta)))
    (d / "diff").write_bytes(diff)
    (d / "patch").write_bytes(patch)
    gh = d / "gh"
    gh.write_text(f"""#!/bin/sh
case "$*" in
  "pr view"*) cat "{d}/meta" ;;
  "pr diff"*--patch*) cat "{d}/patch"; exit {diff_rc} ;;
  "pr diff"*) cat "{d}/diff"; exit {diff_rc} ;;
esac
""")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{d}{os.pathsep}{os.environ['PATH']}")


def _git(repo, *args):
    import subprocess
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-C", str(repo), *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path):
    repo = tmp_path / "clone"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("one\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "one")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo


def test_fetch_takes_the_net_diff_and_not_one_patch_per_commit(tmp_path, monkeypatch):
    # `gh pr diff --patch` is a mailbox with one patch per commit: its line numbers are those of each commit, not of
    # the PR's head, which is what an anchor names.
    from skills.ask_diff import diff
    _fake_gh(tmp_path, monkeypatch, diff=b"diff --git a/x b/x\n+net\n",
             patch=b"From 0123 Mon Sep 17\nSubject: [PATCH 1/2] a\n\ndiff --git a/x b/x\n+undone later\n")
    text, _ = diff.fetch_pr_diff("7", str(tmp_path))
    assert text == "diff --git a/x b/x\n+net\n"


def test_fetch_keeps_carriage_returns(tmp_path, monkeypatch):
    # A PR that changes only line endings would read as `-a` `+a`, and a lone CR would break the patch line in two.
    from skills.ask_diff import diff
    raw = b"diff --git a/x b/x\n@@ -1,2 +1,2 @@\n-a\r\n+a\n+one\rtwo\n"
    _fake_gh(tmp_path, monkeypatch, diff=raw)
    text, _ = diff.fetch_pr_diff("7", str(tmp_path))
    assert text.encode() == raw


def test_local_fallback_never_takes_the_base_branch_for_the_head_of_a_fork_pr(tmp_path, monkeypatch):
    # A PR from a fork's own `main`: the local branch `main` is the base, so diffing it shows an empty review.
    from skills.ask_diff import diff
    repo = _repo(tmp_path)
    _fake_gh(tmp_path, monkeypatch, diff_rc=1, headRefName="main")
    with pytest.raises(ValueError, match="pull/7/head"):
        diff.fetch_pr_diff("7", str(repo))


def test_local_fallback_diffs_the_pr_branch_with_plain_prefixes(tmp_path, monkeypatch):
    from skills.ask_diff import diff
    repo = _repo(tmp_path)
    _git(repo, "checkout", "-qb", "feature/x")
    (repo / "a.txt").write_bytes(b"one\r\n")
    _git(repo, "commit", "-qam", "two")
    _git(repo, "config", "diff.noprefix", "true")
    _git(repo, "config", "diff.external", "false")
    _fake_gh(tmp_path, monkeypatch, diff_rc=1)
    text, _ = diff.fetch_pr_diff("7", str(repo))
    assert "diff --git a/a.txt b/a.txt\n" in text
    assert "+one\r\n" in text
