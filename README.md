# ide-review

A Claude Code plugin that puts review questions where you read code: ask Claude on a line of a pull request's diff or on a
step of a code walkthrough in IntelliJ, and on any diff in VS Code. The answer appears in the editor, under the line.

| Skill | What it does |
|---|---|
| `/ask-diff` | Click a line of a GitHub PR's diff in IntelliJ and ask; the answer threads under the line |
| `/walkthrough` | Claude answers a codebase question as ordered steps; IntelliJ walks you through them (Alt+N next, Alt+P back, Alt+A ask, Alt+X close) |
| `/pr-diff` | Open a PR's diff in the IntelliJ window whose checkout has the PR's branch |
| `/show-diff` | Every changed file of a branch, or any two revisions, as one scrollable diff in VS Code; ask on a line |
| `/app-map` | A map of the whole application; IntelliJ's Cmd+Shift+M shows it over the editor with the open file's part lit |
| `/doctor` | Check this machine can run the plugin, and install the daemon |

## Requirements

- **`uv` on your `PATH`** (`brew install uv`, or `curl -LsSf https://astral.sh/uv/install.sh | sh`). Every skill that
  talks to the daemon runs under `uv`, which fetches the `webcompanion` package (1.2 or newer) on first use.
- **`python3` 3.9 or newer** on your `PATH`, standard library only: there is nothing to `pip install`.
- **`bash` and `curl`**, and **`node`** to build or test the VS Code extension. macOS or Linux; Windows is not supported.
- **The webcompanion daemon**, a separate always-on service (`uv tool install webcompanion && webcompanion install-service`,
  from [github.com/petmakris/webcompanion](https://github.com/petmakris/webcompanion)). `/ask-diff`, `/walkthrough` and
  `/show-diff`'s per-line comments need it; `/show-diff`'s read-only diff and `/app-map` do not.
- **An IDE half** for each editor you use, see below.

## Install

```text
/plugin marketplace add petmakris/ide-review
/plugin install ide-review@ide-review
```

A skill is invoked as `ide-review:<skill>`; the short `/ask-diff` form works while no other plugin has a skill of that
name. Settings (`/config`): the app map folder, the files a local PR diff leaves out, the show-diff review log.
`/doctor` checks the machine and prints each setting with where its value came from.

### The `ide-review` command

`bin/ide-review` installs and checks both IDE halves from the tree it lives in: `ide-review install vscode|intellij|all`,
`ide-review check [vscode|intellij]` (exit 1 when an installed IDE lacks its half), `ide-review install-cli`, `ide-review root`.
Inside Claude Code it is on PATH once the plugin is installed. In a plain shell, run `install-cli` once (from a checkout:
`bin/ide-review install-cli`); it links the command into `~/.local/bin`. After a plugin update moves the install folder,
run it again. An IDE that is not installed is skipped, not failed.

### IntelliJ

For `/ask-diff`, `/walkthrough`, `/pr-diff` and `/app-map`. Build it from `ide-plugin/` (JDK 25; see
`ide-plugin/README.md`):

```text
ide-review install intellij    # builds from this tree and puts a copy in the IDE's plugin folder; then restart IntelliJ
cd ide-plugin && ./reload      # for development: links the plugin into the IDE's config folder instead
```

or `./gradlew buildPlugin` and install the zip from `build/distributions/` with Settings, Plugins, Install Plugin from Disk.

### VS Code

For `/show-diff`:

```text
ide-review install vscode            # builds the .vsix with build.sh (needs node), then `code --install-extension`
```

Quit and relaunch VS Code afterwards: a reloaded window keeps running the version it already loaded.

## Tests

```text
uv run -q --python 3.12 --with-requirements requirements-test.txt python -m pytest -q     # the skills' suites
cd ide-plugin && ./gradlew test                                                           # IntelliJ plugin
cd vscode-plugin && npm ci && npm test                                                    # VS Code extension
```

No test drives a browser or needs the daemon running.

## Licence

MIT, see [LICENSE](LICENSE).
