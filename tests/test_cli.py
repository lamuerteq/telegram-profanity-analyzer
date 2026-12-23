# -*- coding: utf-8 -*-
"""Тесты командной строки и интерактивного режима."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from profanity_analyzer import cli  # noqa: E402
from profanity_analyzer.console import resolve_selection  # noqa: E402


def run_main(args, cwd=ROOT):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("NO_COLOR", None)
    env.pop("FORCE_COLOR", None)
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "main.py")] + args,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=90,
    )
    return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")


def write_sample_export(directory):
    data = {
        "name": "Тестовый чат",
        "type": "private_group",
        "messages": [
            {"id": 1, "type": "service", "date": "2026-01-01T11:00:00", "action": "invite_members"},
            {"id": 2, "type": "message", "date": "2026-01-01T12:00:00", "from": "Вася", "from_id": "user1", "text": "Привет"},
            {"id": 3, "type": "message", "date": "2026-01-01T12:01:00", "from": "Вася", "from_id": "user1", "text": "Ну ты и хуй"},
            {"id": 4, "type": "message", "date": "2026-01-01T12:02:00", "from": "Аня", "from_id": "user2", "text": "Как дела?"},
            {"id": 5, "type": "message", "date": "2026-01-01T12:03:00", "from": "Петя", "from_id": "user3", "text": "Да пошёл ты, мудак"},
        ],
    }
    path = os.path.join(directory, "result.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    return path


class FakeTTY(io.StringIO):
    def isatty(self):
        return True


class TestResolveSelection(unittest.TestCase):
    USERS = [
        ("user1", "Артём", 10),
        ("user2", "Даша", 9),
        ("user3", "Кирилл", 8),
        ("user4", "Лиза", 7),
        ("user5", "Макс", 6),
    ]

    def test_numbers(self):
        selected, errors = resolve_selection("1,3,7", self.USERS)
        self.assertEqual(errors, ["Номер 7 вне списка (1-5)"])
        self.assertEqual(selected, [])

    def test_numbers_ok(self):
        selected, errors = resolve_selection("1, 3,5", self.USERS)
        self.assertEqual(errors, [])
        self.assertEqual([row[0] for row in selected], ["user1", "user3", "user5"])

    def test_ranges(self):
        selected, errors = resolve_selection("2-4", self.USERS)
        self.assertEqual(errors, [])
        self.assertEqual([row[0] for row in selected], ["user2", "user3", "user4"])
        selected, errors = resolve_selection("4 - 2", self.USERS)
        self.assertEqual(errors, [])
        self.assertEqual([row[0] for row in selected], ["user2", "user3", "user4"])

    def test_names_and_ids(self):
        selected, errors = resolve_selection("даша", self.USERS)
        self.assertEqual(errors, [])
        self.assertEqual([row[0] for row in selected], ["user2"])
        selected, errors = resolve_selection("user4, артём", self.USERS)
        self.assertEqual(errors, [])
        self.assertEqual([row[0] for row in selected], ["user1", "user4"])

    def test_all(self):
        for spec in ("all", "все", "*"):
            selected, errors = resolve_selection(spec, self.USERS)
            self.assertEqual(errors, [])
            self.assertEqual(len(selected), 5)

    def test_errors(self):
        selected, errors = resolve_selection("несуществующий", self.USERS)
        self.assertTrue(errors)
        self.assertEqual(selected, [])
        selected, errors = resolve_selection("1, нетакого", self.USERS)
        self.assertEqual(selected, [])
        self.assertTrue(any("нетакого" in e for e in errors))
        self.assertEqual(resolve_selection("  ", self.USERS), ([], ["Пустой выбор"]))


class TestCliSubprocess(unittest.TestCase):
    def test_demo_quiet_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run_main(
                ["--demo", "--all", "--txt", "--html", "--json", "--out", tmp, "--no-color", "--quiet"]
            )
            self.assertEqual(code, 0, err)
            files = sorted(os.listdir(tmp))
            self.assertEqual(len(files), 3, files)
            self.assertTrue(any(name.endswith(".html") for name in files))
            self.assertTrue(any(name.endswith(".txt") for name in files))
            self.assertTrue(any(name.endswith(".json") for name in files))
            self.assertIn("TXT-отчёт", out)
            self.assertIn("HTML-отчёт", out)
            self.assertIn("JSON-отчёт", out)
            self.assertNotIn("РЕЙТИНГ", out)

    def test_demo_leaderboard_output(self):
        code, out, err = run_main(["--demo", "--all", "--no-color"])
        self.assertEqual(code, 0, err)
        self.assertIn("РЕЙТИНГ: КТО МАТЕРИТСЯ БОЛЬШЕ", out)
        self.assertIn("Артём", out)
        self.assertIn("Мат-чемпион", out)
        self.assertIn("Святоши: Лиза", out)
        self.assertIn("Топ-слова", out)

    def test_list_users(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_sample_export(tmp)
            code, out, err = run_main([path, "--list-users", "--no-color"])
            self.assertEqual(code, 0, err)
            self.assertIn("УЧАСТНИКИ ЧАТА — 3", out)
            self.assertIn("Аня", out)
            self.assertIn("Вася", out)
            self.assertIn("Петя", out)

    def test_users_filter_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_sample_export(tmp)
            out_dir = os.path.join(tmp, "rep")
            code, out, err = run_main([path, "--users", "вася", "--txt", "--html", "--quiet", "--no-color", "--out", out_dir])
            self.assertEqual(code, 0, err)
            txt_path = [os.path.join(out_dir, n) for n in os.listdir(out_dir) if n.endswith(".txt")][0]
            with open(txt_path, encoding="utf-8") as handle:
                txt = handle.read()
            self.assertIn("Вася", txt)
            self.assertNotIn("Аня", txt)
            self.assertNotIn("Петя", txt)
            self.assertIn("**хуй**", txt)

    def test_unknown_user_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_sample_export(tmp)
            code, out, err = run_main([path, "--users", "нетакого", "--no-color"])
            self.assertEqual(code, 2)
            self.assertIn("Не нашёл участника", err)

    def test_missing_file_fails(self):
        code, out, err = run_main([os.path.join(ROOT, "definitely_missing.json"), "--all", "--no-color"])
        self.assertEqual(code, 2)
        self.assertIn("Не нашёл JSON-экспорт", err)

    def test_broken_json_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "broken.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{oops")
            code, out, err = run_main([path, "--all", "--no-color"])
            self.assertEqual(code, 2)
            self.assertIn("повреждён", err)

    def test_directory_as_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_sample_export(tmp)
            code, out, err = run_main([tmp, "--all", "--no-color"])
            self.assertEqual(code, 0, err)
            self.assertIn("Тестовый чат", out)
            self.assertIn("Вася", out)


class TestFrozenPaths(unittest.TestCase):
    def test_frozen_mode_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_exe = os.path.join(tmp, "TelegramProfanityAnalyzer.exe")
            with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", fake_exe):
                self.assertTrue(cli.is_frozen())
                self.assertEqual(cli.app_dir(), tmp)
                self.assertEqual(cli.default_out_dir(), os.path.join(tmp, "reports"))
                self.assertEqual(cli.search_bases()[0], tmp)
            self.assertFalse(cli.is_frozen())

    def test_not_frozen_paths(self):
        self.assertFalse(cli.is_frozen())
        self.assertEqual(cli.default_out_dir(), "reports")
        self.assertEqual(cli.search_bases()[0], os.getcwd())
        self.assertIn(ROOT, cli.search_bases())


class TestInteractive(unittest.TestCase):
    def test_interactive_select_and_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            stderr = io.StringIO()
            with mock.patch("sys.stdin", FakeTTY()):
                with mock.patch("builtins.input", side_effect=["1,2", "2", "3", "0"]):
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        code = cli.run(["--demo", "--out", tmp, "--no-color"])
            out = stdout.getvalue()
            self.assertEqual(code, 0, stderr.getvalue())
            self.assertIn("УЧАСТНИКИ ЧАТА — 5", out)
            self.assertIn("Мат-чемпион", out)
            self.assertIn("TXT-отчёт", out)
            self.assertIn("HTML-отчёт", out)
            self.assertIn("Пока!", out)
            files = os.listdir(tmp)
            self.assertTrue(any(name.endswith(".txt") for name in files), files)
            self.assertTrue(any(name.endswith(".html") for name in files), files)
            self.assertFalse(any(name.endswith(".json") for name in files), files)

    def test_interactive_show_messages_and_switch_users(self):
        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            stderr = io.StringIO()
            # 1) выбираем всех, 2) показать сообщения, 3) выбрать других, 4) выход из выбора
            with mock.patch("sys.stdin", FakeTTY()):
                with mock.patch("builtins.input", side_effect=["all", "1", "6", "q"]):
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        code = cli.run(["--demo", "--out", tmp, "--no-color"])
            out = stdout.getvalue()
            self.assertEqual(code, 0, stderr.getvalue())
            self.assertIn("СООБЩЕНИЯ С МАТОМ", out)
            self.assertIn("ВЫБОР УЧАСТНИКОВ", out)
            self.assertEqual(out.count("УЧАСТНИКИ ЧАТА — 5"), 2)

    def test_interactive_invalid_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            with mock.patch("sys.stdin", FakeTTY()):
                with mock.patch("builtins.input", side_effect=["2", "9", "0"]):
                    with contextlib.redirect_stdout(stdout):
                        code = cli.run(["--demo", "--out", tmp, "--no-color"])
            self.assertEqual(code, 0)
            self.assertIn("Нет такого пункта", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
