# Glance

One screen with the projects you are working on: the latest work in each, and what is waiting
for you. For Omarchy 4 (tested on 4.6).

![Glance with nine made-up projects](preview.png)

## Install

```sh
omarchy plugin add https://github.com/erasmus/glance --enable
```

Open it with the bar button, or from a terminal:

```sh
omarchy-shell shell toggle erasmus.glance
```

For a key, add a line to `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER + U", "Glance", "omarchy-shell shell toggle erasmus.glance")
```

The first time, Glance asks how many projects to show (nine at most, five or more
recommended) and which folders. Press `s` any time to change that.

Update with `omarchy plugin update erasmus.glance`.

## Remove

```sh
omarchy plugin remove erasmus.glance
rm -rf ~/.local/state/glance ~/.config/glance
```

Your status notes are in `~/.local/share/glance`; delete that too if you do not want them.
If you let Glance add the status-note instruction to an agent's instruction file, delete the
`## Glance status files` section there.

## Keys

| Key | Action |
| --- | --- |
| Arrows or `h` `j` `k` `l`, `Tab` | Move |
| `Enter`, `Space`, click | Details of the project |
| `o` | Open the project in a terminal |
| `q` | Switch between boxes and the queue of what waits for you |
| `p` | Pin or unpin |
| `x`, then `u` | Hide, undo |
| `s` | Setup: number of projects and folders |
| `Esc` | Back, or close |

## What it needs

- Python 3.11 or newer and `git` (Omarchy has both).
- Optional: `gh`, signed in, for GitHub issue and pull request counts.
- Optional: a coding agent. Sessions are read from Claude Code, Codex, OpenCode and Pi.
  Without one, Glance goes by your commits. Codex, OpenCode and Pi support is new; please
  report sessions that are missing.

## What it reads, writes and contacts

- **Folders:** `~/Work`, `~/Projects`, `~/code`, `~/src`, `~/dev` (two levels), the folders
  your agents worked in, and any you add.
- **Agent sessions:** the working folder, the time, a title the agent generated or you set,
  and a pull request link. Prompts and replies are never shown or stored.
- **Network:** only GitHub, through `gh`, for the repositories of the projects shown. Turn it
  off in setup or with `github = false`. Nothing is sent before you finish setup.
- **Writes:** `~/.local/state/glance/`. Agent instruction files only if you confirm it in setup.
- Git runs in your folders with hooks, `fsmonitor` and signature checks switched off.
- Nothing runs while the overlay is closed.

## Status notes

The list of what waits for you comes from one Markdown file per project,
`~/.local/share/glance/status/<folder-name>.md`:

```markdown
---
updated: 2026-01-15T10:00:00+01:00
---
## Status
Two or three lines on where the project stands.

## Open questions
- Keep local or server changes by default?

## Next steps
- (you) Try the new view on a phone
```

Open questions and next steps that start with `(you)` are what waits for you. Coding agents
can keep these files up to date; setup offers to tell them how.

## Configuration

Optional, in `~/.config/glance/config.toml`. A config file skips the first-time setup.

```toml
window_days = 14          # how recent counts as active
limit = 5                 # projects shown when you have not picked any (1 to 9)
roots = ["~/Projects"]    # replaces the folders listed above
github = false

[[project]]
path = "~/Projects/example"
name = "Example"
open = ["xdg-terminal-exec", "--dir={path}"]
labels = ["P0", "P1"]     # issue labels to count
color = "blue"
```

An Obsidian vault can be added with `vault = true`: its log, changed notes and a map of the
`##` and `###` headings in `Home.md` (set `map` to use another note).

## Trouble

```sh
~/.config/omarchy/plugins/erasmus.glance/bin/glance-collect
```

prints what went wrong, one line each.

## Development

```sh
python3 -m pytest -q
node --test plugin-tests/*.mjs
```

## License

MIT
