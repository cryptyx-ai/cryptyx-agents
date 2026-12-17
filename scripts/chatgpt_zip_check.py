#!/usr/bin/env python3
"""Check a CRYPTYX ChatGPT plugin ZIP before it is uploaded to the OpenAI plugin directory.

Usage: python3 scripts/chatgpt_zip_check.py dist/cryptyx-chatgpt-vX.Y.Z.zip

Fails (exit 1, one line per finding) unless the ZIP:
  - has the Codex layout: .codex-plugin/plugin.json, .mcp.json, skills/<name>/SKILL.md, assets/;
  - carries no secrets, credentials, env files, keys, hooks, app references, scripts or executables
    (a secret finding names the file, line and category only, never the matched characters, so CI logs stay clean);
  - has no `test_credentials`, `reviewer_instructions`, `clientSecret` or server `headers` anywhere;
  - declares exactly one remote MCP server, https://mcp.cryptyx.ai/api/mcp;
  - has a manifest within OpenAI's published submission limits (developers.openai.com/plugins/deploy/submission);
  - has valid SKILL.md frontmatter (name matches its folder, non-empty description) and working links;
  - carries none of the copy OpenAI or the house register rules out (pricing or plan wording,
    "what followed", raw metric IDs, model vendor names).
Standard library only, so CI needs no extra packages.
"""

from __future__ import annotations

import json
import re
import struct
import sys
import zipfile
from pathlib import PurePosixPath

MCP_URL = "https://mcp.cryptyx.ai/api/mcp"
MANIFEST = ".codex-plugin/plugin.json"
MCP_CONFIG = ".mcp.json"
MAX_ASSET_BYTES = 5 * 1024 * 1024
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
LINK_RE = re.compile(r"\]\(([^)#]+)(?:#[^)]*)?\)")

# Files that must never ship: env files, keys and certificates, hooks, app references,
# package-manager credentials, scripts and executables (the plugin is skills + one remote server).
FORBIDDEN_PATH = re.compile(
    r"(^|/)(\.env[^/]*|\.npmrc|\.netrc|\.pypirc|id_rsa[^/]*|id_ed25519[^/]*|credentials[^/]*|secrets?[^/]*"
    r"|\.app\.json|hooks?(/|\.json$)|\.claude/|\.git/|\.DS_Store)"
    r"|\.(pem|key|p12|pfx|crt|cer|keystore|sh|bash|zsh|py|js|mjs|cjs|ts|exe|bin|dylib|so)$",
    re.I,
)
ALLOWED_EXT = {".json", ".md", ".png", ".txt", ""}

SECRET_PATTERNS = (
    # CRYPTYX API keys start with cx_ (same pattern as lib/founder-board/guards.ts in the cryptyx repo).
    ("CRYPTYX API key", re.compile(r"\bcx_(?:live_|test_)?[A-Za-z0-9]{20,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\bA(?:KIA|SIA)[0-9A-Z]{16}\b")),
    ("API secret key", re.compile(r"\b(?:sk|rk|pk)[-_](?:live|test|proj|ant)?[-_]?[A-Za-z0-9]{16,}")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("bearer token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,}", re.I)),
    ("credential in URL", re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@", re.I)),
    (
        "assigned secret",
        re.compile(
            r"(?:api[_-]?key|secret|password|passwd|token|client[_-]?secret)\s*[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9/+_.-]{8,}",
            re.I,
        ),
    ),
)
# Keys OpenAI's ZIP metadata rejects, or that would carry credentials or reviewer access.
FORBIDDEN_KEYS = {
    "test_credentials", "reviewer_instructions", "clientsecret", "client_secret",
    "password", "apikey", "api_key", "token", "apps", "hooks",
}

# Copy rules for shipped text. OpenAI: descriptions do not advertise pricing, subscriptions,
# free trials, discounts or promotions, and plugins do not promote upgrades (plugin guidelines
# 1.3 and 5.1). House register: no "what followed" / "what happened next" / "past cases",
# no "unusual" or "extreme" for a reading, the retired "sharpen your edge" hook, no raw
# metric IDs, no model vendor names ("ChatGPT", the host app, is allowed), "agent" not "assistant".
BANNED_COPY = (
    ("pricing or plan wording", re.compile(
        r"(?<![-\w])(?:free|pro|premium|pricing|priced?|subscriptions?|subscribe|upgrades?|trial|discounts?|"
        r"promo(?:tion)?s?|plans?|paid|pay per call|per call|x402|checkout|billing|credits?)(?![-\w])",
        re.I,
    )),
    ("house register", re.compile(
        r"what followed|what happened next|what happened last time|past cases?|unusual|extreme|sharpen your edge|"
        r"\bassistants?\b",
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
    ("model vendor name", re.compile(r"\b(?:Anthropic|Claude|OpenAI|GPT-?\d*|Gemini|Llama|Mistral|Grok)\b")),
    ("raw metric ID", re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")),
)

# Tool-name exemption for the pricing scan (see check(), "Copy rules"): only the "Tools (N): ..." line.
TOOLS_LINE_RE = re.compile(r"^Tools \(\d+\): [^\n]*$", re.M)
TOOL_NAME_EXEMPT_RE = re.compile(r"\b(?:live prices|price history)\b")

INTERFACE_LIMITS = {"displayName": 30, "shortDescription": 30, "longDescription": 4000, "developerName": 80}
URL_FIELDS = ("websiteURL", "supportURL", "privacyPolicyURL", "termsOfServiceURL")


def secret_findings(name: str, text: str) -> list[str]:
    """Secret-pattern findings for one text file: file, line and category only. The matched characters are never
    echoed, because these lines reach build and CI logs."""
    findings = []
    for label, pattern in SECRET_PATTERNS:
        for m in pattern.finditer(text):
            findings.append(f"{name}:{text.count(chr(10), 0, m.start()) + 1}: possible {label} (value withheld)")
    return findings


def png_size(data: bytes) -> tuple[int, int] | None:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def walk_keys(node: object, path: str = ""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield f"{path}.{k}".lstrip("."), k, v
            yield from walk_keys(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk_keys(v, f"{path}[{i}]")


def frontmatter(text: str) -> dict[str, str] | None:
    """Minimal YAML frontmatter reader: `---`, flat `key: value` lines, `---`."""
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    fields: dict[str, str] = {}
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not kv:
            return None
        fields[kv.group(1)] = kv.group(2).strip().strip("'\"")
    return fields


def check(zip_path: str) -> list[str]:
    errors: list[str] = []
    try:
        zf = zipfile.ZipFile(zip_path)
    except (OSError, zipfile.BadZipFile) as exc:
        return [f"cannot open {zip_path}: {exc}"]
    names = [n for n in zf.namelist() if not n.endswith("/")]
    files = {n: zf.read(n) for n in names}

    # Layout and forbidden files.
    for n in names:
        p = PurePosixPath(n)
        if p.is_absolute() or ".." in p.parts:
            errors.append(f"{n}: unsafe path")
        if FORBIDDEN_PATH.search(n):
            errors.append(f"{n}: file type or name that must not ship (secret, hook, script or executable)")
        elif p.suffix.lower() not in ALLOWED_EXT:
            errors.append(f"{n}: unexpected file type {p.suffix}")
        info = zf.getinfo(n)
        if (info.external_attr >> 16) & 0o111:
            errors.append(f"{n}: executable bit set")
    for required in (MANIFEST, MCP_CONFIG):
        if required not in files:
            errors.append(f"missing {required}")
    if errors and (MANIFEST not in files or MCP_CONFIG not in files):
        return errors

    # Secrets in any text file.
    for n, data in files.items():
        if n.endswith(".png"):
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            errors.append(f"{n}: not UTF-8 text")
            continue
        errors.extend(secret_findings(n, text))

    # JSON: parse, forbidden keys.
    parsed: dict[str, object] = {}
    for n in [x for x in names if x.endswith(".json")]:
        try:
            parsed[n] = json.loads(files[n])
        except ValueError as exc:
            errors.append(f"{n}: invalid JSON ({exc})")
            continue
        for path, key, value in walk_keys(parsed[n]):
            if key.lower() in FORBIDDEN_KEYS:
                errors.append(f"{n}: forbidden key {path}")
            if key == "headers" and value:
                errors.append(f"{n}: non-empty server headers at {path}")
    manifest = parsed.get(MANIFEST)
    mcp = parsed.get(MCP_CONFIG)
    if not isinstance(manifest, dict) or not isinstance(mcp, dict):
        return errors + ["manifest or MCP config did not parse to an object"]

    # MCP: exactly one remote server, the canonical endpoint, no auth material.
    servers = mcp.get("mcpServers")
    if not isinstance(servers, dict) or len(servers) != 1:
        errors.append(f"{MCP_CONFIG}: expected exactly one server in mcpServers")
    else:
        server = next(iter(servers.values()))
        if not isinstance(server, dict) or server.get("url") != MCP_URL:
            errors.append(f"{MCP_CONFIG}: server url must be {MCP_URL}")
        elif server.get("type") == "none" or "command" in server:
            errors.append(f"{MCP_CONFIG}: must be a remote server with OAuth, not local or type none")

    # Manifest: identity and listing fields against OpenAI's published limits.
    name = manifest.get("name", "")
    if not isinstance(name, str) or not NAME_RE.match(name) or len(name) > 64:
        errors.append(f"{MANIFEST}: name must be lowercase-hyphenated, at most 64 characters")
    if not SEMVER_RE.match(str(manifest.get("version", ""))):
        errors.append(f"{MANIFEST}: version must be semver")
    if not manifest.get("description") or len(manifest["description"]) > 4000:
        errors.append(f"{MANIFEST}: description required, at most 4000 characters")
    if not isinstance(manifest.get("author"), dict) or not manifest["author"].get("name"):
        errors.append(f"{MANIFEST}: author.name required")
    if len(manifest.get("keywords", [])) > 25:
        errors.append(f"{MANIFEST}: at most 25 keywords")
    if manifest.get("skills") != "./skills/" or manifest.get("mcpServers") != f"./{MCP_CONFIG}":
        errors.append(f'{MANIFEST}: skills must be "./skills/" and mcpServers "./{MCP_CONFIG}"')
    ui = manifest.get("interface")
    if not isinstance(ui, dict):
        errors.append(f"{MANIFEST}: interface object required")
        ui = {}
    for field, limit in INTERFACE_LIMITS.items():
        value = ui.get(field)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            errors.append(f"{MANIFEST}: interface.{field} required, at most {limit} characters")
    if not ui.get("category"):
        errors.append(f"{MANIFEST}: interface.category required")
    caps = ui.get("capabilities")
    if not isinstance(caps, list) or len(caps) > 20 or any(not isinstance(c, str) or len(c) > 120 for c in caps):
        errors.append(f"{MANIFEST}: interface.capabilities must be a list of at most 20 strings of 120 characters")
    for field in URL_FIELDS:
        url = ui.get(field, "")
        if not isinstance(url, str) or not url.startswith("https://") or len(url) > 1024 or "@" in url:
            errors.append(f"{MANIFEST}: interface.{field} must be an HTTPS URL without credentials")
    prompts = ui.get("defaultPrompt", [])
    prompts = [prompts] if isinstance(prompts, str) else prompts
    if len(prompts) > 3 or len(set(prompts)) != len(prompts) or any(len(p) > 128 for p in prompts):
        errors.append(f"{MANIFEST}: defaultPrompt must be at most 3 unique prompts of 128 characters")
    for field in ("brandColor", "brandColorDark"):
        if field in ui and not COLOR_RE.match(str(ui[field])):
            errors.append(f"{MANIFEST}: interface.{field} must be #RRGGBB")
    for field in ("logo", "composerIcon", "logoDark", "composerIconDark"):
        if field not in ui:
            if field in ("logo", "composerIcon"):
                errors.append(f"{MANIFEST}: interface.{field} required")
            continue
        ref = str(ui[field])
        target = ref[2:] if ref.startswith("./") else None
        if target is None or target not in files:
            errors.append(f"{MANIFEST}: interface.{field} {ref} must be a ./ path to a file in the ZIP")
            continue
        data = files[target]
        size = png_size(data)
        if len(data) > MAX_ASSET_BYTES:
            errors.append(f"{target}: larger than 5 MiB")
        if size is None:
            errors.append(f"{target}: not a PNG")
        elif size[0] != size[1] or size[0] < 48 or size[0] > 4096:
            errors.append(f"{target}: icon must be square, 48 to 4096 px (got {size[0]}x{size[1]})")
    openai_ext = manifest.get("extensions", {}).get("com.openai", {})
    # Review metadata (optional in the ZIP; if present it must be complete, because cases imported from
    # the ZIP are read-only in the dashboard): exactly 5 positive and 3 negative cases for initial MCP review.
    cases = openai_ext.get("review", {}).get("test_cases")
    if cases is not None:
        positive, negative = cases.get("positive", []), cases.get("negative", [])
        if len(positive) != 5 or len(negative) != 3:
            errors.append(f"{MANIFEST}: review.test_cases needs exactly 5 positive and 3 negative cases")
        for kind, items, required in (
            ("positive", positive, ("description", "prompt", "tools_triggered", "expected_behavior")),
            ("negative", negative, ("description", "prompt")),
        ):
            for i, case in enumerate(items):
                missing = [f for f in required if not str(case.get(f, "")).strip()]
                if missing:
                    errors.append(f"{MANIFEST}: review.test_cases.{kind}[{i}] missing {missing}")
                if len(str(case.get("description", ""))) > 4000:
                    errors.append(f"{MANIFEST}: review.test_cases.{kind}[{i}].description over 4000 characters")
    onboarding = openai_ext.get("onboardingSkill")
    if onboarding and onboarding[2:] not in files:
        errors.append(f"{MANIFEST}: onboardingSkill {onboarding} is not in the ZIP")

    # Skills: valid frontmatter, folder name, links that resolve inside the ZIP.
    skill_files = sorted(n for n in names if re.fullmatch(r"skills/[^/]+/SKILL\.md", n))
    if not skill_files:
        errors.append("no skills/<name>/SKILL.md in the ZIP")
    for n in skill_files:
        text = files[n].decode("utf-8", "replace")
        fm = frontmatter(text)
        folder = n.split("/")[1]
        if fm is None:
            errors.append(f"{n}: missing or malformed YAML frontmatter")
            continue
        if set(fm) != {"name", "description"}:
            errors.append(f"{n}: frontmatter must hold exactly name and description (found {sorted(fm)})")
        if fm.get("name") != folder or not NAME_RE.match(folder) or len(folder) > 64:
            errors.append(f"{n}: frontmatter name must equal the folder name ({folder})")
        if not fm.get("description") or len(fm["description"]) > 1024:
            errors.append(f"{n}: description required, at most 1024 characters")
    for n in [x for x in names if x.startswith("skills/") and x.endswith(".md")]:
        for link in LINK_RE.findall(files[n].decode("utf-8", "replace")):
            if link.startswith(("http://", "https://")):
                continue
            target = str(PurePosixPath(n).parent / link)
            parts: list[str] = []
            for part in target.split("/"):
                if part == "..":
                    parts.pop() if parts else None
                elif part != ".":
                    parts.append(part)
            if "/".join(parts) not in files:
                errors.append(f"{n}: broken link {link}")

    # Copy rules on everything a reader or the model sees.
    # One narrow exemption (0.8.4): in the long description's "Tools (N): ..." line, the tool names
    # "live prices" and "price history" name market-data tools, not pricing, so only those two names
    # on that one line are masked before the pricing-wording scan. Every other rule and field is unchanged.
    scanned_ui = dict(manifest.get("interface") or {})
    if isinstance(scanned_ui.get("longDescription"), str):
        scanned_ui["longDescription"] = TOOLS_LINE_RE.sub(
            lambda m: TOOL_NAME_EXEMPT_RE.sub("", m.group(0)), scanned_ui["longDescription"]
        )
    listing = json.dumps(
        {k: manifest.get(k) for k in ("description", "keywords")}
        | {"interface": scanned_ui}
        | {"review": manifest.get("extensions", {}).get("com.openai", {}).get("review"),
           "publication": manifest.get("extensions", {}).get("com.openai", {}).get("publication")},
        ensure_ascii=False,
    )
    texts = {f"{MANIFEST} (listing fields)": listing}
    texts.update({n: files[n].decode("utf-8", "replace") for n in names if n.endswith(".md")})
    for n, text in texts.items():
        for label, pattern in BANNED_COPY:
            for m in pattern.finditer(text):
                errors.append(f'{n}: {label}: "{m.group(0)}"')
    return errors


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: chatgpt_zip_check.py <zip>")
    errors = check(sys.argv[1])
    if errors:
        print("ChatGPT ZIP check failed:\n  " + "\n  ".join(errors), file=sys.stderr)
        raise SystemExit(1)
    print(f"ChatGPT ZIP check passed: {sys.argv[1]}")


if __name__ == "__main__":
    main()
