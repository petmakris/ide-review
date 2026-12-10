"""pr-diff.sh finds the checkout a PR's branch is in. Run with --dry-run, against a stand-in `gh` that checks its
arguments as the real one does."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "pr-diff.sh"
pytestmark = pytest.mark.skipif(not (shutil.which("jq") and shutil.which("bash")), reason="pr-diff needs bash and jq")

GH = r"""#!/usr/bin/env bash
if [[ "$1 $2" == "repo view" ]]; then echo acme/shop; exit 0; fi
if [[ "$1 $2" == "pr view" ]]; then
  if [[ "$*" == *"--json url"* ]]; then echo https://github.com/acme/shop/pull/7; exit 0; fi
  if [[ "$3" == -* && "$*" == *--repo* ]]; then echo "argument required when using the --repo flag" >&2; exit 1; fi
  echo '{"number":7,"id":"PR_1","headRefName":"feature/x","title":"A title"}'
fi
"""


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-C", str(repo), *args],
                   check=True, capture_output=True)


@pytest.fixture
def clone(tmp_path):
    repo = tmp_path / "shop"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "remote", "add", "origin", "git@github.com:acme/shop.git")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "one")
    return repo


def _run(tmp_path, cwd, *args):
    d = tmp_path / "gh-bin"
    d.mkdir(exist_ok=True)
    (d / "gh").write_text(GH)
    (d / "gh").chmod(0o755)
    env = {**os.environ, "PATH": f"{d}{os.pathsep}{os.environ['PATH']}", "PR_DIFF_CHECKOUT_ROOTS": ""}
    return subprocess.run(["bash", str(SCRIPT), "--dry-run", *args], cwd=cwd, env=env, capture_output=True, text=True,
                          timeout=30)


def test_no_argument_is_the_pr_of_the_current_branch(tmp_path, clone):
    r = _run(tmp_path, clone)
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("#7 A title\n") and "repo=acme%2Fshop" in r.stdout


def test_the_branch_is_found_from_a_linked_worktree(tmp_path, clone):
    # Its .git is a file.
    wt = tmp_path / "wt"
    _git(clone, "worktree", "add", "-q", "-b", "feature/x", str(wt))
    r = _run(tmp_path, wt, "7")
    assert f"window  {wt}" in r.stdout, r.stdout + r.stderr


def test_a_worktree_whose_folder_is_gone_is_not_offered(tmp_path, clone):
    wt = tmp_path / "wt"
    _git(clone, "worktree", "add", "-q", "-b", "feature/x", str(wt))
    shutil.rmtree(wt)
    r = _run(tmp_path, clone, "7")
    assert "no checkout on feature/x" in r.stdout and "path=" not in r.stdout, r.stdout + r.stderr


def test_a_folder_with_spaces_and_greek_letters(tmp_path, clone):
    wt = tmp_path / "\u03b1 b"
    _git(clone, "worktree", "add", "-q", "-b", "feature/x", str(wt))
    r = _run(tmp_path, clone, "7")
    assert f"window  {wt}" in r.stdout and "%CE%B1%20b" in r.stdout, r.stdout + r.stderr
