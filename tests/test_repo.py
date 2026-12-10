"""The repository is public and stands alone: one plugin in one marketplace, and nothing in it names a machine, a
company or another repository's folder."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def tracked(root):
    """The repository's files. -z, because without it git writes a name in another alphabet in quotes and escapes,
    which is no file, and a check that skips what is not a file then passes over it."""
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout.decode("utf-8")
    return [name for name in out.split("\0") if name]


def test_the_marketplace_publishes_the_one_plugin_from_the_root():
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert market["name"] == "ide-review" and manifest["name"] == "ide-review"
    (entry,) = market["plugins"]
    assert entry["name"] == "ide-review" and entry["source"] == "./"
    assert "version" not in entry, "the version lives in plugin.json only"
    assert manifest["version"]
    assert entry["description"] == manifest["description"]


def test_no_tracked_file_names_a_machine_a_company_or_the_repository_it_came_from():
    banned = re.compile(r"okimotus|evooq|montblanc|\bssh (main|lat)\b", re.I)
    origin = re.compile(r"glasshouse|claude-ide-review", re.I)  # CLAUDE.md tells where the repo came from
    this = Path(__file__).resolve().relative_to(ROOT).as_posix()
    hits = []
    for name in tracked(ROOT):
        path = ROOT / name
        if name == this or path.suffix in {".png", ".jar", ".webp"} or not path.is_file():
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            # The IntelliJ plugin's id and its settings file keep their first name: an IDE's saved state is keyed by them.
            kept = line.replace("com.petros.claude-ide-review", "").replace("claude-ide-review.xml", "")
            if banned.search(kept) or (name != "CLAUDE.md" and origin.search(kept)):
                hits.append(f"{name}:{n}")
    assert not hits, hits


def project_paths(root):
    """Where a tracked code file of `root` names a folder under projects/, written as one path or joined from parts."""
    pattern = re.compile(r"projects/|[\"']projects[\"']")
    this = Path(__file__).resolve()
    hits = []
    for name in tracked(root):
        path = root / name
        if path.resolve() == this or name.endswith(".md") or path.suffix in {".png", ".jar", ".webp"}:
            continue
        if path.name == "package-lock.json" or not path.is_file():
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{name}:{n}")
    return hits


def test_no_code_file_reaches_another_repository_by_path():
    """Every tool is its own sandbox: code never names ~/projects/<repo> or $HOME/projects. Markdown (docs, skill text)
    is not code and is left out; a repository a tool works ON is a folder it is given, never a path written here."""
    hits = project_paths(ROOT)
    assert not hits, hits


def test_the_path_check_sees_every_code_file_and_every_spelling(tmp_path):
    (tmp_path / "block.py").write_text("x = '~/projects/other'\n", encoding="utf-8")  # a name with "lock" in it
    (tmp_path / "χάρτης.py").write_text("x = '~/projects/other'\n", encoding="utf-8")
    (tmp_path / "joined.py").write_text("x = Path.home() / 'projects' / 'other'\n", encoding="utf-8")
    (tmp_path / "fine.py").write_text("x = 'my projects'\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    assert sorted(project_paths(tmp_path)) == ["block.py:1", "joined.py:1", "χάρτης.py:1"]


def test_the_ide_review_command_installs_and_checks_from_its_own_tree(tmp_path):
    import os

    cmd = ROOT / "bin" / "ide-review"
    assert os.access(cmd, os.X_OK)
    env = {**os.environ, "HOME": str(tmp_path)}

    def run(*args, command=cmd):
        return subprocess.run([str(command), *args], capture_output=True, text=True, env=env)

    assert run("root").stdout.strip() == str(ROOT)
    assert run("install", "nothing").returncode == 2
    assert run().returncode == 2  # no verb: usage
    linked = run("install-cli")
    assert linked.returncode == 0
    link = tmp_path / ".local" / "bin" / "ide-review"
    assert link.is_symlink()
    # Called through the link it still finds its own tree.
    assert run("root", command=link).stdout.strip() == str(ROOT)
