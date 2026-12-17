"""Build safety (review #8, #14): the builder never deletes a directory it did not create, and every distribution
passes a secret scan whose findings never echo the secret.

Run: python3 -m unittest discover -s tests
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "scripts/build-distributions.py"


def load_build(root: Path):
    spec = importlib.util.spec_from_file_location("build_distributions", root / "scripts/build-distributions.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_key() -> str:
    # Assembled at run time so no key-shaped literal sits in the repository.
    return "cx" + "_" + "Zq7Lm2Pw9Rt4Vx8Ny3Kb6Hd1"


class OutputGuard(unittest.TestCase):
    """check_out_dir refuses every target the build must not create in or replace."""

    @classmethod
    def setUpClass(cls):
        cls.build = load_build(ROOT)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def assertRefused(self, path: Path, fragment: str):
        with self.assertRaises(SystemExit) as ctx:
            self.build.check_out_dir(path)
        self.assertIn(fragment, str(ctx.exception))

    def test_refuses_repo_root_and_its_ancestors(self):
        self.assertRefused(ROOT, "repository root")
        self.assertRefused(ROOT / ".", "repository root")
        self.assertRefused(ROOT.parent, "repository root")
        self.assertRefused(Path(ROOT.anchor), "repository root")

    def test_refuses_source_directories_and_paths_inside_them(self):
        for rel in ("skills", "skills/new-out", "src/plugins", "scripts", "schemas", "assets", "tests", ".git", ".github"):
            self.assertRefused(ROOT / rel, "source path")

    def test_refuses_a_symlink_to_a_source_directory(self):
        link = self.tmp / "dist"
        link.symlink_to(ROOT / "skills", target_is_directory=True)
        self.assertRefused(link, "source path")
        self.assertTrue((ROOT / "skills/cryptyx/SKILL.md").is_file())

    def test_refuses_a_path_outside_the_repo_and_temp(self):
        outside = Path(ROOT.anchor) / "cryptyx-build-guard-test-never-created"
        self.assertRefused(outside, "outside the repository")
        self.assertFalse(outside.exists())

    def test_refuses_the_temp_directory_itself(self):
        self.assertRefused(Path(tempfile.gettempdir()), "refusing output")

    def test_refuses_an_existing_unmarked_directory_and_leaves_it_alone(self):
        work = self.tmp / "work"
        work.mkdir()
        (work / "notes.txt").write_text("keep me")
        self.assertRefused(work, "without the .cryptyx-dist marker")
        result = subprocess.run([sys.executable, str(BUILD), str(work)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("without the .cryptyx-dist marker", result.stderr)
        self.assertEqual((work / "notes.txt").read_text(), "keep me")
        self.assertEqual([p.name for p in work.iterdir()], ["notes.txt"])

    def test_refuses_an_existing_file(self):
        f = self.tmp / "dist"
        f.write_text("not a directory")
        self.assertRefused(f, "not a directory")

    def test_cli_refuses_the_repo_root(self):
        result = subprocess.run([sys.executable, str(BUILD), "."], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("repository root", result.stderr)
        self.assertTrue((ROOT / "skills/cryptyx/SKILL.md").is_file())

    def test_accepts_new_empty_and_marked_directories(self):
        self.assertEqual(self.build.check_out_dir(self.tmp / "dist"), (self.tmp / "dist").resolve())
        (self.tmp / "empty").mkdir()
        self.build.check_out_dir(self.tmp / "empty")
        self.build.check_out_dir(ROOT / "dist-guard-test-never-created")
        self.assertFalse((ROOT / "dist-guard-test-never-created").exists())


class MarkedRebuild(unittest.TestCase):
    """A build writes the marker; a second build replaces only that directory; a failed build changes nothing."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_rebuild_replaces_a_marked_directory(self):
        out = self.tmp / "dist"
        subprocess.run([sys.executable, str(BUILD), str(out)], check=True, capture_output=True)
        self.assertTrue((out / ".cryptyx-dist").is_file())
        (out / "stale.txt").write_text("from an earlier build")
        subprocess.run([sys.executable, str(BUILD), str(out)], check=True, capture_output=True)
        self.assertTrue((out / ".cryptyx-dist").is_file())
        self.assertFalse((out / "stale.txt").exists())
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["dist"], "no staging directory left behind")

    def test_failed_build_keeps_the_previous_output(self):
        build = load_build(ROOT)
        out = self.tmp / "dist"
        build.build(out)
        before = sorted(p.relative_to(out).as_posix() for p in out.rglob("*"))

        def broken(stage: Path, version: str) -> str:
            (stage / "partial").write_text("x")
            build.fail("simulated failure")
            return ""

        build.build_packages = broken
        with self.assertRaises(SystemExit):
            build.build(out)
        self.assertEqual(sorted(p.relative_to(out).as_posix() for p in out.rglob("*")), before)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["dist"], "no staging directory left behind")


class SecretScanEveryDistribution(unittest.TestCase):
    """A key planted in a file that ships only in the non-ChatGPT packages fails the build, and no log line carries it."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "repo"
        shutil.copytree(ROOT, self.repo, ignore=shutil.ignore_patterns(".git", "dist", "__pycache__"))

    def run_build(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.repo / "scripts/build-distributions.py"), "dist"], capture_output=True, text=True
        )

    def test_clean_copy_builds(self):
        result = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("secret scan passed on every distribution", result.stdout)

    def test_planted_key_fails_the_build_without_echoing_it(self):
        key = fake_key()
        readme = self.repo / "src/plugins/README.md"  # copied into the portable, Claude, Cursor and Codex packages
        readme.write_text(readme.read_text() + f"\nExample: {key}\n")
        result = self.run_build()
        log = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("secret scan of the distributions", log)
        self.assertIn("possible CRYPTYX API key", log)
        self.assertIn("cryptyx-claude-v", log)
        self.assertIn("README.md:", log)
        self.assertNotIn(key, log)
        self.assertNotIn(key[3:15], log)
        self.assertFalse((self.repo / "dist").exists(), "a failed build writes no output")

    def test_planted_key_in_a_skill_fails_the_chatgpt_check_without_echoing_it(self):
        key = fake_key()
        skill = self.repo / "skills/cryptyx/SKILL.md"
        skill.write_text(skill.read_text() + f"\nExample: {key}\n")
        result = self.run_build()
        log = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("possible CRYPTYX API key", log)
        self.assertNotIn(key, log)
        self.assertNotIn(key[3:15], log)


class SecretFindingFormat(unittest.TestCase):
    def test_finding_names_file_line_and_category_only(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import chatgpt_zip_check

        key = fake_key()
        findings = chatgpt_zip_check.secret_findings("skills/x/SKILL.md", f"line one\nkey {key}\n")
        self.assertEqual(findings, ["skills/x/SKILL.md:2: possible CRYPTYX API key (value withheld)"])
        live = "cx" + "_live_" + "a1" * 16
        self.assertTrue(chatgpt_zip_check.secret_findings("f", live))
        # The documented prefix and short test placeholders are not keys.
        self.assertEqual(chatgpt_zip_check.secret_findings("f", "a `cx_` API key; cx_test_key_123"), [])


if __name__ == "__main__":
    unittest.main()
