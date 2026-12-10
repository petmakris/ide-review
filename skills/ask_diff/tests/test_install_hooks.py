"""Fixture-repo tests for install_hooks.sh: three cases from the original
2026-09-01 design's own testing section (no existing hook, a foreign hook
that must survive ahead of ours, an already-installed repo where a second
run is a no-op), plus the core.hooksPath-outside-.git refusal the script
itself implements.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

INSTALLER = Path(__file__).resolve().parent.parent / "install_hooks.sh"
MARKER = "# claude-annotate: skills.ask_diff.sync"
HOOKS = ("post-commit", "post-rewrite", "post-checkout")


def _git_init(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


def _install(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run([str(INSTALLER), str(repo)],
                          capture_output=True, text=True, timeout=10)


def test_installs_all_three_hooks_when_none_exist(tmp_path):
    repo = _git_init(tmp_path / "repo1")
    result = _install(repo)
    assert result.returncode == 0

    for hook in HOOKS:
        hook_path = repo / ".git" / "hooks" / hook
        assert hook_path.exists()
        assert MARKER in hook_path.read_text()
        assert hook_path.stat().st_mode & 0o111  # executable


def test_foreign_hook_survives_ahead_of_the_marker(tmp_path):
    repo = _git_init(tmp_path / "repo2")
    hook_path = repo / ".git" / "hooks" / "post-commit"
    hook_path.write_text("#!/bin/sh\necho \"foreign hook ran\"\n")
    hook_path.chmod(0o755)

    result = _install(repo)
    assert result.returncode == 0

    content = hook_path.read_text()
    assert "foreign hook ran" in content
    assert MARKER in content
    assert content.index("foreign hook ran") < content.index(MARKER)


def test_second_run_is_idempotent(tmp_path):
    repo = _git_init(tmp_path / "repo3")
    _install(repo)
    hook_path = repo / ".git" / "hooks" / "post-commit"
    before = hook_path.read_text()

    _install(repo)
    after = hook_path.read_text()

    assert before == after
    assert after.count(MARKER) == 1


def test_refuses_a_core_hooks_path_outside_git_dir(tmp_path):
    repo = _git_init(tmp_path / "repo4")
    husky = repo / ".husky"
    husky.mkdir()
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", ".husky"],
                   check=True)

    result = _install(repo)

    assert not (husky / "post-commit").exists()
    assert "outside .git" in result.stderr


def test_invoked_command_uses_the_sync_module_with_no_arguments(tmp_path):
    repo = _git_init(tmp_path / "repo5")
    _install(repo)
    content = (repo / ".git" / "hooks" / "post-commit").read_text()
    assert "python -m skills.ask_diff.sync" in content and "--with 'webcompanion>=1.2'" in content


def test_a_linked_worktree_gets_the_hooks_of_its_repository(tmp_path):
    # Its git dir is .git/worktrees/<name>, while its hooks are the main checkout's .git/hooks.
    repo = _git_init(tmp_path / "repo6")
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.org",
                    "commit", "-q", "--allow-empty", "-m", "one"], check=True)
    wt = tmp_path / "wt"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(wt)], check=True)

    result = _install(wt)

    assert result.returncode == 0 and result.stderr == ""
    assert MARKER in (repo / ".git" / "hooks" / "post-commit").read_text()


def test_a_hook_left_by_an_older_copy_of_the_plugin_is_pointed_at_this_one(tmp_path):
    # The plugin's folder is baked into the hook. After an update that folder is gone, and the hook fails silently.
    repo = _git_init(tmp_path / "repo7")
    hook = repo / ".git" / "hooks" / "post-commit"
    hook.write_text("#!/bin/sh\necho mine\n\n" + MARKER
                    + '\nPYTHONPATH="/gone/0.1.0" uv run python -m skills.ask_diff.sync >/dev/null 2>&1 &\necho after\n')
    hook.chmod(0o755)

    _install(repo)

    content = hook.read_text()
    assert "/gone/0.1.0" not in content
    assert f'PYTHONPATH="{INSTALLER.parents[2]}"' in content
    assert content.count(MARKER) == 1 and "echo mine" in content and "echo after" in content
    assert hook.stat().st_mode & 0o111


def test_a_hook_that_is_not_a_shell_script_is_left_alone(tmp_path):
    repo = _git_init(tmp_path / "repo8")
    hook = repo / ".git" / "hooks" / "post-commit"
    hook.write_text("#!/usr/bin/env python3\nprint('mine')\n")

    result = _install(repo)

    assert result.returncode == 0
    assert hook.read_text() == "#!/usr/bin/env python3\nprint('mine')\n"
    assert "post-commit" in result.stderr
    assert MARKER in (repo / ".git" / "hooks" / "post-checkout").read_text()


def test_a_hook_that_links_to_a_file_elsewhere_is_left_alone(tmp_path):
    # It may be a tracked script of the repository.
    repo = _git_init(tmp_path / "repo9")
    target = repo / "scripts" / "hook.sh"
    target.parent.mkdir()
    target.write_text("#!/bin/sh\necho mine\n")
    (repo / ".git" / "hooks" / "post-commit").symlink_to(target)

    result = _install(repo)

    assert target.read_text() == "#!/bin/sh\necho mine\n"
    assert "post-commit" in result.stderr


def test_the_skill_runs_the_installer_every_time():
    # A check for the marker alone skips the repair of a hook that names an older copy of the plugin.
    text = (INSTALLER.parent / "SKILL.md").read_text()
    assert "grep -qF" not in text and "install_hooks.sh" in text
