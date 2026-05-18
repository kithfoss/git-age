# git-age — Build Notes

## 2026-05-14 — v0.1.0 (initial build)

**Built:** `git_age.py`, `test_git_age.py`, `install.sh`, `README.md`
**Tests:** 47 passing, 0 failing

### Design decisions

**Single git log call instead of per-file calls.**
Early draft used `git log -1 -- <file>` per tracked file. For a 300-file repo that's 300 subprocess calls (~15s). Switched to one `git log --name-only --diff-filter=d` call that streams the entire history, then build a dict of file → most recent commit. Single pass, fast for any repo size.

**`--diff-filter=d` (lowercase)** excludes deleted entries from the per-commit file lists. Since we only care about files that still exist (filtered through `git ls-files`), this is a minor optimization that also prevents false-match on renamed files.

**`--full-name` on `git ls-files`** ensures all paths are relative to repo root regardless of where the user runs the command. Both commands use `cwd=repo_root` so path keys are consistent.

**Color thresholds:** green < 90d, yellow 90–364d, red 365+. These are arbitrary but feel right — green is "recently touched," yellow is "been a while," red is "has anyone looked at this in a year?"

**`--format csv`** uses proper RFC 4180 quoting (double the inner quotes). Useful for piping into spreadsheets or jq.

### Known limitations

- No `--follow` (rename tracking). A renamed file shows its age since the rename commit.
- For repos with very long histories, the single log call reads all commits. Fast in practice (git streams it) but memory scales with number of unique file paths encountered.

### Smoke test on workspace repo (2026-05-14)

```
git-age --threshold 30 --no-color
```

Output: 346 files, most at 40 days (initial commit 2026-04-03). Recent files (today's commits) show 0 days. Sorted correctly, CSV output clean.

### Next (if warranted for v0.2.0)

- `--sort newest` to flip sort order
- `--author` filter
- `--json` output format
