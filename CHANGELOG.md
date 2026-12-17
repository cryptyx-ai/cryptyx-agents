# Changelog

## 0.8.6

- Holdings skill matches the current connector (outside review #7). The asset study (`get_coin_study`) returns today's readings only: the tactical lens (up to 30 days), the structural lens (90 days to a year), a separate `long_term` block for the 365-day horizon, 7-day realised volatility, standing, risk and the fit line. The skill no longer describes a per-reading historical outcomes block or a list of recent prior instances, which the connector does not return, and states each lens's state words (tactical: stretched, neutral or washed out; structural: constructive, neutral or weak) with their `state_basis`.
- Forward returns, the base rate and the hit rate of prior instances come only from the episode study (`get_episode_study`), with a preset that matches the question or custom conditions that state the user's rule. The router's goal table now names the episode study for the four goal prompts that ask for forward returns or historical outcomes (accumulate, take profit, trade short-term, hold long-term); the prompts themselves are unchanged. A ground rule says to ask which reading or horizon an underspecified rule means, and, if the episode study is not available to the account, to relay its message and quote no forward returns. The README says which study answers which part.
- ChatGPT review case "One asset, today's readings" (SOL): tools are `get_coin_study, get_episode_study`, and the expected behaviour takes forward returns only from the episode study (or says it is unavailable and quotes none).
- Data disclosure (outside review #13): "only asset symbols" was not accurate, because rule tests send a reading, an operator, a threshold and a horizon. The README (network endpoints and privacy), the package README, the ChatGPT description and long description, and the router and build-setup skills now say CRYPTYX receives asset symbols and the analysis parameters of a rule (such as a reading, threshold and horizon), never balances, position sizes, wallet addresses or exchange account identifiers.
- Build (outside review #8 and #14, merged in #11): the builder refuses an output path that is the repository root or contains it, a source directory or a path inside one, a path outside the repository other than the system temp directory, or an existing non-empty directory without the `.cryptyx-dist` marker it now writes; it builds in a fresh staging directory and swaps it in only when every check passes. Every file of every distribution passes a secret scan that includes CRYPTYX `cx_` keys, and findings name the file, line and category only, never the matched characters.

## 0.8.5

- Skill triggers scoped to CRYPTYX and crypto by name (Hermes Agent catalog review, NousResearch/hermes-agent#166373; founder approved the wording 11 Dec, "nous go"). The descriptions of `cryptyx`, `cryptyx-holdings` and `cryptyx-investigate` no longer trigger on generic questions ("how do my assets look", "is this move real", "has this happened before", "why", "the user names an asset", accumulate / take profit / trade short-term). Each now asks for a CRYPTYX read of a crypto asset, holdings or move. Applies to every package that ships `skills/`. No other copy changes.

## 0.8.4

- ChatGPT listing text: approved long description and capabilities (founder 9 Dec). `src/plugins/chatgpt/plugin.json`: `interface.longDescription` is the approved long description without its title line (from "Signal or noise, measured before your agent trades." to "Not investment advice."), with two ChatGPT-only trims the founder approved ("trim ok"): "CRYPTYX gives ChatGPT and any other MCP client" (no other host names) and "a first sign-in creates a CRYPTYX account" (no plan wording); and `interface.capabilities` are its six "What your agent can do" bullets, verbatim (each within 120 characters). `shortDescription` ("Digital Asset Intelligence"), the starter prompts, review test cases and release note are unchanged; no other package's copy changes.
- ChatGPT ZIP check: one narrow exemption from the pricing-wording scan, for the tool names "live prices" and "price history" on the long description's "Tools (N): ..." line only. Every other rule is unchanged; a test checks the exemption does not reach any other text.

## 0.8.3

- Wording: 'rules', not 'strategies' (founder 9 Dec). Every plugin description (root `plugin.json`, `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, the portable, Claude, Cursor and ChatGPT sources, including the ChatGPT long description), the README and the router skill now say "test the rules your agent runs on years of history", the wording approved for the Hermes Agent catalog entry. No other copy changes.
- The build's connector tool allowlist adds `get_tear_sheet` (Release 2 of the connector). No skill names it yet.

## 0.8.2

- Cursor / Grok Build marketplace manifest: `.cursor-plugin/plugin.json` at the repository root (source `src/plugins/cursor/plugin.json`, kept byte-identical by the build). It reuses the strings already shipped (name, display name, description, author, homepage, repository, license, keywords) and points at `skills/`, `.mcp.json` (the remote MCP server `https://mcp.cryptyx.ai/api/mcp`) and `assets/logo.svg`. No new listing copy.
- The build adds a fifth package, `cryptyx-cursor-vX.Y.Z` (`.cursor-plugin/plugin.json`, `.mcp.json`, `skills/`, `assets/logo.svg`, README, LICENSE), and fails if the Cursor manifest has a key outside Cursor's closed schema, a path that is absolute, climbs out of the plugin or does not exist, or a string that differs from the other manifests.
- `tests/test_release_manifests.py` checks the root and the built Cursor package the way Cursor's plugin validator does, and that every manifest carries the same version.

## 0.8.1

- Copy (founder decision 2026-12-07, one voice on every surface): a reading is its σ number and threshold. The goal prompts in the README and the router skill are the connector's first prompts, word for word ("identify whether … is a statistical outlier today, with forward returns against the base rate"; the accumulate rule "reads −1.5σ or lower"). σ is defined once per surface: "σ: z-score on a trailing 365-day window, per asset." The holdings skill lists the threshold tags (Beyond −2σ to Beyond +2σ) the asset study now returns. The ChatGPT listing text, starter prompt, review test cases and release note follow the same wording.
- ChatGPT starter prompt (founder approved 2026-12-08): the accumulate rule, "My rule: add to ETH only when it reads −1.5σ or lower. Report where it stands and the historical outcomes of prior instances." ("now" dropped to fit the 128-character directory limit; the README and router skill keep it).
- Build-setup skill examples (founder approved 2026-12-08): funding is written in σ form with no sign word ("funding below −1σ"; "Trend efficiency above +1.5σ AND funding below −1σ"). σ is a position on the asset's trailing 365-day window, not the sign of funding.
- The README "Connect" section links to `https://cryptyx.ai/c/plugin`.
- The build and the ChatGPT ZIP check now fail on the retired reading wording ("against its own history", "own trailing year", "1-year history", "how stretched", "statistically oversold", "a high/low reading"). "Stretched" on its own stays allowed as a lens `state` value.

## 0.8.0

- Directory listings: the repository root is now also an Agent Plugins 1.0.0 package, with `plugin.json` and `mcp.json` at the root (one Streamable HTTP server, `https://mcp.cryptyx.ai/api/mcp`, no headers), for the Cursor marketplace and the Hermes Agent plugin catalog. The Claude Code and Grok Build layout (`.claude-plugin/`, `.mcp.json`) is unchanged. `assets/logo.svg` and a 2:1 `assets/catalog-card.png` are committed for the listings.
- The exchange bridge skill is no longer shipped in any package; four skills remain (router, holdings, investigate, build-setup). The router and holdings skills work from the assets the user names.
- Plugin descriptions use the listing copy: "Signal or noise, measured before your agent trades." with the count-free one-liner. The repository address is `cryptyx-ai/cryptyx-agents` in every manifest and README.
- Copy: the README opens with the current hook, its first prompts match the connector's, and "historical outcomes" replaces "what followed"; "Statistical outliers" replaces "Statistically significant shifts"; the factor class list says "liquidity", not "order book"; skills name readings by their plain label and never show raw IDs; the legal notice drops the sentence about orders on the user's exchange.
- The build now checks every shipped file (not only the ChatGPT ZIP) for house-register wording, model-vendor names and raw metric IDs, keeps the root `plugin.json` and `mcp.json` byte-identical to their sources, and checks the logo and catalog card. `tests/test_release_manifests.py` validates the root against the vendored Agent Plugins schemas and the layout Grok Build indexes.

## 0.7.1

- ChatGPT package: review metadata in `.codex-plugin/plugin.json` under `extensions.com.openai`: `review.test_cases` (5 positive with prompt, tools and expected behaviour; 3 negative with prompt and expected behaviour) and `publication.release_notes`. The dashboard marks review cases as managed by the ZIP, so they must ship in it. No demo recording URL yet, and no reviewer credentials (those go in the dashboard's secure form).
- The ZIP check requires exactly 5 positive and 3 negative cases when cases are present, and scans them and the release note for banned copy.

## 0.7.0

- New build target for the ChatGPT and Codex plugin directory: `dist/cryptyx-chatgpt-vX.Y.Z.zip` in the Codex layout (`.codex-plugin/plugin.json` with the listing `interface`, one remote MCP server in `.mcp.json`, four skills, `assets/` icons rendered from the Level mark). No hooks, scripts, secrets, test credentials or reviewer instructions; the build checks the ZIP and fails if any appear.
- The ChatGPT package leaves out the exchange bridge (directory plugins must not direct the model to other connectors or towards trades) and strips free and Pro labels from its skills (no pricing or plan wording); limit messages from the server are relayed as returned.
- House register pass on every skill: "historical outcomes", "prior instances" and "forward returns" replace "what followed", "what happened last time" and "past episodes"; "statistical outlier" replaces "statistically significant shift" and "extreme" for a reading; the router opens with the hook "Signal or noise, measured before your agent trades."; first prompts match `lib/positioning.ts` and use report, identify or test; horizons are explained with the approved buckets sentence.
- `tests/`: unit tests that the built ZIP passes its check and that the check catches env files, keys, hooks, reviewer fields, extra servers, bad frontmatter and pricing wording. CI runs them.

## 0.6.1

- Count-free copy (founder approved 2026-11-20): the plugin descriptions, README and skills no longer state scale numbers that drift as the engine grows ("200+ assets", "670+ metrics", "5+ years"). They say "hundreds of metrics", "the most-traded digital assets" and "every covered asset", and readings are scored against the asset's own trailing year, with daily history back to 2021 (the previous "scored against 5+ years" was wrong).
- "asset", not "coin", in the plugin README and the Binance and Hyperliquid exchange-bridge references.
- The build fails if shipped copy (READMEs, plugin and marketplace manifests, skills) carries a scale number or "coin" in prose; a GitHub Action runs the build on every PR.

## 0.6.0

- Release 1 of the CRYPTYX connector: skills use only the 11 tools the remote MCP now lists (overview, asset study, episode study, metric scan, single-metric and multi-factor backtests, price history, live prices, data freshness, coverage, featured metrics). Heat check, notable read, regime, setups and signals, divergences and custom triggers are no longer referenced; they stay available on the CRYPTYX REST API and x402.
- New routes: "is this move real / what followed" and "should I add on this dip" go to the asset study, then the episode study (free, 3 a day). Regime questions are answered from the readings.
- Every answer ends with a next step the user can take; the agent never promises to alert, ping, monitor or schedule. No buy, sell, add, trim or scale-in menus.
- One-liner aligned with the remote MCP server; "asset", not "coin", in prose.
- The build fails if a skill names a tool the connector does not list.

## 0.5.0

- One CRYPTYX on every surface: the README, plugin descriptions and router skill use the same positioning as the remote MCP server ("Sharpen your edge. Feed your agent the CRYPTYX quant engine."; institutional-grade quantitative intelligence, in plain English or all the way down).
- The router routes by goal: accumulate, take profit, trade short-term, catch statistically significant shifts, hold long-term, build and test strategies. Each goal has a first prompt and one next step.
- Horizons: all 8 (1–365 days) named, with groupings suggested rather than imposed.
- Removed advice-style copy ("add, trim or hold").

## 0.4.1

- README lists all five skills (adds `cryptyx-build-setup`, shipped in 0.4.0).

## 0.4.0

- New skill `cryptyx-build-setup`: the deep path from one reading to a multi-factor, multi-horizon setup or signal of the user's own (readings → conditions → setups → signals), reported with the full analytics: episodes, returns, hit rate and Sharpe against the coin's base rate, drawdowns, every horizon, and warnings.
- Router and investigate skills route "test my own idea" questions to it.

## 0.3.0

- Journey re-centred on THE STUDY (`get_coin_study`): two-horizon read per coin, what followed similar readings in the coin's history (7/30/90 days, listed as history), setups firing or close to firing, what changed. Multi-coin scan via `get_heat_check`.
- Retired the cross-coin allocation read and the invented read names; describe, never prescribe.

## 0.2.0

- Recurring checks lead with what changed: every Pressure, Allocation and Notable Read carries a `changes` block (default 7 days back), and the skills tell agents to open with it.
- Pressure Read and Notable Read naming; pooled-record explanation; repo root installable for Grok Build and the Claude Code marketplace.

## 0.1.0 — Unreleased

- Four skills: `cryptyx` (router), `cryptyx-holdings` (Pressure Read, Allocation Read), `cryptyx-investigate` (deeper reads on request), `cryptyx-exchange-bridge` (Coinbase, Kraken, Binance, Hyperliquid references; symbols only).
- Portable, Claude Code (Grok Build-readable) and Codex packages built from one skill library, with validation and checksums.
