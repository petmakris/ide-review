"""show-diff.sh against stand-ins for VS Code, the desktop and webcompanion. The stand-in that opens a URI writes it
down and answers in the log as the extension does."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.parse
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "show-diff.sh"
pytestmark = pytest.mark.skipif(not (shutil.which("bash") and shutil.which("git")), reason="show-diff needs bash and git")

OPENER = """#!/usr/bin/env bash
printf '%s\\n' "$1" >> "$T/uris"
[[ -z "${SILENT:-}" ]] || { cp "$T/trimmed" "$T/log"; exit 0; }
python3 - "$T/log" "$REPO_UNDER_TEST" <<'PY'
import datetime, json, sys
at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
open(sys.argv[1], "a").write(json.dumps({"at": at, "event": "diff", "repo": sys.argv[2]}) + "\\n")
PY
"""
STUBS = {
    # The sleep lets a reader that stops early close the pipe, as a slow `code` does.
    "code": """#!/usr/bin/env bash
[[ "$1" == --list-extensions ]] || exit 0
echo petros-makris.petros-makris-vscode
/bin/sleep 0.3
echo another.extension
""",
    "webcompanion": """#!/usr/bin/env bash
case "$1" in
  --version) echo "webcompanion 1.2.0 (contract 1)" ;;
  push) echo WC_SID=abc ;;
esac
""",
    "sleep": "#!/bin/sh\n",
    "uv": "#!/bin/sh\n",
    "osascript": "#!/bin/sh\necho shop\n",
    "pgrep": "#!/bin/sh\nexit 0\n",
}
# What the script needs of the machine, and nothing else of it: the stand-ins decide which opener there is.
TOOLS = ["bash", "sh", "git", "python3", "wc", "tr", "basename", "dirname", "grep", "sed", "head", "seq", "mktemp",
         "rm", "cat", "cp", "env", "date"]


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-C", str(repo), *args],
                   check=True, capture_output=True)


@pytest.fixture
def run(tmp_path):
    repo = tmp_path / "my shop"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "one")
    (repo / "a.txt").write_text("a\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in TOOLS:
        (bin_dir / tool).symlink_to(shutil.which(tool))

    def go(opener="open", title="a title", **env):
        for name, text in {**STUBS, opener: OPENER}.items():
            f = bin_dir / name
            f.write_text(text)
            f.chmod(0o755)
        done = subprocess.run(
            ["bash", str(SCRIPT), str(repo), "HEAD", "--worktree", title], capture_output=True, text=True, timeout=120,
            env={"HOME": str(tmp_path), "PATH": str(bin_dir), "T": str(tmp_path), "PMDIFF_LOG": str(tmp_path / "log"),
                 "REPO_UNDER_TEST": str(repo), **env})
        uris = tmp_path / "uris"
        return done, uris.read_text().split() if uris.exists() else []

    go.repo, go.tmp = repo, tmp_path
    return go


def test_an_extension_listed_before_the_others_is_found(run):
    done, _ = run()
    assert done.returncode == 0, done.stderr


def test_a_uri_decoded_once_holds_the_folder_and_the_title_as_they_are(run):
    done, uris = run(title="C++ & 100% of it")
    assert len(uris) == 2 and "sid=abc" in uris[1], done.stderr
    for uri in uris:
        query = urllib.parse.unquote(uri.split("?", 1)[1])
        assert f"repo={run.repo}&" in query and "title=C++ & 100% of it" in query, query


def test_an_old_line_of_a_trimmed_log_is_not_the_verdict_of_this_run(run):
    old = json.dumps({"at": "2020-01-01T00:00:00.000Z", "event": "diff", "repo": str(run.repo)}) + "\n"
    (run.tmp / "log").write_text(old * 50)
    (run.tmp / "trimmed").write_text(old * 5)
    done, _ = run(SILENT="1")
    assert done.returncode == 3, done.stdout


def test_where_there_is_no_open_command_the_desktops_own_is_used(run):
    done, uris = run(opener="xdg-open")
    assert done.returncode == 0 and len(uris) == 2, done.stderr
