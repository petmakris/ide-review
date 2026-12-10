"""/doctor: its SKILL.md finds doctor.sh from any shell, and doctor.sh says what it could not check."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
DOCTOR = ROOT / "skills" / "doctor" / "doctor.sh"


def _block():
    return re.search(r"^```bash\n(.*?)^```", (DOCTOR.parent / "SKILL.md").read_text(), re.S | re.M).group(1)


@pytest.mark.parametrize("shell", ["zsh", "bash", "sh"])
def test_the_skill_finds_the_doctor_in_the_users_shell(tmp_path, shell):
    # zsh splits no unquoted $PATH, and stops at a glob that matches nothing.
    if not shutil.which(shell):
        pytest.skip(f"no {shell} here")
    plugin = tmp_path / "plug in"
    (plugin / "bin").mkdir(parents=True)
    (plugin / "skills" / "doctor").mkdir(parents=True)
    (plugin / "skills" / "doctor" / "doctor.sh").write_text("echo found the doctor; exit 3\n")
    env = {"HOME": str(tmp_path), "PATH": f"/nonexistent/x:{plugin}/bin:/usr/bin:/bin"}
    r = subprocess.run([shutil.which(shell), "-c", _block()], env=env, capture_output=True, text=True, timeout=30)
    assert (r.stdout, r.returncode) == ("found the doctor\n", 3), r.stderr


def test_the_skill_looks_in_the_accounts_own_plugin_cache(tmp_path):
    plugin = tmp_path / "account" / "plugins" / "cache" / "m" / "p" / "1.0"
    (plugin / "skills" / "doctor").mkdir(parents=True)
    (plugin / "skills" / "doctor" / "doctor.sh").write_text("echo found the doctor\n")
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "CLAUDE_CONFIG_DIR": str(tmp_path / "account")}
    r = subprocess.run(["/bin/sh", "-c", _block()], env=env, capture_output=True, text=True, timeout=30)
    assert r.stdout == "found the doctor\n", r.stderr


def _doctor(tmp_path, settings):
    """doctor.sh with python3 and nothing else it looks for, so it starts nothing."""
    d = tmp_path / "bin"
    d.mkdir()
    for tool in ("python3", "sh", "sed", "tr", "dirname", "tail"):
        (d / tool).symlink_to(shutil.which(tool))
    (tmp_path / "settings.json").write_text(settings)
    env = {"HOME": str(tmp_path), "PATH": str(d), "CLAUDE_CONFIG_DIR": str(tmp_path)}
    return subprocess.run([str(d / "sh"), str(DOCTOR)], env=env, capture_output=True, text=True, timeout=30)


@pytest.mark.parametrize("settings", ["{not json", "[]"])
def test_settings_that_cannot_be_read_are_said_so(tmp_path, settings):
    out = _doctor(tmp_path, settings).stdout
    part = out[out.index("\nsettings\n"):]
    assert "FAIL  settings" in part and "marked FAULT" not in part
    assert "check_settings" in part or "Error" in part, part  # the reason itself


def test_a_fault_in_a_setting_is_still_marked(tmp_path):
    out = _doctor(tmp_path, '{"pluginConfigs": {"ide-review@x": {"options": {"app_map_home": 3}}}}').stdout
    assert "FAULT: 3 is not text" in out and "a value above is marked FAULT" in out
