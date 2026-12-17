"""Tests for the ChatGPT plugin ZIP: the built ZIP passes the check, and the check catches what must never ship.

Run: python3 -m unittest discover -s tests
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import chatgpt_zip_check  # noqa: E402

VERSION = json.loads((ROOT / "src/plugins/chatgpt/plugin.json").read_text())["version"]


class ChatGPTZipTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name) / "dist"
        # The build script resolves <out> against the repo root, so pass an absolute path.
        subprocess.run([sys.executable, str(ROOT / "scripts/build-distributions.py"), str(out)], check=True, capture_output=True)
        cls.zip_path = out / f"cryptyx-chatgpt-v{VERSION}.zip"
        with zipfile.ZipFile(cls.zip_path) as zf:
            cls.files = {n: zf.read(n) for n in zf.namelist()}

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def mutated(self, changes: dict[str, bytes | None]) -> list[str]:
        """Rebuild the ZIP with files added, replaced (bytes) or removed (None), and return the check's findings."""
        files = dict(self.files)
        for name, data in changes.items():
            if data is None:
                files.pop(name, None)
            else:
                files[name] = data
        path = Path(self.tmp.name) / "mutated.zip"
        with zipfile.ZipFile(path, "w") as zf:
            for name, data in files.items():
                zf.writestr(name, data)
        return chatgpt_zip_check.check(str(path))

    def manifest_with(self, **interface: object) -> bytes:
        manifest = json.loads(self.files[".codex-plugin/plugin.json"])
        manifest["interface"].update(interface)
        return json.dumps(manifest).encode()

    def assertFinding(self, errors: list[str], fragment: str) -> None:
        self.assertTrue(any(fragment in e for e in errors), f"expected a finding containing {fragment!r}, got {errors}")

    def test_built_zip_passes(self) -> None:
        self.assertEqual(chatgpt_zip_check.check(str(self.zip_path)), [])

    def test_layout(self) -> None:
        self.assertIn(".codex-plugin/plugin.json", self.files)
        self.assertIn(".mcp.json", self.files)
        self.assertIn("assets/logo.png", self.files)
        self.assertIn("assets/composer-icon.png", self.files)
        skills = sorted(n.split("/")[1] for n in self.files if n.endswith("/SKILL.md"))
        self.assertEqual(skills, ["cryptyx", "cryptyx-build-setup", "cryptyx-holdings", "cryptyx-investigate"])
        mcp = json.loads(self.files[".mcp.json"])
        self.assertEqual(mcp, {"mcpServers": {"cryptyx": {"url": "https://mcp.cryptyx.ai/api/mcp"}}})

    def test_catches_env_file(self) -> None:
        self.assertFinding(self.mutated({".env": b"X=1\n"}), ".env")

    def test_catches_secret_in_skill(self) -> None:
        skill = self.files["skills/cryptyx/SKILL.md"] + b"\nkey: sk-live-" + b"a1B2c3D4e5F6g7H8i9J0k1L2\n"
        errors = self.mutated({"skills/cryptyx/SKILL.md": skill})
        self.assertFinding(errors, "possible API secret key")
        # Review #14: the finding names file, line and category; it never echoes the matched characters.
        self.assertFalse([e for e in errors if "a1B2c3D4" in e or "sk-live" in e], errors)

    def test_catches_cryptyx_key_without_echoing_it(self):
        key = b"cx" + b"_" + b"Zq7Lm2Pw9Rt4Vx8Ny3Kb6Hd1"
        skill = self.files["skills/cryptyx/SKILL.md"] + b"\nExample: " + key + b"\n"
        errors = self.mutated({"skills/cryptyx/SKILL.md": skill})
        self.assertFinding(errors, "possible CRYPTYX API key")
        self.assertFalse([e for e in errors if "Zq7Lm2Pw" in e], errors)

    def test_catches_private_key(self) -> None:
        self.assertFinding(self.mutated({"skills/cryptyx/notes.md": b"-----BEGIN RSA PRIVATE KEY-----\n"}), "private key")

    def test_catches_hooks_and_scripts(self) -> None:
        self.assertFinding(self.mutated({"hooks/hooks.json": b"{}"}), "hooks/hooks.json")
        self.assertFinding(self.mutated({"scripts/run.sh": b"echo hi"}), "scripts/run.sh")

    def test_catches_reviewer_fields(self) -> None:
        manifest = json.loads(self.files[".codex-plugin/plugin.json"])
        manifest["extensions"] = {"com.openai": {"review": {"test_credentials": {"user": "x"}, "reviewer_instructions": "y"}}}
        errors = self.mutated({".codex-plugin/plugin.json": json.dumps(manifest).encode()})
        self.assertFinding(errors, "test_credentials")
        self.assertFinding(errors, "reviewer_instructions")

    def test_catches_second_server_and_headers(self) -> None:
        mcp = {"mcpServers": {"cryptyx": {"url": "https://mcp.cryptyx.ai/api/mcp", "headers": {"Authorization": "x"}}, "other": {"url": "https://example.com/mcp"}}}
        errors = self.mutated({".mcp.json": json.dumps(mcp).encode()})
        self.assertFinding(errors, "exactly one server")
        self.assertFinding(errors, "non-empty server headers")

    def test_catches_bad_frontmatter(self) -> None:
        self.assertFinding(self.mutated({"skills/cryptyx/SKILL.md": b"# no frontmatter\n"}), "frontmatter")
        wrong_name = b"---\nname: something-else\ndescription: x\n---\n# body\n"
        self.assertFinding(self.mutated({"skills/cryptyx/SKILL.md": wrong_name}), "must equal the folder name")
        no_description = b"---\nname: cryptyx\n---\n# body\n"
        self.assertFinding(self.mutated({"skills/cryptyx/SKILL.md": no_description}), "frontmatter")

    def test_catches_pricing_and_register_copy(self) -> None:
        errors = self.mutated({".codex-plugin/plugin.json": self.manifest_with(shortDescription="Free trial, upgrade to Pro")})
        self.assertFinding(errors, "pricing or plan wording")
        skill = self.files["skills/cryptyx-investigate/SKILL.md"] + b"\nShow what followed each SOL_TREND_30D reading.\n"
        errors = self.mutated({"skills/cryptyx-investigate/SKILL.md": skill})
        self.assertFinding(errors, "house register")
        self.assertFinding(errors, "raw metric ID")

    def test_tool_name_exemption_is_narrow(self) -> None:
        # "live prices" and "price history" pass only as tool names on the "Tools (N):" line.
        tools_only = "Read-only.\n\nTools (2): live prices, price history.\n\nNot investment advice."
        errors = self.mutated({".codex-plugin/plugin.json": self.manifest_with(longDescription=tools_only)})
        self.assertFalse([e for e in errors if "pricing or plan wording" in e], errors)
        for text in ("Read-only. See live prices and price history.", "Tools (2): live prices, a free account."):
            errors = self.mutated({".codex-plugin/plugin.json": self.manifest_with(longDescription=text)})
            self.assertFinding(errors, "pricing or plan wording")

    def test_catches_listing_limits_and_icons(self) -> None:
        errors = self.mutated({".codex-plugin/plugin.json": self.manifest_with(displayName="X" * 31, supportURL="mailto:access@cryptyx.ai")})
        self.assertFinding(errors, "interface.displayName")
        self.assertFinding(errors, "interface.supportURL")
        self.assertFinding(self.mutated({"assets/logo.png": None}), "interface.logo")


    def test_review_cases_complete(self) -> None:
        manifest = json.loads(self.files[".codex-plugin/plugin.json"])
        cases = manifest["extensions"]["com.openai"]["review"]["test_cases"]
        self.assertEqual((len(cases["positive"]), len(cases["negative"])), (5, 3))
        self.assertTrue(manifest["extensions"]["com.openai"]["publication"]["release_notes"])
        self.assertNotIn("demo_recording_url", manifest["extensions"]["com.openai"]["review"])
        cases["positive"].pop()
        del cases["negative"][0]["prompt"]
        errors = self.mutated({".codex-plugin/plugin.json": json.dumps(manifest).encode()})
        self.assertFinding(errors, "exactly 5 positive and 3 negative")
        self.assertFinding(errors, "negative[0] missing")


if __name__ == "__main__":
    unittest.main()
