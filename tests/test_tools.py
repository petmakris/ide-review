"""The installer, the runner and the pre-push hook, each run on a copy or with stand-ins: nothing here installs into an
IDE, writes to the real home or pushes anywhere but a bare repository of its own."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("sh", "bash", "dirname", "readlink", "awk", "grep", "mkdir", "ln", "cat", "uname", "basename", "env", "pgrep",
         "sleep", "python3", "git")


def script(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.fixture
def machine(tmp_path):
    """A machine with only the basic tools on PATH and an empty home, both in a folder with a space in its name."""
    bin_dir, home = tmp_path / "a b" / "bin", tmp_path / "a b" / "home"
    bin_dir.mkdir(parents=True)
    home.mkdir()
    for tool in TOOLS:
        found = shutil.which(tool)
        if found:
            (bin_dir / tool).symlink_to(found)
    env = {"PATH": str(bin_dir), "HOME": str(home), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def run(*args, cwd=tmp_path, **more):
        return subprocess.run([str(a) for a in args], cwd=cwd, env={**env, **more}, capture_output=True, text=True,
                              timeout=60)

    run.bin, run.home, run.tmp = bin_dir, home, tmp_path / "a b"
    return run


def copy_of_the_plugin(tmp: Path) -> Path:
    tree = tmp / "the plugin"
    for name in ("bin/ide-review", "vscode-plugin/install.sh", "vscode-plugin/uninstall.sh",
                 "vscode-plugin/package.json"):
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, tree / name)
    script(tree / "ide-plugin" / "reload", "exit 1\n")  # no IntelliJ found
    (tree / "vscode-plugin" / "petros-makris-vscode.vsix").write_text("", encoding="utf-8")
    return tree


# --- bin/ide-review ------------------------------------------------------------------------------------------------

def test_install_all_skips_both_ides_on_a_machine_with_neither_and_no_java(machine):
    tree = copy_of_the_plugin(machine.tmp)
    r = machine(tree / "bin" / "ide-review", "install", "all")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "vscode: skipped" in r.stdout and "intellij: skipped" in r.stdout


def test_install_cli_replaces_its_own_link_and_never_a_file_of_the_user(machine):
    tree = copy_of_the_plugin(machine.tmp)
    link = machine.home / ".local" / "bin" / "ide-review"
    link.parent.mkdir(parents=True)
    link.symlink_to(machine.tmp / "an older install")  # dangling: the plugin's folder moved
    assert machine(tree / "bin" / "ide-review", "install-cli").returncode == 0
    assert link.resolve() == tree / "bin" / "ide-review"
    link.unlink()
    link.write_text("mine", encoding="utf-8")
    r = machine(tree / "bin" / "ide-review", "install-cli")
    assert r.returncode == 1 and "linked" not in r.stdout
    assert link.read_text(encoding="utf-8") == "mine"


def test_install_cli_says_so_when_it_could_not_link(machine):
    tree = copy_of_the_plugin(machine.tmp)
    (machine.bin / "ln").unlink()
    script(machine.bin / "ln", "exit 1\n")
    r = machine(tree / "bin" / "ide-review", "install-cli")
    assert r.returncode != 0 and "linked" not in r.stdout


# --- vscode-plugin/install.sh, uninstall.sh ------------------------------------------------------------------------

def slow_code(machine, *extensions):
    """A `code` that lists its extensions with a pause between two: a reader gone by then kills it."""
    lines = "".join(f"echo {e}; sleep 0.2; " for e in extensions)
    script(machine.bin / "code", f'case $1 in --list-extensions) {lines};; *) echo "$*" >> "$HOME/called" ;; esac\n')


def test_install_reaches_the_install_when_the_extension_is_not_the_last_listed(machine):
    tree = copy_of_the_plugin(machine.tmp)
    slow_code(machine, "petros-makris.petros-makris-vscode@0.0.1", "zzz.other@1.0.0")
    r = machine(tree / "vscode-plugin" / "install.sh")
    assert r.returncode == 0, r.stderr
    assert "--install-extension" in (machine.home / "called").read_text(encoding="utf-8")


def test_the_legacy_theme_is_removed_when_it_is_not_the_last_listed(machine):
    tree = copy_of_the_plugin(machine.tmp)
    slow_code(machine, "petros-makris.petros-makris-theme@1.0.0", "zzz.other@1.0.0")
    machine(tree / "vscode-plugin" / "install.sh")
    assert "--uninstall-extension" in (machine.home / "called").read_text(encoding="utf-8")


def test_uninstall_finds_the_extension_when_it_is_not_the_last_listed(machine):
    tree = copy_of_the_plugin(machine.tmp)
    slow_code(machine, "petros-makris.petros-makris-vscode", "zzz.other")
    r = machine(tree / "vscode-plugin" / "uninstall.sh")
    assert "removed" in r.stdout, r.stdout + r.stderr


# --- bin/ide-review-run --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("python", [None, "3.9"])
def test_the_runner_runs_the_plugin_from_any_repository(tmp_path, python):
    """The user's repository may have a skills package, a module named like one of Python's, and an old pinned Python."""
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "token.py").write_text("", encoding="utf-8")
    (tmp_path / ".python-version").write_text("3.8\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("UV_PYTHON", "PYTHONPATH")}
    if python:
        env["UV_PYTHON"] = python
    r = subprocess.run([str(ROOT / "bin" / "ide-review-run"), "ask-diff.push", "--help"], cwd=tmp_path, env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "--cwd" in r.stdout
    if not python:
        r = subprocess.run([str(ROOT / "bin" / "ide-review-run"), "python", "-c", "from webcompanion import api; import skills.ask_diff"],
                           cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stderr


# --- .githooks/pre-push --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("worktree", [False, True])
def test_the_pre_push_hook_blocks_on_a_red_suite_and_keeps_the_tests_git_off_this_repository(machine, worktree):
    remote, main, linked = machine.tmp / "remote.git", machine.tmp / "main", machine.tmp / "linked"
    me = ("-c", "user.name=alex", "-c", "user.email=alex@example.org")
    machine("git", "init", "-q", "--bare", remote)
    machine("git", "init", "-q", "-b", "main", main)
    (main / ".githooks").mkdir()
    shutil.copy(ROOT / ".githooks" / "pre-push", main / ".githooks" / "pre-push")
    machine("git", "add", ".", cwd=main)
    assert machine("git", *me, "commit", "-qm", "first", cwd=main).returncode == 0
    machine("git", "config", "core.hooksPath", ".githooks", cwd=main)
    machine("git", "worktree", "add", "-q", "-b", "side", linked, cwd=main)
    here, branch = (linked, "side") if worktree else (main, "main")
    # What a test does: git in a folder of its own. `uv` here stands in for the whole suite.
    script(machine.bin / "uv", 'mkdir -p "$HOME/t" && cd "$HOME/t" && git init -q && git rev-parse --absolute-git-dir '
                               '> "$HOME/repository"\nexit "$(cat "$HOME/verdict")"\n')

    (machine.home / "verdict").write_text("1", encoding="utf-8")
    assert machine("git", "push", remote, branch, cwd=here).returncode != 0
    assert machine("git", "branch", "--list", cwd=remote).stdout == ""
    assert (machine.home / "repository").read_text(encoding="utf-8").strip() == str(machine.home / "t" / ".git")

    (machine.home / "verdict").write_text("0", encoding="utf-8")
    assert machine("git", "push", remote, branch, cwd=here).returncode == 0
    (machine.bin / "uv").unlink()
    (here / "more").write_text("", encoding="utf-8")
    machine("git", "add", "more", cwd=here)
    machine("git", *me, "commit", "-qm", "second", cwd=here)
    assert machine("git", "push", remote, branch, cwd=here).returncode != 0, "no uv, so no suite ran"
