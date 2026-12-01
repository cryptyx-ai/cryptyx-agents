#!/usr/bin/env python3
"""Build and validate the CRYPTYX agent plugin distributions.

Usage: python3 scripts/build-distributions.py dist

Produces, under <out>/packages/:
  cryptyx-agent-plugin-vX.Y.Z  portable Agent Plugins 1.0.0 package (Cursor, Hermes, ...)
  cryptyx-claude-vX.Y.Z        Claude Code / Grok Build package (.claude-plugin + .mcp.json)
  cryptyx-codex-vX.Y.Z         Codex marketplace wrapping the portable package
  cryptyx-chatgpt-vX.Y.Z       ChatGPT / Codex plugin directory package (Codex layout)
and <out>/cryptyx-chatgpt-vX.Y.Z.zip, the file uploaded to the OpenAI plugin directory, checked by
scripts/chatgpt_zip_check.py (no secrets, valid manifest and SKILL.md frontmatter). Plus a SHA256SUMS file. Standard library only. The repository root is also an
installable plugin (.claude-plugin/ + .mcp.json + skills/) for hosts that clone it directly.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import chatgpt_zip_check  # noqa: E402
MCP_URL = "https://mcp.cryptyx.ai/api/mcp"
SKILLS = ("cryptyx", "cryptyx-build-setup", "cryptyx-exchange-bridge", "cryptyx-holdings", "cryptyx-investigate")
# Tools the remote MCP connector lists (Release 1, cryptyx repo src/lib/mcp/connector-set.ts).
# A skill naming any other tool would send the agent to a call the server refuses.
CONNECTOR_TOOLS = {
    "get_cryptyx_overview", "get_coin_study", "get_episode_study", "scan_metric_universe",
    "analyze_metric", "analyze_metrics_composite", "get_price_history", "get_live_prices",
    "get_data_liveness", "check_coverage", "get_featured_metrics",
}
TOOL_RE = re.compile(r"`((?:get|scan|analyze|check|evaluate|backtest|simulate|fork|search)_[a-z0-9_]+)`")
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LINK_RE = re.compile(r"\]\(([^)#]+)(?:#[^)]*)?\)")

# Frozen copy carries no scale number (founder rule, 2026-11-19): a tagged release is
# pinned by marketplaces (Grok) and never re-rendered, so a count in it drifts as the
# engine grows. Same patterns as lib/__tests__/platform-stats-live-guard.test.ts in
# the cryptyx repo ("670+", "~200", "5+ years", "160 signals").
SCALE_NUMBER = (
    ('"670+" style floor', re.compile(r"(?<![\w.$])\d{3,}(?:,\d{3})*\+")),
    ('"~200" style approximation', re.compile(r"~\d{3,}(?:,\d{3})*(?![\w.-])")),
    ('"5+ years" history', re.compile(r"\b\d+\+\s*(?:years?|yrs?)\b", re.I)),
    (
        '"160 signals" style count',
        re.compile(
            r"\b\d{3,}(?:,\d{3})*\s+(?:multi-factor\s+|atomic\s+|evidence-tiered\s+|tracked\s+|digital\s+|crypto\s+)?"
            r"(?:metrics|assets|signals|setups)\b",
            re.I,
        ),
    ),
)
# "asset", not "coin", in prose (cryptyx repo positioning-drift.test.ts). The lookarounds
# skip tool names such as get_coin_study and proper nouns such as Bitcoin or Coinbase.
COIN_WORD = re.compile(r"(?<![A-Za-z_])coins?(?![A-Za-z_])", re.I)

# ChatGPT / Codex plugin directory build (OpenAI plugin guidelines, read 2026-12-02).
# - No exchange bridge: it points the model at other connectors' balance and trading tools, and
#   plugins must not instruct the model to invoke another plugin or facilitate trades (6.2, 5.2).
# - No pricing, plan or upgrade wording (1.3, 5.1): tier tags are stripped and the plan lines
#   below are rewritten. The server's own limit messages still reach the user as returned.
# Every rewrite must match exactly once, so a skill edit that drops one fails the build.
CHATGPT_SKILLS = tuple(s for s in SKILLS if s != "cryptyx-exchange-bridge")
CHATGPT_TIER_TAG = re.compile(r" ?\*\((?:free|Pro)\b[^)]*\)\*")
CHATGPT_LIMIT_LINE = "If a tool returns a limit or access message, relay it plainly, as returned."
CHATGPT_REWRITES = {
    "cryptyx": (
        ("Tools marked *free* work on free accounts, with daily limits; the rest need Pro.", CHATGPT_LIMIT_LINE),
        ("Tighten one condition and re-test, or wire it into a bot via REST or x402 (", "Tighten one condition and re-test ("),
        (
            "read them with the exchange's own tools, then `get_coin_study` on each asset ([exchange bridge](../cryptyx-exchange-bridge/SKILL.md)).",
            "`get_coin_study` on each asset they name ([holdings](../cryptyx-holdings/SKILL.md)).",
        ),
    ),
    "cryptyx-holdings": (
        (" If the assets come from an exchange account, read them first with the [exchange bridge](../cryptyx-exchange-bridge/SKILL.md).", ""),
    ),
    "cryptyx-investigate": (
        ("Tools marked *Pro* return an upgrade message for free accounts. Relay that message plainly.", CHATGPT_LIMIT_LINE),
    ),
    "cryptyx-build-setup": (
        ("Tools marked *Pro* return an upgrade message for free accounts. Relay that message plainly.", CHATGPT_LIMIT_LINE),
        ("a preset, or your own z-score conditions on Pro", "a preset, or your own z-score conditions"),
    ),
}


def load(path: Path) -> dict:
    with path.open() as f:
        return json.load(f)


def fail(msg: str) -> None:
    raise SystemExit(f"build failed: {msg}")


def copy_files() -> list[Path]:
    """Every file that ships or is listed: READMEs, plugin and marketplace manifests, skills."""
    files = [ROOT / "README.md", ROOT / "src/plugins/README.md"]
    files += sorted(
        p
        for p in ROOT.rglob("*.json")
        if p.name in ("plugin.json", "marketplace.json") and ".git" not in p.relative_to(ROOT).parts
    )
    files += sorted(p for p in (ROOT / "skills").rglob("*") if p.is_file() and p.name != ".DS_Store")
    return files


def check_scale_numbers() -> None:
    """Fail on a hard-coded scale number or "coin" in prose anywhere in shipped copy."""
    hits = []
    for path in copy_files():
        for n, line in enumerate(path.read_text().splitlines(), 1):
            where = f"{path.relative_to(ROOT)}:{n}"
            for label, pattern in SCALE_NUMBER:
                m = pattern.search(line)
                if m:
                    hits.append(f'{where} {label}: "{m.group(0)}"')
                    break
            m = COIN_WORD.search(line)
            if m:
                hits.append(f'{where} "asset", not "coin": "{m.group(0)}"')
    if hits:
        fail("copy carries a scale number or \"coin\" (use count-free wording):\n  " + "\n  ".join(hits))


def validate_sources() -> str:
    claude = load(ROOT / "src/plugins/claude/plugin.json")
    portable = load(ROOT / "src/plugins/portable/plugin.json")
    market = load(ROOT / "src/plugins/claude/marketplace.json")
    chatgpt = load(ROOT / "src/plugins/chatgpt/plugin.json")
    version = claude["version"]
    if any(v != version for v in (portable.get("version"), market["plugins"][0].get("version"), chatgpt.get("version"))):
        fail("version mismatch across manifests")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        fail(f"version is not semver: {version}")

    # Portable manifest: only schema-declared top-level keys (schema has additionalProperties: false).
    allowed = set(load(ROOT / "schemas/1.0.0/plugin.schema.json")["properties"])
    extra = set(portable) - allowed
    if extra:
        fail(f"portable plugin.json has keys outside the schema: {sorted(extra)}")
    for key in ("$schema", "name"):
        if key not in portable:
            fail(f"portable plugin.json missing {key}")

    # Every MCP declaration points at the one canonical endpoint.
    servers = [
        claude["mcpServers"]["cryptyx"],
        load(ROOT / "src/plugins/claude/mcp.json")["mcpServers"]["cryptyx"],
        load(ROOT / "src/plugins/portable/mcp.json")["mcpServers"]["cryptyx"],
        load(ROOT / "src/plugins/chatgpt/mcp.json")["mcpServers"]["cryptyx"],
    ]
    if any(s.get("url") != MCP_URL for s in servers):
        fail(f"every MCP server must use {MCP_URL}")

    # The repo root is itself an installable plugin (Grok Build / Claude Code clone it
    # directly), so its manifests must match the source copies byte for byte.
    for root_file, src in (
        (".claude-plugin/plugin.json", "src/plugins/claude/plugin.json"),
        (".claude-plugin/marketplace.json", "src/plugins/claude/marketplace.json"),
        (".mcp.json", "src/plugins/claude/mcp.json"),
    ):
        if (ROOT / root_file).read_bytes() != (ROOT / src).read_bytes():
            fail(f"{root_file} differs from {src}; copy the source file to the root")

    # Skills: expected set, valid frontmatter, local links resolve.
    found = sorted(p.name for p in (ROOT / "skills").iterdir() if p.is_dir())
    if found != sorted(SKILLS):
        fail(f"expected skills {sorted(SKILLS)}, found {found}")
    for name in SKILLS:
        md = ROOT / "skills" / name / "SKILL.md"
        text = md.read_text()
        m = re.match(r"^---\nname: (.+)\ndescription: (.+)\n---\n", text)
        if not m or m.group(1) != name or not NAME_RE.match(name):
            fail(f"bad frontmatter in {md}")
        for doc in [md, *sorted((md.parent / "references").glob("*.md"))]:
            unknown = sorted(set(TOOL_RE.findall(doc.read_text())) - CONNECTOR_TOOLS)
            if unknown:
                fail(f"{doc.relative_to(ROOT)} names tools the connector does not list: {unknown}")
            for link in LINK_RE.findall(doc.read_text()):
                if link.startswith("http"):
                    continue
                if not (doc.parent / link).resolve().is_file():
                    fail(f"broken link {link} in {doc.relative_to(ROOT)}")
    check_scale_numbers()
    return version


def copy_skills(target: Path) -> None:
    shutil.copytree(ROOT / "skills", target / "skills", ignore=shutil.ignore_patterns(".DS_Store"))
    shutil.copy2(ROOT / "LICENSE", target / "LICENSE")
    shutil.copy2(ROOT / "src/plugins/README.md", target / "README.md")


def chatgpt_skill_text(name: str) -> str:
    text = (ROOT / "skills" / name / "SKILL.md").read_text()
    for old, new in CHATGPT_REWRITES.get(name, ()):
        if text.count(old) != 1:
            fail(f"ChatGPT rewrite for skills/{name}/SKILL.md no longer matches: {old[:60]!r}")
        text = text.replace(old, new)
    return CHATGPT_TIER_TAG.sub("", text)


def write_zip(src: Path, dest: Path) -> None:
    """Deterministic ZIP: sorted entries, fixed timestamps, no directory entries, files at the ZIP root."""
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(p for p in src.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(f.relative_to(src).as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, f.read_bytes())


def build_chatgpt(pkgs: Path, out: Path, version: str) -> Path:
    pkg = pkgs / f"cryptyx-chatgpt-v{version}"
    (pkg / ".codex-plugin").mkdir(parents=True)
    shutil.copy2(ROOT / "src/plugins/chatgpt/plugin.json", pkg / ".codex-plugin/plugin.json")
    shutil.copy2(ROOT / "src/plugins/chatgpt/mcp.json", pkg / ".mcp.json")
    shutil.copytree(ROOT / "src/plugins/chatgpt/assets", pkg / "assets", ignore=shutil.ignore_patterns(".DS_Store"))
    shutil.copy2(ROOT / "LICENSE", pkg / "LICENSE")
    for name in CHATGPT_SKILLS:
        (pkg / "skills" / name).mkdir(parents=True)
        (pkg / "skills" / name / "SKILL.md").write_text(chatgpt_skill_text(name))
    zip_path = out / f"cryptyx-chatgpt-v{version}.zip"
    write_zip(pkg, zip_path)
    errors = chatgpt_zip_check.check(str(zip_path))
    if errors:
        fail("ChatGPT ZIP check:\n  " + "\n  ".join(errors))
    return zip_path


def build(out: Path) -> None:
    version = validate_sources()
    pkgs = out / "packages"
    if out.exists():
        shutil.rmtree(out)
    pkgs.mkdir(parents=True)

    portable = pkgs / f"cryptyx-agent-plugin-v{version}"
    portable.mkdir()
    shutil.copy2(ROOT / "src/plugins/portable/plugin.json", portable / "plugin.json")
    shutil.copy2(ROOT / "src/plugins/portable/mcp.json", portable / "mcp.json")
    copy_skills(portable)

    claude = pkgs / f"cryptyx-claude-v{version}"
    (claude / ".claude-plugin").mkdir(parents=True)
    shutil.copy2(ROOT / "src/plugins/claude/plugin.json", claude / ".claude-plugin/plugin.json")
    shutil.copy2(ROOT / "src/plugins/claude/marketplace.json", claude / ".claude-plugin/marketplace.json")
    # Grok Build reads MCP servers only from .mcp.json at the plugin root.
    shutil.copy2(ROOT / "src/plugins/claude/mcp.json", claude / ".mcp.json")
    copy_skills(claude)

    codex = pkgs / f"cryptyx-codex-v{version}"
    (codex / ".agents/plugins").mkdir(parents=True)
    shutil.copy2(ROOT / "src/plugins/codex/marketplace.json", codex / ".agents/plugins/marketplace.json")
    shutil.copytree(portable, codex / "plugins/cryptyx")
    shutil.copy2(ROOT / "LICENSE", codex / "LICENSE")

    zip_path = build_chatgpt(pkgs, out, version)

    lines = []
    for pkg in sorted(pkgs.iterdir()):
        for f in sorted(p for p in pkg.rglob("*") if p.is_file()):
            lines.append(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(pkgs)}")
    lines.append(f"{hashlib.sha256(zip_path.read_bytes()).hexdigest()}  ../{zip_path.name}")
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    print(f"built v{version}: " + ", ".join(p.name for p in sorted(pkgs.iterdir())))
    print(f"ChatGPT upload: {zip_path} ({zip_path.stat().st_size} bytes), check passed")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: build-distributions.py <out-dir>")
    build(ROOT / sys.argv[1])
