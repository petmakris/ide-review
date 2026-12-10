# ide-review

A Claude Code plugin, one marketplace (`ide-review`, installed as `ide-review@ide-review`), at the repository root: ask
Claude on a PR diff line or a walkthrough step in IntelliJ, and on any diff in VS Code. Split out of glasshouse (formerly
claude-annotate) on 10 December 2026, as `claude-ide-review`, which Claude Code's validator flags as a reserved name,
hence `ide-review`. One squashed commit, no history.

- **Public repo.** No machine, host, company or account names in code, tests or docs; `tests/test_repo.py` greps for the
  known ones.
- **Stands alone.** It depends on the webcompanion package (`webcompanion>=1.2`, named once in `bin/ide-review-run`) and its
  daemon, and on nothing in glasshouse. No skill reaches into another plugin's folder; `tools/vz_check.py` is a copy of
  the one glasshouse's pages plugin carries, for `/app-map`'s drawing check.
- **Python 3.9+, standard library**, run by `bin/ide-review-run` under `uv run --with webcompanion`.
- `version` lives only in `.claude-plugin/plugin.json`; the marketplace entry has none.

| Folder | What |
|---|---|
| `skills/` | ask_diff, walkthrough, show-diff, pr-diff, app_map, doctor; each skill's tests sit beside it, shared ones in `skills/tests/` |
| `bin/ide-review` | the installer: `install vscode\|intellij\|all`, `check`, `install-cli` (links it into `~/.local/bin`); on PATH in a Claude session; builds from its own tree, never from another repo |
| `bin/ide-review-run` | the runner: `ide-review-run <skill>.<module>`, `root`, `python` |
| `hooks/` | the settings bridge (a `SessionStart` hook that hands the plugin's settings to commands as variables) |
| `ide-plugin/` | the IntelliJ half (Gradle, JDK 25); read its `CLAUDE.md` before deploying: it loads through a symlink into the Gradle sandbox, deployed with `./reload` |
| `vscode-plugin/` | the VS Code extension (`petros-makris.petros-makris-vscode`), built by `build.sh`, installed by `install.sh --build`; its markdown preview themes are in `markdown-themes/` |
| `tests/` | the repository's own checks |

Tests: `uv run -q --python 3.12 --with-requirements requirements-test.txt python -m pytest -q` (4 workers, `-n 0` for
serial); `cd ide-plugin && ./gradlew test`; `cd vscode-plugin && npm ci && npm test`. The pre-push hook runs the first
(`git config core.hooksPath .githooks` once per checkout). The suite has no browser tests and starts no daemon: keep it so.

**ask_diff, walkthrough and show-diff's comments are woken by a message from webcompanion, never by a watcher.** A
`Monitor` dies after 30 minutes at most. Each push calls `wc.wake_to` (`webcompanion.api`), which names
`CLAUDE_CODE_SESSION_ID` to the daemon; when a question is queued the daemon writes one message whose first line is
`WEBCOMPANION_EVENT skill=... sid=... event_id=...`, acked with `webcompanion ack` only. A session that is not running gets
nothing and its event stays queued; after a resume `webcompanion watch --kind <kind> --sid <sid>` hands out what is still
queued. The design is "Waking a session by message" in `docs/waking-a-session.md` of the webcompanion repository, and
`skills/tests/test_wake_wording.py` keeps the skills' wording to it. The IDE plugin never latches read-only on a
heartbeat's age. PAUSED is soft: it shows `DaemonSessionClient.NOT_LISTENING`, still sends questions, and goes back to
ACTIVE when a watcher beats or the listener is alive (`DaemonSessionClient.listening`). Only finished or cancelled is ENDED.

**App map.** `/app-map` (`skills/app_map`) builds a map of an application that the IntelliJ key Cmd+Shift+M shows
(`AppMapPromoter` puts it ahead of the stock "Move to another changelist" on the same key) over the editor with the open
file's part lit. Its files live outside every repo, in `~/.config/claude-annotate/app-map/<name>/` (`APP_MAP_HOME` moves
the root; the old name stays because users' maps are there; tests always set it to a temp folder and use only the
made-up acme/shop project): `source.json` (Claude's and the user's) and the build's `map.json`, `top.svg` and `<part>.svg`.
`app_map.py` is `facts`, `check` and `build`; `map_svg` (from webcompanion) does all the layout and `convert.py` turns
its SVG into shapes the plugin paints with Java2D, failing on any element or class it does not know. The path matcher
exists twice, `skills/app_map/paths.py` and the plugin's `AppMapPaths`, and both run every case of
`skills/app_map/tests/match_cases.json`; `skills/app_map/tests/sample_map.json` is the exact `map.json` format, read by
the Java tests too. Change either file only together with the Java side. A map can span more repos (`repos` in
`source.json`, each part's optional `repo`): the build reads each checkout with its own CODEOWNERS, and the plugin matches a
file only against its own repo's parts, found by the checkout's origin remote (`AppMapFile.repoNameFor`). The overlay has
modes, picked by its header buttons or F, B, T, U, W: this file, the branch's changes against its base, the open tabs,
who uses the open file's classes, and the walkthrough's steps. `AppMapLights` decides what each mode lights and has no
IntelliJ imports; `AppMapSources` reads the files. No mode shows a number of files. `AppMapEditorPill` puts the open
file's build module and CODEOWNERS teams in a pill at the top right of each editor on a mapped repo; a click opens the map.

**Names kept on purpose, because users' files hold them:** the folder `~/.config/claude-annotate/app-map`, the git-hook
marker `# claude-annotate: skills.ask_diff.sync` that `ask_diff` writes into a repository's `post-commit`, the IntelliJ
plugin id `com.petros.claude-ide-review` and its settings file `claude-ide-review.xml`, and the VS Code extension id.

**Settings.** The values a person may want different (the app map folder, the files a local PR diff leaves out, the
show-diff log) are Claude Code plugin settings, never edited in a skill: `userConfig` in `.claude-plugin/plugin.json`,
changed in `/config`, saved per computer in the account's `settings.json` under `pluginConfigs["ide-review@ide-review"]`
(installed) or `["ide-review@inline"]` (`--plugin-dir`). A `SKILL.md` writes `${user_config.KEY}`; a reference file is read
with the Read tool and gets no filling in, so it names the setting instead. Programs get the values from the settings
bridge (`hooks/settings_bridge.py`, which writes `export NAME=value` for each key in `hooks/settings-env.json` and never
overrides a variable already set). `/doctor` runs `skills/doctor/check_settings.py` and prints each value with its source.
Tests: `skills/tests/test_plugin_structure.py`.

Commits are one line. Work on `main`.
