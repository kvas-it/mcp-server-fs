import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import server


class ConfinementTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(os.path.realpath(tmp.name))

        self.root = base / "root"
        self.root.mkdir()
        self.inside = self.root / "inside.txt"
        self.inside.write_text("hello")

        # Shares a name prefix with the root, to catch naive prefix checks.
        self.outside = base / "root-outside"
        self.outside.mkdir()
        self.secret = self.outside / "secret.txt"
        self.secret.write_text("secret")

        patcher = mock.patch.object(server, "ROOTS", [self.root])
        patcher.start()
        self.addCleanup(patcher.stop)

        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)

    def assert_refused(self, func, *args):
        with self.assertRaises(PermissionError) as ctx:
            func(*args)
        # Distinguish our refusal from an OS-level permission error.
        self.assertIsNone(ctx.exception.errno)

    def test_operations_inside_root(self):
        server.write_file("a.txt", "one")
        server.edit_file("a.txt", [("one", "two")])
        self.assertEqual(server.read_file(str(self.root / "a.txt")), "two")
        server.mkdir("d/e")
        server.cp("a.txt", "d")
        server.cp("d", "d2")
        server.mv("a.txt", "d/e")
        self.assertEqual(server.grep("two", "d2"), ["d2/a.txt:1:two"])
        server.rm("d2/a.txt")
        server.rmdir("d")
        self.assertEqual(sorted(server.ls(".")), ["d2", "inside.txt"])

    def test_outside_paths_refused(self):
        os.symlink(self.outside, "link")
        for outside in (str(self.outside), "../root-outside", "link"):
            secret = f"{outside}/secret.txt"
            new = f"{outside}/new"
            calls = [
                (server.ls, outside),
                (server.cd, outside),
                (server.work_on, outside),
                (server.read_file, secret),
                (server.read_files, [secret]),
                (server.write_file, new, "x"),
                (server.edit_file, secret, [("secret", "x")]),
                (server.summary, secret),
                (server.summarize, [secret]),
                (server.mkdir, new),
                (server.rm, secret),
                (server.rmdir, outside),
                (server.cp, secret, "stolen"),
                (server.cp, "inside.txt", new),
                (server.mv, secret, "stolen"),
                (server.mv, "inside.txt", new),
                (server.grep, "secret", outside),
                (server.ruff_check, [secret]),
                (server.ruff_format, [secret]),
            ]
            for func, *args in calls:
                with self.subTest(func=func.__name__, outside=outside):
                    self.assert_refused(func, *args)

        self.assertEqual(os.listdir(self.outside), ["secret.txt"])
        self.assertEqual(self.secret.read_text(), "secret")
        self.assertEqual(self.inside.read_text(), "hello")

    def test_nested_symlinks_do_not_leak(self):
        os.mkdir("d")
        os.symlink(self.secret, "d/link")
        self.assertEqual(server.grep("secret", "d"), [])
        server.cp("d", "copy")
        self.assertTrue(os.path.islink("copy/link"))

    def test_cp_into_directory_does_not_write_through_symlink(self):
        os.mkdir("d")
        os.symlink(self.secret, "d/inside.txt")
        self.assert_refused(server.cp, "inside.txt", "d")
        self.assertEqual(self.secret.read_text(), "secret")

    def test_links_located_outside_are_not_removed(self):
        link = self.outside / "link"
        link.symlink_to(self.inside)
        self.assert_refused(server.rm, str(link))
        self.assert_refused(server.mv, str(link), "moved")
        self.assert_refused(server.mv, "inside.txt", str(link))
        self.assertTrue(link.is_symlink())

    def test_rm_removes_link_and_not_target(self):
        os.symlink(self.inside, "link")
        server.rm("link")
        self.assertFalse(os.path.lexists("link"))
        self.assertTrue(self.inside.exists())

    def test_ruff(self):
        Path("a.py").write_text("x  =  1\n")
        self.assertEqual(server.ruff_check(["."])["exit_code"], 0)
        self.assertEqual(server.ruff_format(["a.py"])["exit_code"], 0)
        self.assertEqual(Path("a.py").read_text(), "x = 1\n")

    def test_ruff_does_not_follow_symlinks_outside(self):
        target = self.outside / "code.py"
        target.write_text("x  =  1\n")
        os.symlink(target, "link.py")
        Path("ruff.toml").write_text('lint.exclude = ["link.py"]\n')
        self.assert_refused(server.ruff_check, ["."])
        self.assert_refused(server.ruff_format, ["."])
        self.assertEqual(target.read_text(), "x  =  1\n")

    def test_ruff_paths_are_not_options(self):
        result = server.ruff_check(["--version"])
        self.assertNotEqual(result["exit_code"], 0)

    def test_everything_refused_without_roots(self):
        with mock.patch.object(server, "ROOTS", []):
            self.assert_refused(server.read_file, "inside.txt")


class ConfigurationTest(unittest.TestCase):
    def run_server_code(self, code, **env):
        base_env = {k: v for k, v in os.environ.items() if not k.startswith("MCP_FS_")}
        return subprocess.run(
            [sys.executable, "-c", f"import server; {code}"],
            env={**base_env, **env},
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    def test_roots_from_environment(self):
        roots = os.pathsep.join(["~", "/"])
        output = self.run_server_code("print(*server.ROOTS)", MCP_FS_ROOTS=roots)
        self.assertEqual(output, f"{os.path.realpath(Path.home())} /")
        self.assertEqual(self.run_server_code("print(server.ROOTS)"), "[]")

    def test_shell_is_opt_in(self):
        code = (
            "import asyncio; "
            "print('shell_command' in "
            "[t.name for t in asyncio.run(server.mcp.list_tools())])"
        )
        self.assertEqual(self.run_server_code(code), "False")
        self.assertEqual(self.run_server_code(code, MCP_FS_ALLOW_SHELL="1"), "True")


if __name__ == "__main__":
    unittest.main()
