"""The repository root is what Grok Build, Cursor and Hermes Agent pin at a commit: check it the way they do.

- Agent Plugins 1.0.0 (Cursor "Agent Plugin" format, Hermes catalog): root plugin.json and mcp.json against the
  vendored schemas in schemas/1.0.0 (closed top-level keys, name pattern, schema ids), and the rules Hermes
  enforces when it loads a portable plugin (string fields, author keys, https URL, SKILL.md frontmatter).
- Grok Build (xai-org/plugin-marketplace scripts/plugin_catalog.py): manifest from .claude-plugin/plugin.json,
  MCP servers from .mcp.json, skills from skills/<name>/SKILL.md.
- Cursor / Grok Build marketplace (cursor/plugins schemas/plugin.schema.json and scripts/validate-template.mjs, read
  2026-12-08): .cursor-plugin/plugin.json in the closed schema, relative paths that exist, the same version in every
  manifest, and the built cryptyx-cursor package laid out the same way.
- The build's copy check catches house-register wording in any shipped file.
Standard library only, like the build.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
MCP_URL = "https://mcp.cryptyx.ai/api/mcp"
SKILLS = ["cryptyx", "cryptyx-build-setup", "cryptyx-holdings", "cryptyx-investigate"]


def load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text())


def frontmatter(path: Path) -> dict[str, str]:
    m = re.match(r"^---\nname: (.+)\ndescription: (.+)\n---\n", path.read_text())
    return {"name": m.group(1), "description": m.group(2)} if m else {}


class AgentPluginsRoot(unittest.TestCase):
    def test_plugin_json_matches_the_closed_schema(self):
        schema = load("schemas/1.0.0/plugin.schema.json")
        manifest = load("plugin.json")
        self.assertEqual(manifest["$schema"], schema["$id"])
        self.assertLessEqual(set(manifest), set(schema["properties"]), "keys outside the closed schema")
        for key in schema["required"]:
            self.assertIn(key, manifest)
        self.assertRegex(manifest["name"], schema["properties"]["name"]["pattern"])
        for key in ("version", "description", "homepage", "repository", "license"):
            self.assertIsInstance(manifest[key], str)
        self.assertLessEqual(set(manifest["author"]), set(schema["properties"]["author"]["properties"]))
        self.assertTrue(all(isinstance(k, str) for k in manifest["keywords"]))
        self.assertNotIn("logo", manifest, "logo is not an Agent Plugins field; the schema is closed")

    def test_mcp_json_is_one_streamable_http_server(self):
        schema = load("schemas/1.0.0/mcp.schema.json")
        mcp = load("mcp.json")
        self.assertEqual(mcp["$schema"], schema["$id"])
        self.assertEqual(set(mcp), {"$schema", "mcpServers"})
        self.assertEqual(mcp["mcpServers"], {"cryptyx": {"type": "streamable-http", "url": MCP_URL}})
        url = urlparse(MCP_URL)
        self.assertEqual((url.scheme, url.username, url.password, url.fragment), ("https", None, None, ""))

    def test_versions_and_repository_agree_everywhere(self):
        version = load("plugin.json")["version"]
        repo = "https://github.com/cryptyx-ai/cryptyx-agents"
        for rel in ("plugin.json", ".claude-plugin/plugin.json", ".cursor-plugin/plugin.json", "src/plugins/chatgpt/plugin.json"):
            self.assertEqual(load(rel)["version"], version, rel)
            self.assertEqual(load(rel)["repository"], repo, rel)
        self.assertEqual(load(".claude-plugin/marketplace.json")["plugins"][0]["version"], version)
        self.assertIn(f"## {version}", (ROOT / "CHANGELOG.md").read_text())

    def test_listing_descriptions_are_the_approved_strings(self):
        variant_l = (
            "Signal or noise, measured before your agent trades. Institutional-grade quant intelligence for digital "
            "assets. Scan the market on hundreds of metrics, study every prior instance of a move, and test the "
            "rules your agent runs on years of history."
        )
        self.assertEqual(load("plugin.json")["description"], variant_l)
        self.assertEqual(load(".claude-plugin/plugin.json")["description"], variant_l)
        self.assertEqual(load(".cursor-plugin/plugin.json")["description"], variant_l)
        self.assertTrue(variant_l.startswith(load(".claude-plugin/marketplace.json")["plugins"][0]["description"]))

    def test_skills_are_valid_agent_skills(self):
        found = sorted(p.name for p in (ROOT / "skills").iterdir() if p.is_dir())
        self.assertEqual(found, SKILLS)
        for name in SKILLS:
            fm = frontmatter(ROOT / "skills" / name / "SKILL.md")
            self.assertEqual(fm.get("name"), name)
            self.assertRegex(name, r"^(?!.*--)[a-z0-9]+(?:-[a-z0-9]+)*$")
            self.assertTrue(1 <= len(fm["description"]) <= 1024, name)
            self.assertNotIn(": ", fm["description"], f"{name}: a colon-space would break the YAML plain scalar")

    def test_listing_assets(self):
        self.assertIn(b"<svg", (ROOT / "assets/logo.svg").read_bytes()[:400])
        data = (ROOT / "assets/catalog-card.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        w, h = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
        self.assertEqual((w, h), (1280, 640))


class GrokBuildRoot(unittest.TestCase):
    def test_claude_layout_points_at_the_connector(self):
        self.assertEqual(load(".mcp.json")["mcpServers"]["cryptyx"]["url"], MCP_URL)
        manifest = load(".claude-plugin/plugin.json")
        self.assertEqual(manifest["skills"], "./skills/")
        self.assertEqual(manifest["mcpServers"]["cryptyx"]["url"], MCP_URL)
        self.assertFalse((ROOT / "hooks").exists(), "no hooks ship in this plugin")


# cursor/plugins schemas/plugin.schema.json (closed: additionalProperties false), read 2026-12-08.
CURSOR_KEYS = {
    "name", "displayName", "description", "version", "minClientVersions", "author", "publisher", "homepage",
    "repository", "license", "logo", "keywords", "category", "tags", "commands", "agents", "skills", "rules", "hooks",
    "variables", "mcpServers",
}
CURSOR_PATH_FIELDS = ("logo", "rules", "skills", "agents", "commands", "hooks", "mcpServers")


def check_cursor_plugin(test: unittest.TestCase, plugin_dir: Path) -> None:
    """The checks cursor/plugins scripts/validate-template.mjs runs on one plugin directory."""
    manifest = json.loads((plugin_dir / ".cursor-plugin/plugin.json").read_text())
    test.assertLessEqual(set(manifest), CURSOR_KEYS, "keys outside the closed Cursor schema")
    test.assertRegex(manifest["name"], r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")
    test.assertLessEqual(set(manifest["author"]), {"name", "email"})
    test.assertTrue(manifest["author"]["name"])
    test.assertRegex(manifest["version"], r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
    for key in ("homepage", "repository"):
        test.assertTrue(manifest[key].startswith("https://"), key)
    for field in CURSOR_PATH_FIELDS:
        if field not in manifest:
            continue
        value = manifest[field]
        test.assertIsInstance(value, str, field)
        rel = Path(value)
        test.assertFalse(rel.is_absolute() or ".." in rel.parts, f"{field}: {value}")
        test.assertTrue((plugin_dir / rel).exists(), f"{field} references missing path {value}")
    mcp = json.loads((plugin_dir / manifest["mcpServers"]).read_text())
    test.assertEqual(mcp, {"mcpServers": {"cryptyx": {"type": "http", "url": MCP_URL}}})
    skills_dir = plugin_dir / manifest["skills"]
    for skill in sorted(skills_dir.glob("*/SKILL.md")):
        fm = frontmatter(skill)
        test.assertTrue(fm.get("name") and fm.get("description"), skill)
    test.assertEqual(sorted(p.parent.name for p in skills_dir.glob("*/SKILL.md")), SKILLS)
    test.assertIn(b"<svg", (plugin_dir / manifest["logo"]).read_bytes()[:400])
    test.assertTrue((plugin_dir / "README.md").is_file(), "the submission checklist asks for a README")


class CursorRoot(unittest.TestCase):
    def test_root_is_a_valid_cursor_plugin(self):
        check_cursor_plugin(self, ROOT)

    def test_manifest_reuses_shipped_strings_only(self):
        cursor, portable = load(".cursor-plugin/plugin.json"), load("plugin.json")
        for key in ("name", "version", "description", "homepage", "repository", "license", "keywords"):
            self.assertEqual(cursor[key], portable[key], key)
        self.assertEqual(cursor["author"], {"name": portable["author"]["name"]})
        self.assertEqual(cursor["displayName"], load("src/plugins/chatgpt/plugin.json")["interface"]["displayName"])
        self.assertEqual((ROOT / ".cursor-plugin/plugin.json").read_bytes(), (ROOT / "src/plugins/cursor/plugin.json").read_bytes())

    def test_every_manifest_carries_one_version(self):
        # cursor/plugins scripts/validate-plugins.mjs fails when these differ.
        versions = {rel: load(rel)["version"] for rel in (".cursor-plugin/plugin.json", ".claude-plugin/plugin.json", "plugin.json")}
        self.assertEqual(len(set(versions.values())), 1, versions)


class CursorPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name) / "dist"
        subprocess.run([sys.executable, str(ROOT / "scripts/build-distributions.py"), str(out)], check=True, capture_output=True)
        cls.pkg = out / "packages" / f"cryptyx-cursor-v{load('plugin.json')['version']}"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_built_package_is_a_valid_cursor_plugin(self):
        check_cursor_plugin(self, self.pkg)
        self.assertTrue((self.pkg / "LICENSE").is_file())
        self.assertFalse((self.pkg / "hooks").exists(), "no hooks ship in this plugin")


class HouseRegisterCheck(unittest.TestCase):
    """The build fails if a shipped file carries wording the house register rules out."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT, cls.tmp / "repo", ignore=shutil.ignore_patterns(".git", "dist", "__pycache__"))
        spec = importlib.util.spec_from_file_location("build", cls.tmp / "repo/scripts/build-distributions.py")
        cls.build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.build)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def assertCopyFails(self, rel: str, text: str, label: str):
        path = self.tmp / "repo" / rel
        original = path.read_text()
        try:
            path.write_text(original + "\n" + text + "\n")
            with self.assertRaises(SystemExit) as ctx:
                self.build.check_scale_numbers()
            self.assertIn(label, str(ctx.exception))
        finally:
            path.write_text(original)

    def test_clean_tree_passes(self):
        self.build.check_scale_numbers()

    def test_catches_banned_wording(self):
        self.assertCopyFails("README.md", "Shows what followed each move.", "house register")
        self.assertCopyFails("skills/cryptyx/SKILL.md", "An extreme reading.", "house register")
        self.assertCopyFails("src/plugins/README.md", "Your trading assistant.", "house register")
        self.assertCopyFails("README.md", "Sharpen your edge.", "house register")

    def test_catches_retired_reading_wording(self):
        self.assertCopyFails("README.md", "Where BTC stands against its own history.", "retired reading wording")
        self.assertCopyFails("skills/cryptyx/SKILL.md", "Scored against the asset's own trailing year.", "retired reading wording")
        self.assertCopyFails("skills/cryptyx-holdings/SKILL.md", "Report how stretched SOL is.", "retired reading wording")
        self.assertCopyFails("README.md", "Statistically oversold against its 1-year history.", "retired reading wording")

    def test_cursor_manifest_rejects_new_keys_and_copy(self):
        path = self.tmp / "repo/src/plugins/cursor/plugin.json"
        original = path.read_text()
        try:
            for change, label in (
                ({"interface": {}}, "outside the Cursor schema"),
                ({"description": "A new line of listing copy."}, "no new listing copy"),
                ({"logo": "../logo.svg"}, "logo must be"),
            ):
                path.write_text(json.dumps({**json.loads(original), **change}))
                with self.assertRaises(SystemExit) as ctx:
                    self.build.validate_sources()
                self.assertIn(label, str(ctx.exception))
        finally:
            path.write_text(original)

    def test_catches_vendor_names_and_raw_ids(self):
        self.assertCopyFails("README.md", "Built on OpenAI.", "model vendor name")
        self.assertCopyFails("skills/cryptyx-holdings/SKILL.md", "Quote BTC_TREND_30D.", "raw metric ID")


if __name__ == "__main__":
    unittest.main()
