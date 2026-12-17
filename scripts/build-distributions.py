#!/usr/bin/env python3
"""Build and validate the CRYPTYX agent plugin distributions.

Usage: python3 scripts/build-distributions.py dist

Produces, under <out>/packages/:
  cryptyx-agent-plugin-vX.Y.Z  portable Agent Plugins 1.0.0 package (Cursor, Hermes, ...)
  cryptyx-claude-vX.Y.Z        Claude Code / Grok Build package (.claude-plugin + .mcp.json)
  cryptyx-cursor-vX.Y.Z        Cursor / Grok Build marketplace package (.cursor-plugin + .mcp.json + assets/logo.svg)
  cryptyx-codex-vX.Y.Z         Codex marketplace wrapping the portable package
  cryptyx-chatgpt-vX.Y.Z       ChatGPT / Codex plugin directory package (Codex layout)
and <out>/cryptyx-chatgpt-vX.Y.Z.zip, the file uploaded to the OpenAI plugin directory, checked by
scripts/chatgpt_zip_check.py (no secrets, valid manifest and SKILL.md frontmatter). Plus a SHA256SUMS file. Every file of
every distribution then passes the same secret scan; findings name the file, line and category, never the value.
Standard library only.

<out> must be a new or empty directory, or one an earlier build wrote (it holds the .cryptyx-dist marker), inside the
repository (not the root, not a source directory) or under the system temp directory. The build is staged in a fresh
sibling directory and swapped in only when every check passes, so it never deletes a directory it did not create.

The repository root is also an installable plugin for hosts and catalogs that pin this repo at a commit, in three
layouts kept byte-identical to their sources: Agent Plugins 1.0.0 (plugin.json + mcp.json + skills/; Cursor, Hermes
Agent), Claude Code / Grok Build (.claude-plugin/ + .mcp.json + skills/) and the Cursor / Grok Build marketplace
manifest (.cursor-plugin/plugin.json, which points at .mcp.json, skills/ and assets/logo.svg). assets/ holds the logo
and the 2:1 catalog card those listings reference.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import chatgpt_zip_check  # noqa: E402
MCP_URL = "https://mcp.cryptyx.ai/api/mcp"
# The exchange bridge is held out of every package from 0.8.0 (directory listings; venue naming under review).
SKILLS = ("cryptyx", "cryptyx-build-setup", "cryptyx-holdings", "cryptyx-investigate")
# Tools the remote MCP connector lists (Release 2, cryptyx repo src/lib/mcp/connector-set.ts).
# A skill naming any other tool would send the agent to a call the server refuses.
CONNECTOR_TOOLS = {
    "get_cryptyx_overview", "get_coin_study", "get_tear_sheet", "get_episode_study", "scan_metric_universe",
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
# House register (registers skill, founder rulings 2026-11-18 to 2026-12-02) on every shipped copy file, not only
# the ChatGPT ZIP: historical outcomes / forward record, never "what followed"; a reading is named by its sigma number
# or "statistical outlier", never "unusual" or "extreme"; the retired hook; "agent", not "assistant"; no public
# "alpha"; no model-vendor company names (host app names such as Claude Code, Grok Build, Cursor are allowed);
# no raw metric or signal IDs. Same raw-ID pattern as lib/raw-label-guard.ts in the cryptyx repo.
HOUSE_REGISTER = (
    ("house register", re.compile(
        r"what followed|what happened next|what happened last time|past cases?|unusual|extreme|sharpen your edge|"
        r"\bassistants?\b|\balpha\b",
        re.I,
    )),
    # Founder 2026-12-07 (cryptyx repo #1984, lib/positioning.ts BANNED_PHRASES): a reading is its number and threshold;
    # the reference phrase family ("against its own history", "own trailing year", "vs own history"), "how stretched",
    # "statistically oversold" and "a high/low reading" are retired. "Stretched" alone stays: it is a lens `state` value.
    ("retired reading wording", re.compile(
        r"\bown (?:1-year |past-year |past |trailing )?(?:history|year|365)|\b(?:its|their) 1-year history|"
        r"\bvs (?:its )?own history|how stretched|statistically oversold|365-day norm|\ba (?:high|low) reading\b",
        re.I,
    )),
    ("model vendor name", re.compile(r"\b(?:Anthropic|OpenAI|xAI|Nous Research|GPT-?\d*|Gemini|Llama|Mistral)\b")),
    ("raw metric ID", re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")),
)
# Root files that must be byte-identical to their sources (the repo root is what catalogs pin).
ROOT_COPIES = (
    (".claude-plugin/plugin.json", "src/plugins/claude/plugin.json"),
    (".claude-plugin/marketplace.json", "src/plugins/claude/marketplace.json"),
    (".mcp.json", "src/plugins/claude/mcp.json"),
    ("plugin.json", "src/plugins/portable/plugin.json"),
    ("mcp.json", "src/plugins/portable/mcp.json"),
    (".cursor-plugin/plugin.json", "src/plugins/cursor/plugin.json"),
)
LOGO = "assets/logo.svg"
CATALOG_CARD = "assets/catalog-card.png"
# Output guard (review #8): the build only ever replaces a directory holding this marker, which it writes itself.
DIST_MARKER = ".cryptyx-dist"
# What the build reads from or what git tracks: an output equal to or inside one would overwrite sources or recurse.
SOURCE_PATHS = ("skills", "src", "scripts", "schemas", "assets", "tests", ".github", ".git", ".claude-plugin", ".cursor-plugin")

# Cursor / Grok Build plugin manifest (.cursor-plugin/plugin.json). Mirrors the closed schema in cursor/plugins
# schemas/plugin.schema.json ("additionalProperties": false; author allows name and email only) and the path rules of
# the marketplace submission checklist (docs.grok.com/build/agents-window/reference/plugins), both read 2026-12-08.
# That repo carries no licence, so the schema is not vendored; these sets follow it.
CURSOR_KEYS = {
    "name", "displayName", "description", "version", "minClientVersions", "author", "publisher", "homepage",
    "repository", "license", "logo", "keywords", "category", "tags", "commands", "agents", "skills", "rules", "hooks",
    "variables", "mcpServers",
}
CURSOR_AUTHOR_KEYS = {"name", "email"}
CURSOR_NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")
# Every Cursor string must be one already shipped elsewhere: the manifest adds no listing copy of its own.
CURSOR_SAME_AS_PORTABLE = ("name", "description", "homepage", "repository", "license", "keywords")
CURSOR_PATHS = {"logo": LOGO, "skills": "./skills/", "mcpServers": "./.mcp.json"}

# ChatGPT / Codex plugin directory build (OpenAI plugin guidelines, read 2026-12-02).
# - No exchange bridge (held out of every package since 0.8.0): plugins must not instruct the model to
#   invoke another plugin or facilitate trades (6.2, 5.2).
# - No pricing, plan or upgrade wording (1.3, 5.1): tier tags are stripped and the plan lines
#   below are rewritten. The server's own limit messages still reach the user as returned.
# Every rewrite must match exactly once, so a skill edit that drops one fails the build.
CHATGPT_SKILLS = SKILLS
CHATGPT_TIER_TAG = re.compile(r" ?\*\((?:free|Pro)\b[^)]*\)\*")
CHATGPT_LIMIT_LINE = "If a tool returns a limit or access message, relay it plainly, as returned."
CHATGPT_REWRITES = {
    "cryptyx": (
        ("Tools marked *free* work on free accounts, with daily limits; the rest need Pro.", CHATGPT_LIMIT_LINE),
        ("Tighten one condition and re-test, or wire it into a bot via REST or x402 (", "Tighten one condition and re-test ("),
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
            for label, pattern in HOUSE_REGISTER:
                if label == "raw metric ID" and path.suffix == ".json":
                    continue  # manifest enums such as ON_INSTALL are machine values, not prose
                m = pattern.search(line)
                if m:
                    hits.append(f'{where} {label}: "{m.group(0)}"')
    if hits:
        fail("copy carries a scale number, \"coin\" or wording the house register rules out:\n  " + "\n  ".join(hits))


def validate_cursor(cursor: dict, portable: dict, chatgpt: dict) -> None:
    """The Cursor / Grok Build manifest: closed schema, safe relative paths, no copy of its own."""
    extra = set(cursor) - CURSOR_KEYS
    if extra:
        fail(f"cursor plugin.json has keys outside the Cursor schema: {sorted(extra)}")
    if not CURSOR_NAME_RE.match(cursor.get("name", "")):
        fail("cursor plugin.json name must be lowercase kebab-case")
    if not set(cursor.get("author", {})) <= CURSOR_AUTHOR_KEYS or not cursor["author"].get("name"):
        fail("cursor plugin.json author takes name (required) and email only")
    for key in CURSOR_SAME_AS_PORTABLE:
        if cursor.get(key) != portable.get(key):
            fail(f"cursor plugin.json {key} must equal the portable manifest's (no new listing copy)")
    if cursor["author"]["name"] != portable["author"]["name"]:
        fail("cursor plugin.json author name must equal the portable manifest's")
    if cursor.get("displayName") != chatgpt["interface"]["displayName"]:
        fail("cursor plugin.json displayName must equal the shipped display name")
    for key, expected in CURSOR_PATHS.items():
        value = cursor.get(key)
        if value != expected:
            fail(f"cursor plugin.json {key} must be {expected!r}, got {value!r}")
        rel = Path(value)
        if rel.is_absolute() or ".." in rel.parts or not (ROOT / rel).exists():
            fail(f"cursor plugin.json {key} must be a relative path inside the plugin that exists: {value}")
    servers = load(ROOT / cursor["mcpServers"])["mcpServers"]
    if servers != {"cryptyx": {"type": "http", "url": MCP_URL}}:
        fail(f"cursor plugin.json mcpServers must resolve to one remote http server, cryptyx, at {MCP_URL}")


def validate_sources() -> str:
    claude = load(ROOT / "src/plugins/claude/plugin.json")
    portable = load(ROOT / "src/plugins/portable/plugin.json")
    market = load(ROOT / "src/plugins/claude/marketplace.json")
    chatgpt = load(ROOT / "src/plugins/chatgpt/plugin.json")
    cursor = load(ROOT / "src/plugins/cursor/plugin.json")
    version = claude["version"]
    others = (portable.get("version"), market["plugins"][0].get("version"), chatgpt.get("version"), cursor.get("version"))
    if any(v != version for v in others):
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

    # Portable mcp.json: the closed Agent Plugins 1.0.0 shape, one Streamable HTTP server, no headers.
    portable_mcp = load(ROOT / "src/plugins/portable/mcp.json")
    mcp_schema = load(ROOT / "schemas/1.0.0/mcp.schema.json")
    if set(portable_mcp) != set(mcp_schema["required"]) or portable_mcp["$schema"] != mcp_schema["$id"]:
        fail("portable mcp.json must hold exactly $schema (the Agent Plugins 1.0.0 id) and mcpServers")
    if portable_mcp["mcpServers"] != {"cryptyx": {"type": "streamable-http", "url": MCP_URL}}:
        fail("portable mcp.json must declare one streamable-http server, cryptyx, with no headers")
    if portable["$schema"] != load(ROOT / "schemas/1.0.0/plugin.schema.json")["$id"]:
        fail("portable plugin.json must declare the Agent Plugins 1.0.0 schema id")
    validate_cursor(cursor, portable, chatgpt)

    # The repo root is itself an installable plugin (Grok Build, Claude Code, Cursor and Hermes pin
    # it at a commit), so its manifests must match the source copies byte for byte.
    for root_file, src in ROOT_COPIES:
        if not (ROOT / root_file).is_file() or (ROOT / root_file).read_bytes() != (ROOT / src).read_bytes():
            fail(f"{root_file} differs from {src}; copy the source file to the root")

    # Listing assets: an SVG logo and a 2:1 PNG catalog card (Hermes catalog image; Cursor logo).
    if b"<svg" not in (ROOT / LOGO).read_bytes()[:400]:
        fail(f"{LOGO} must be an SVG")
    card = chatgpt_zip_check.png_size((ROOT / CATALOG_CARD).read_bytes())
    if not card or card[0] != 2 * card[1] or card[1] < 300:
        fail(f"{CATALOG_CARD} must be a 2:1 PNG at least 600 x 300, got {card}")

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


def check_out_dir(out: Path) -> Path:
    """Resolve <out> and refuse any target the build must not create in or replace. Returns the resolved path."""
    out = out.resolve()  # follows symlinks: a link to a source directory is judged by where it points
    if out == ROOT or out in ROOT.parents:
        fail(f"refusing output {out}: it is the repository root or a directory that contains it")
    for src in SOURCE_PATHS:
        if out == ROOT / src or ROOT / src in out.parents:
            fail(f"refusing output {out}: it is inside the source path {src}/")
    if ROOT not in out.parents and Path(tempfile.gettempdir()).resolve() not in out.parents:
        fail(f"refusing output {out}: outside the repository; use a path inside it (such as dist) or under the temp directory")
    if out.exists() or out.is_symlink():
        if not out.is_dir():
            fail(f"refusing output {out}: it exists and is not a directory")
        if any(out.iterdir()) and not is_marked(out):
            fail(
                f"refusing to replace {out}: an existing directory without the {DIST_MARKER} marker this build writes. "
                "Move or delete it yourself, or choose another output path."
            )
    return out


def is_marked(path: Path) -> bool:
    marker = path / DIST_MARKER
    return marker.is_file() and not marker.is_symlink()


def scan_distributions(stage: Path) -> None:
    """Secret and forbidden-file scan on every file of every distribution, not only the ChatGPT ZIP (review #14).
    Findings carry the file, line and category only, never the matched characters."""
    findings: list[str] = []
    for f in sorted(p for p in stage.rglob("*") if p.is_file()):
        rel = f.relative_to(stage).as_posix()
        if chatgpt_zip_check.FORBIDDEN_PATH.search(rel):
            findings.append(f"{rel}: file type or name that must not ship (secret, hook, script or executable)")
        if f.suffix == ".zip":
            with zipfile.ZipFile(f) as zf:
                for n in sorted(x for x in zf.namelist() if not x.endswith(("/", ".png"))):
                    findings += chatgpt_zip_check.secret_findings(f"{rel}!{n}", zf.read(n).decode("utf-8", "replace"))
        elif f.suffix != ".png":
            findings += chatgpt_zip_check.secret_findings(rel, f.read_bytes().decode("utf-8", "replace"))
    if findings:
        fail("secret scan of the distributions:\n  " + "\n  ".join(findings))


def build(out: Path) -> None:
    out = check_out_dir(out)
    version = validate_sources()
    out.parent.mkdir(parents=True, exist_ok=True)
    # Build in a fresh sibling directory; swap it in only when every check has passed.
    stage = Path(tempfile.mkdtemp(prefix=f".{out.name}.build-", dir=out.parent))
    stage.chmod(0o755)
    try:
        zip_name = build_packages(stage, version)
        scan_distributions(stage)
        (stage / DIST_MARKER).write_text("Written by scripts/build-distributions.py; the build may replace this directory.\n")
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    if out.exists():
        if is_marked(out):
            shutil.rmtree(out)
        else:
            out.rmdir()  # only an empty directory gets here (check_out_dir); rmdir refuses anything else
    stage.rename(out)
    zip_path = out / zip_name
    print(f"built v{version}: " + ", ".join(p.name for p in sorted((out / "packages").iterdir())))
    print(f"ChatGPT upload: {zip_path} ({zip_path.stat().st_size} bytes), check passed; secret scan passed on every distribution")


def build_packages(out: Path, version: str) -> str:
    """Write every package, the ChatGPT ZIP and SHA256SUMS into <out> (a fresh staging directory). Returns the ZIP name."""
    pkgs = out / "packages"
    pkgs.mkdir()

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

    # Cursor / Grok Build marketplace: .cursor-plugin/plugin.json names its skills, MCP file and logo explicitly.
    cursor = pkgs / f"cryptyx-cursor-v{version}"
    (cursor / ".cursor-plugin").mkdir(parents=True)
    shutil.copy2(ROOT / "src/plugins/cursor/plugin.json", cursor / ".cursor-plugin/plugin.json")
    shutil.copy2(ROOT / "src/plugins/claude/mcp.json", cursor / ".mcp.json")
    (cursor / "assets").mkdir()
    shutil.copy2(ROOT / LOGO, cursor / LOGO)
    copy_skills(cursor)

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
    return zip_path.name


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: build-distributions.py <out-dir>")
    build(ROOT / sys.argv[1])
