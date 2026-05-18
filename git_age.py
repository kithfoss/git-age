#!/usr/bin/env python3
"""git-age: Show how old each tracked file in a git repo is by last commit."""

import argparse
import datetime
import subprocess
import sys
from pathlib import Path


def run_git(args, cwd=None):
    try:
        result = subprocess.run(
            ['git'] + args,
            capture_output=True, text=True, cwd=cwd
        )
        if result.returncode != 0:
            return None, result.stderr.strip() or f"git exited {result.returncode}"
        return result.stdout, None
    except FileNotFoundError:
        return None, "git not found"


def find_repo_root():
    output, err = run_git(['rev-parse', '--show-toplevel'])
    if err:
        return None, err
    return output.strip(), None


def resolve_path_for_git(repo_root, path):
    """Return path relative to repo_root for use in git commands."""
    if path is None:
        return None
    abs_path = Path(path).resolve()
    abs_root = Path(repo_root).resolve()
    try:
        return str(abs_path.relative_to(abs_root))
    except ValueError:
        return str(abs_path)


def get_tracked_files(repo_root, git_path=None):
    """Return list of repo-root-relative paths for currently tracked files."""
    cmd = ['ls-files', '--full-name', '--']
    cmd.append(git_path if git_path else '.')
    output, err = run_git(cmd, cwd=repo_root)
    if err:
        return None, err
    return [f for f in output.splitlines() if f.strip()], None


def get_file_ages_bulk(repo_root, git_path=None):
    """
    Return dict of filepath -> (date_str, author, message) using one git log call.
    Keys are relative to repo_root. Only the most recent commit per file is kept.
    """
    cmd = ['log', '--format=|COMMIT|%ai|%an|%s', '--name-only', '--diff-filter=d']
    if git_path:
        cmd.extend(['--', git_path])

    output, err = run_git(cmd, cwd=repo_root)
    if err:
        return None, err

    file_ages = {}
    current_commit_data = None

    for line in output.splitlines():
        stripped = line.rstrip()
        if stripped.startswith('|COMMIT|'):
            parts = stripped.split('|', 4)
            if len(parts) >= 4:
                date_str = parts[2].strip()
                author = parts[3].strip()
                message = parts[4].strip() if len(parts) > 4 else ''
                current_commit_data = (date_str, author, message)
            else:
                current_commit_data = None
        elif stripped and current_commit_data:
            if stripped not in file_ages:
                file_ages[stripped] = current_commit_data

    return file_ages, None


def parse_days(date_str):
    """Return integer days since date_str, or None on parse error."""
    try:
        dt = datetime.datetime.fromisoformat(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        now = datetime.datetime.now(datetime.timezone.utc)
        return max(0, (now - dt).days)
    except (ValueError, TypeError):
        return None


def age_color(days, use_color):
    """Return ANSI-colored days string, or plain string if use_color is False."""
    text = str(days)
    if not use_color:
        return text
    if days >= 365:
        return f"\033[31m{text}\033[0m"   # red
    elif days >= 90:
        return f"\033[33m{text}\033[0m"   # yellow
    else:
        return f"\033[32m{text}\033[0m"   # green


def truncate(s, maxlen, indicator='…'):
    if len(s) <= maxlen:
        return s
    return s[:maxlen - len(indicator)] + indicator


def format_table(results, use_color):
    """Format results as a text table.

    results: [(days, filepath, date_str, author, message)]
    Returns list of lines.
    """
    if not results:
        return []

    DAYS_W = max(4, max(len(str(r[0])) for r in results))
    FILE_W = min(50, max(4, max(len(r[1]) for r in results)))
    AUTH_W = min(20, max(6, max(len(r[3]) for r in results)))
    MSG_W  = min(55, max(11, max(len(r[4]) for r in results)))

    header = (
        f"{'DAYS':>{DAYS_W}}  "
        f"{'FILE':<{FILE_W}}  "
        f"{'AUTHOR':<{AUTH_W}}  "
        f"LAST COMMIT"
    )
    sep_len = DAYS_W + 2 + FILE_W + 2 + AUTH_W + 2 + MSG_W
    separator = "─" * min(len(header), sep_len)

    lines = [header, separator]
    for days, filepath, _date, author, message in results:
        colored = age_color(days, use_color)
        pad = ' ' * (DAYS_W - len(str(days)))
        day_col = pad + colored

        file_col = truncate(filepath, FILE_W)
        auth_col = truncate(author, AUTH_W)
        msg_col  = truncate(message, MSG_W)

        lines.append(
            f"{day_col}  {file_col:<{FILE_W}}  {auth_col:<{AUTH_W}}  {msg_col}"
        )

    lines.append('')
    lines.append(f"{len(results)} file(s)")
    return lines


def format_csv(results):
    """Format results as CSV. Returns list of lines."""
    def q(s):
        return '"' + s.replace('"', '""') + '"'

    lines = ['days,file,date,author,message']
    for days, filepath, date_str, author, message in results:
        lines.append(f"{days},{q(filepath)},{q(date_str)},{q(author)},{q(message)}")
    return lines


def main():
    parser = argparse.ArgumentParser(
        prog='git-age',
        description='Show how old each tracked file in a git repo is by last commit.',
        epilog='Files are sorted oldest-first (most days since last commit at top).',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        'path', nargs='?', default=None,
        help='directory or file to check (default: entire repo)',
    )
    parser.add_argument(
        '--threshold', type=int, metavar='N',
        help='only show files untouched for N or more days',
    )
    parser.add_argument(
        '--no-color', action='store_true',
        help='disable color output',
    )
    parser.add_argument(
        '--format', choices=['table', 'csv'], default='table',
        dest='fmt',
        help='output format (default: table)',
    )

    args = parser.parse_args()

    repo_root, err = find_repo_root()
    if err:
        print("error: not a git repository (or git not found)", file=sys.stderr)
        sys.exit(1)

    git_path = resolve_path_for_git(repo_root, args.path)

    tracked, err = get_tracked_files(repo_root, git_path)
    if err:
        print(f"error getting tracked files: {err}", file=sys.stderr)
        sys.exit(1)

    if not tracked:
        msg = "No tracked files found"
        if args.path:
            msg += f" in {args.path!r}"
        print(msg + ".", file=sys.stderr)
        sys.exit(0)

    file_ages, err = get_file_ages_bulk(repo_root, git_path)
    if err:
        print(f"error reading git log: {err}", file=sys.stderr)
        sys.exit(1)

    results = []
    for filepath in tracked:
        if filepath not in file_ages:
            continue
        date_str, author, message = file_ages[filepath]
        days = parse_days(date_str)
        if days is None:
            continue
        if args.threshold is not None and days < args.threshold:
            continue
        results.append((days, filepath, date_str, author, message))

    results.sort(key=lambda x: -x[0])  # oldest first

    if not results:
        if args.threshold is not None:
            print(f"No files untouched for {args.threshold}+ days.", file=sys.stderr)
        else:
            print("No results.", file=sys.stderr)
        sys.exit(0)

    use_color = not args.no_color and sys.stdout.isatty()

    if args.fmt == 'csv':
        lines = format_csv(results)
    else:
        lines = format_table(results, use_color)

    print('\n'.join(lines))


if __name__ == '__main__':
    main()
