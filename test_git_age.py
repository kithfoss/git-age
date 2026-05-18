#!/usr/bin/env python3
"""Tests for git-age."""

import datetime
import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from io import StringIO

sys.path.insert(0, str(Path(__file__).parent))
from git_age import (
    run_git, find_repo_root, resolve_path_for_git,
    get_tracked_files, get_file_ages_bulk,
    parse_days, age_color, truncate,
    format_table, format_csv, main,
)


# ── parse_days ──────────────────────────────────────────────────────────────

class TestParseDays(unittest.TestCase):

    def test_date_with_timezone_offset(self):
        # A date in the past should return a positive number of days
        past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)
        date_str = past.strftime('%Y-%m-%d %H:%M:%S +0000')
        self.assertEqual(parse_days(date_str), 10)

    def test_date_today_returns_zero(self):
        now = datetime.datetime.now(datetime.timezone.utc)
        date_str = now.strftime('%Y-%m-%d %H:%M:%S +0000')
        self.assertEqual(parse_days(date_str), 0)

    def test_date_365_days_ago(self):
        past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=365)
        date_str = past.strftime('%Y-%m-%d %H:%M:%S +0000')
        self.assertEqual(parse_days(date_str), 365)

    def test_invalid_date_returns_none(self):
        self.assertIsNone(parse_days('not-a-date'))

    def test_none_returns_none(self):
        self.assertIsNone(parse_days(None))

    def test_empty_string_returns_none(self):
        self.assertIsNone(parse_days(''))

    def test_date_without_timezone_treated_as_utc(self):
        # fromisoformat with no tz info → treated as UTC
        past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=5)
        date_str = past.strftime('%Y-%m-%d %H:%M:%S')  # no timezone
        result = parse_days(date_str)
        self.assertIsNotNone(result)
        self.assertGreaterEqual(result, 4)  # allow 1-day fuzz

    def test_future_date_returns_zero_not_negative(self):
        future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=5)
        date_str = future.strftime('%Y-%m-%d %H:%M:%S +0000')
        self.assertEqual(parse_days(date_str), 0)


# ── age_color ────────────────────────────────────────────────────────────────

class TestAgeColor(unittest.TestCase):

    def test_no_color_mode_returns_plain_string(self):
        self.assertEqual(age_color(45, False), '45')
        self.assertEqual(age_color(200, False), '200')
        self.assertEqual(age_color(400, False), '400')

    def test_green_under_90_days(self):
        result = age_color(45, True)
        self.assertIn('32m', result)   # green ANSI
        self.assertIn('45', result)

    def test_yellow_90_to_364_days(self):
        result = age_color(90, True)
        self.assertIn('33m', result)   # yellow
        result2 = age_color(200, True)
        self.assertIn('33m', result2)

    def test_red_365_plus_days(self):
        result = age_color(365, True)
        self.assertIn('31m', result)   # red
        result2 = age_color(500, True)
        self.assertIn('31m', result2)

    def test_color_contains_reset_code(self):
        result = age_color(10, True)
        self.assertIn('\033[0m', result)

    def test_zero_days_green(self):
        result = age_color(0, True)
        self.assertIn('32m', result)

    def test_89_days_green(self):
        result = age_color(89, True)
        self.assertIn('32m', result)

    def test_364_days_yellow(self):
        result = age_color(364, True)
        self.assertIn('33m', result)


# ── truncate ─────────────────────────────────────────────────────────────────

class TestTruncate(unittest.TestCase):

    def test_short_string_unchanged(self):
        self.assertEqual(truncate('hello', 10), 'hello')

    def test_exact_length_unchanged(self):
        self.assertEqual(truncate('hello', 5), 'hello')

    def test_truncated_with_ellipsis(self):
        result = truncate('hello world', 8)
        self.assertEqual(len(result), 8)
        self.assertTrue(result.endswith('…'))

    def test_truncated_content_is_prefix(self):
        result = truncate('abcdefghij', 6)
        self.assertEqual(result, 'abcde…')

    def test_maxlen_one(self):
        result = truncate('hello', 1)
        self.assertEqual(result, '…')


# ── get_tracked_files ────────────────────────────────────────────────────────

class TestGetTrackedFiles(unittest.TestCase):

    @patch('git_age.run_git')
    def test_returns_list_of_files(self, mock_run):
        mock_run.return_value = ('src/main.py\nREADME.md\ntests/test.py\n', None)
        files, err = get_tracked_files('/repo')
        self.assertIsNone(err)
        self.assertEqual(files, ['src/main.py', 'README.md', 'tests/test.py'])

    @patch('git_age.run_git')
    def test_empty_repo_returns_empty_list(self, mock_run):
        mock_run.return_value = ('', None)
        files, err = get_tracked_files('/repo')
        self.assertIsNone(err)
        self.assertEqual(files, [])

    @patch('git_age.run_git')
    def test_git_error_returned(self, mock_run):
        mock_run.return_value = (None, 'not a git repository')
        files, err = get_tracked_files('/repo')
        self.assertIsNone(files)
        self.assertIn('not a git', err)

    @patch('git_age.run_git')
    def test_blank_lines_filtered(self, mock_run):
        mock_run.return_value = ('a.py\n\nb.py\n', None)
        files, err = get_tracked_files('/repo')
        self.assertEqual(files, ['a.py', 'b.py'])


# ── get_file_ages_bulk ────────────────────────────────────────────────────────

class TestGetFileAgesBulk(unittest.TestCase):

    @patch('git_age.run_git')
    def test_parses_single_commit(self, mock_run):
        log_output = (
            '|COMMIT|2026-05-01 10:00:00 +0000|Alice|add readme\n'
            '\n'
            'README.md\n'
            'src/main.py\n'
        )
        mock_run.return_value = (log_output, None)
        ages, err = get_file_ages_bulk('/repo')
        self.assertIsNone(err)
        self.assertIn('README.md', ages)
        self.assertIn('src/main.py', ages)
        self.assertEqual(ages['README.md'][1], 'Alice')
        self.assertEqual(ages['README.md'][2], 'add readme')

    @patch('git_age.run_git')
    def test_keeps_most_recent_for_duplicate_files(self, mock_run):
        log_output = (
            '|COMMIT|2026-05-10 10:00:00 +0000|Bob|update main\n'
            '\n'
            'src/main.py\n'
            '\n'
            '|COMMIT|2026-04-01 10:00:00 +0000|Alice|initial commit\n'
            '\n'
            'src/main.py\n'
            'README.md\n'
        )
        mock_run.return_value = (log_output, None)
        ages, err = get_file_ages_bulk('/repo')
        self.assertIsNone(err)
        # src/main.py should have Bob's more recent commit
        self.assertEqual(ages['src/main.py'][1], 'Bob')
        self.assertEqual(ages['src/main.py'][2], 'update main')
        # README.md only in second commit
        self.assertEqual(ages['README.md'][1], 'Alice')

    @patch('git_age.run_git')
    def test_empty_log_returns_empty_dict(self, mock_run):
        mock_run.return_value = ('', None)
        ages, err = get_file_ages_bulk('/repo')
        self.assertIsNone(err)
        self.assertEqual(ages, {})

    @patch('git_age.run_git')
    def test_git_error_returned(self, mock_run):
        mock_run.return_value = (None, 'fatal: not a repo')
        ages, err = get_file_ages_bulk('/repo')
        self.assertIsNone(ages)
        self.assertIn('not a repo', err)

    @patch('git_age.run_git')
    def test_message_with_pipe_character(self, mock_run):
        # Pipe in commit message shouldn't break parsing (split limit of 4)
        log_output = (
            '|COMMIT|2026-05-01 10:00:00 +0000|Dev|feat: add foo|bar feature\n'
            '\n'
            'foo.py\n'
        )
        mock_run.return_value = (log_output, None)
        ages, err = get_file_ages_bulk('/repo')
        self.assertIsNone(err)
        self.assertIn('foo.py', ages)
        self.assertIn('feat: add foo|bar feature', ages['foo.py'][2])

    @patch('git_age.run_git')
    def test_commit_with_no_message(self, mock_run):
        log_output = (
            '|COMMIT|2026-05-01 10:00:00 +0000|Dev|\n'
            '\n'
            'file.py\n'
        )
        mock_run.return_value = (log_output, None)
        ages, err = get_file_ages_bulk('/repo')
        self.assertIsNone(err)
        self.assertIn('file.py', ages)
        self.assertEqual(ages['file.py'][2], '')


# ── format_csv ───────────────────────────────────────────────────────────────

class TestFormatCsv(unittest.TestCase):

    def test_header_row(self):
        lines = format_csv([])
        self.assertEqual(lines[0], 'days,file,date,author,message')

    def test_single_row(self):
        results = [(30, 'src/main.py', '2026-04-14 10:00:00 +0000', 'Alice', 'fix bug')]
        lines = format_csv(results)
        self.assertEqual(len(lines), 2)
        self.assertIn('30', lines[1])
        self.assertIn('src/main.py', lines[1])
        self.assertIn('Alice', lines[1])

    def test_quotes_fields(self):
        results = [(5, 'a.py', '2026-01-01 00:00:00 +0000', 'Dev', 'msg')]
        lines = format_csv(results)
        self.assertIn('"a.py"', lines[1])
        self.assertIn('"Dev"', lines[1])

    def test_escapes_quotes_in_message(self):
        results = [(1, 'f.py', '2026-01-01 00:00:00 +0000', 'Dev', 'said "hello"')]
        lines = format_csv(results)
        self.assertIn('""hello""', lines[1])


# ── format_table ─────────────────────────────────────────────────────────────

class TestFormatTable(unittest.TestCase):

    def test_empty_returns_empty_list(self):
        self.assertEqual(format_table([], False), [])

    def test_has_header_and_separator(self):
        results = [(10, 'a.py', '2026-01-01 00:00:00 +0000', 'Dev', 'initial')]
        lines = format_table(results, False)
        self.assertTrue(any('DAYS' in l for l in lines))
        self.assertTrue(any('FILE' in l for l in lines))
        self.assertTrue(any('AUTHOR' in l for l in lines))

    def test_file_count_footer(self):
        results = [
            (10, 'a.py', '2026-01-01 00:00:00 +0000', 'Dev', 'msg'),
            (5, 'b.py', '2026-04-01 00:00:00 +0000', 'Dev', 'msg'),
        ]
        lines = format_table(results, False)
        footer = [l for l in lines if 'file(s)' in l]
        self.assertTrue(len(footer) > 0)
        self.assertIn('2', footer[0])

    def test_oldest_first_order_preserved(self):
        results = [
            (100, 'old.py', '2026-01-01 00:00:00 +0000', 'Dev', 'old'),
            (5, 'new.py', '2026-04-01 00:00:00 +0000', 'Dev', 'new'),
        ]
        lines = format_table(results, False)
        data_lines = [l for l in lines if 'old.py' in l or 'new.py' in l]
        self.assertIn('old.py', data_lines[0])
        self.assertIn('new.py', data_lines[1])

    def test_no_color_mode_no_ansi_codes(self):
        results = [(400, 'f.py', '2026-01-01 00:00:00 +0000', 'Dev', 'msg')]
        lines = format_table(results, False)
        for line in lines:
            self.assertNotIn('\033[', line)


# ── main() integration ────────────────────────────────────────────────────────

class TestMain(unittest.TestCase):

    def _run_main(self, argv, mock_root, mock_files, mock_ages):
        with patch('sys.argv', ['git-age'] + argv), \
             patch('git_age.find_repo_root', return_value=(mock_root, None)), \
             patch('git_age.get_tracked_files', return_value=(mock_files, None)), \
             patch('git_age.get_file_ages_bulk', return_value=(mock_ages, None)), \
             patch('sys.stdout', new_callable=StringIO) as mock_out, \
             patch('sys.stderr', new_callable=StringIO):
            try:
                main()
            except SystemExit:
                pass
            return mock_out.getvalue()

    def test_basic_output_contains_filename(self):
        ages = {'README.md': ('2026-01-01 10:00:00 +0000', 'Dev', 'initial')}
        out = self._run_main([], '/repo', ['README.md'], ages)
        self.assertIn('README.md', out)

    def test_sorted_oldest_first(self):
        ages = {
            'new.py': ('2026-05-01 00:00:00 +0000', 'Dev', 'recent'),
            'old.py': ('2025-01-01 00:00:00 +0000', 'Dev', 'ancient'),
        }
        out = self._run_main([], '/repo', ['new.py', 'old.py'], ages)
        old_pos = out.index('old.py')
        new_pos = out.index('new.py')
        self.assertLess(old_pos, new_pos)

    def test_threshold_filters_recent_files(self):
        ages = {
            'old.py': ('2025-01-01 00:00:00 +0000', 'Dev', 'ancient'),
            'new.py': ('2026-05-13 00:00:00 +0000', 'Dev', 'fresh'),
        }
        out = self._run_main(['--threshold', '180'], '/repo', ['old.py', 'new.py'], ages)
        self.assertIn('old.py', out)
        self.assertNotIn('new.py', out)

    def test_csv_format(self):
        ages = {'a.py': ('2026-01-01 00:00:00 +0000', 'Dev', 'msg')}
        out = self._run_main(['--format', 'csv'], '/repo', ['a.py'], ages)
        self.assertIn('days,file,date,author,message', out)

    def test_not_a_repo_exits(self):
        with patch('sys.argv', ['git-age']), \
             patch('git_age.find_repo_root', return_value=(None, 'not a repo')), \
             patch('sys.stderr', new_callable=StringIO):
            with self.assertRaises(SystemExit) as cm:
                main()
            self.assertEqual(cm.exception.code, 1)

    def test_no_tracked_files_exits_zero(self):
        with patch('sys.argv', ['git-age']), \
             patch('git_age.find_repo_root', return_value=('/repo', None)), \
             patch('git_age.get_tracked_files', return_value=([], None)), \
             patch('sys.stderr', new_callable=StringIO):
            with self.assertRaises(SystemExit) as cm:
                main()
            self.assertEqual(cm.exception.code, 0)

    def test_threshold_no_match_exits_zero(self):
        ages = {'new.py': ('2026-05-13 00:00:00 +0000', 'Dev', 'fresh')}
        with patch('sys.argv', ['git-age', '--threshold', '9999']), \
             patch('git_age.find_repo_root', return_value=('/repo', None)), \
             patch('git_age.get_tracked_files', return_value=(['new.py'], None)), \
             patch('git_age.get_file_ages_bulk', return_value=(ages, None)), \
             patch('sys.stderr', new_callable=StringIO):
            with self.assertRaises(SystemExit) as cm:
                main()
            self.assertEqual(cm.exception.code, 0)


if __name__ == '__main__':
    unittest.main()
