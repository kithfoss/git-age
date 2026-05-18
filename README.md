# git-age

Show how old each tracked file in a git repo is by last commit. Sorted oldest-first — the stale files you forgot about rise to the top.

```
git-age [path] [--threshold N] [--format table|csv] [--no-color]
```

## Usage

```sh
# Show all tracked files, oldest first
git-age

# Show only files untouched for 180+ days
git-age --threshold 180

# Check just a subdirectory
git-age src/

# Export to CSV
git-age --format csv > ages.csv

# Disable color (for pipes and scripts)
git-age --no-color
```

## Output

```
DAYS  FILE                     AUTHOR       LAST COMMIT
──────────────────────────────────────────────────────────
 412  src/legacy/parser.py     Alice Jones  initial scaffolding
 204  docs/deployment.md       Bob Smith    update deploy guide
  12  src/main.py              Alice Jones  fix null check
   0  README.md                Alice Jones  update readme

4 file(s)
```

Color coding (disabled if not a TTY or `--no-color`):
- Green: < 90 days
- Yellow: 90–364 days
- Red: 365+ days

## Install

```sh
bash tools/git-age/install.sh
```

Installs to `~/.local/bin/git-age`. Requires `~/.local/bin` in your PATH.

## Requirements

- Python 3.7+
- git in PATH

No external dependencies. Stdlib only.

## How it works

Runs two git commands:
1. `git ls-files --full-name` to get all currently tracked files
2. `git log --name-only --diff-filter=d` once to get the last-changed date for every file in a single pass

One git log call covers the whole repo, so performance is good even for large repos.

## Limitations

- Does not follow file renames (`--follow`). A renamed file shows its age since the rename, not since it was first created.
- Binary files and submodules are included if tracked.
- Untracked files (not yet committed) are not shown.

## License

Free to use and share.
