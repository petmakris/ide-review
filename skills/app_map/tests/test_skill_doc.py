"""The drawing check in SKILL.md, run as it is written, against stand-ins that say what they were given."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / "SKILL.md"


@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("setting, folder", [
    ("~/my maps", "{home}/my maps"), (None, "{home}/.config/claude-annotate/app-map"), ("/abs/maps", "/abs/maps")])
def test_the_drawing_check_looks_in_the_folder_of_the_setting(tmp_path, shell, setting, folder):
    if not shutil.which(shell):
        pytest.skip(f"no {shell}")
    block = re.search(r"((?:^ {7}.*\n)*^ {7}.*vz_check\.py.*\n)", SKILL.read_text(), re.M).group(1)
    for name, text in {"uv": 'printf "%s\\n" "$@"', "ide-review-run": "echo /root"}.items():
        (tmp_path / name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp_path / name).chmod(0o755)
    env = {"HOME": str(tmp_path), "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}
    if setting:
        env["APP_MAP_HOME"] = setting
    out = subprocess.run([shell, "-c", block.replace("<name>", "shop")], env=env, capture_output=True, text=True).stdout
    assert out.splitlines()[-1] == folder.format(home=tmp_path) + "/shop/top.svg"
