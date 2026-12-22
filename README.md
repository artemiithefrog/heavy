# heavy

A queue for heavy commands, for when several coding agents share one Mac.

Three agents start `xcodebuild` at once, and everything crawls. Put `heavy` in front of the command: two run, the rest wait their turn.

```sh
heavy xcodebuild -scheme App build
heavy swift test
heavy npm test
```

```
$ heavy status
running (2 of 2 slots):
  pid 20150  7 min  ~/app  $ xcodebuild -scheme App build
  pid 13195  11 min  ~/backend  $ npm test
waiting: 1
  pid 27492  ~/app-2  $ swift test
```

## Install

One file, Python 3.9 or newer, no dependencies. The Python that comes with Xcode is enough.

```sh
mkdir -p ~/.local/bin   # must be in your PATH
curl -fsSL https://raw.githubusercontent.com/artemiithefrog/heavy/main/heavy -o ~/.local/bin/heavy
chmod +x ~/.local/bin/heavy
```

Then tell your agents, for example in `CLAUDE.md` or `AGENTS.md`:

```md
Run builds and tests through `heavy`, e.g. `heavy npm test`.
A command may wait in the queue, so give it a timeout of at least 10 minutes.
```

## What it does

- **First come, first served**, across all terminals, agents and worktrees.
- **Slots free themselves.** They are file locks, so a crashed or killed command never blocks the queue.
- **Same exit code** as the command, so scripts keep working.
- **No deadlocks when nested.** `heavy` inside `heavy` runs at once.

| Setting | Default | What it sets |
|---|---|---|
| `heavy -n 1 …` | | the limit for this command only, up to 8 |
| `HEAVY_SLOTS` | `2` | the number of slots, up to 8 |
| `HEAVY_DIR` | `~/.cache/heavy` | where slots and the queue live |

One limit to know: if you `kill -9` heavy itself, its slot is freed but the command it started keeps running.

## Tests

```sh
python3 -m unittest discover tests
```

## License

MIT
