# CRYPTYX for Agents

**CRYPTYX — Digital Asset Intelligence. Signal or noise, measured before your agent trades.**

Institutional-grade quant intelligence for digital assets. Scan the market on hundreds of metrics, study every prior instance of a move, and test the rules your agent runs on years of history.

It is a multi-factor, multi-horizon quant engine: hundreds of metrics across eight factor classes for the most-traded digital assets, each read as a z-score at eight standard horizons from 1 to 365 days, with daily history back to 2021. Your agent reads the intelligence; your rules decide; your exchange executes.

## Start with a goal

| Goal | Ask your agent |
| --- | --- |
| **Accumulate** with a rule, not a hunch | "My rule: add to ETH only when it reads −1.5σ or lower. Report where it stands now and the historical outcomes of prior instances." |
| **Take profit** when the data says extended | "Identify whether BTC's 90- and 180-day readings are a statistical outlier today, with forward returns against the base rate." |
| **Trade short-term** with sharper entries and exits | "Identify whether any of the 7- and 14-day readings on ETH, SOL and HYPE is a statistical outlier today, with forward returns against the base rate." |
| **Catch statistical outliers** | "Identify the assets with a two-sigma volatility expansion today." |
| **Hold long-term** on the right side of the trend | "Report whether the long-term trend in BTC and ETH is intact: identify whether their 180- and 365-day readings are a statistical outlier today, with forward returns against the base rate." |
| **Build and test strategies** | "Test buying BTC when its 30-day return is below −1.5σ: report forward returns at 7, 30 and 90 days against the base rate." |

σ: z-score on a trailing 365-day window, per asset. Today's readings come from the asset study; forward returns, the base rate and the hit rate come from the episode study, which runs a rule on every prior instance.

Every answer ends with one next step: a recheck you can ask your own agent to schedule, or one level deeper. You own the rules; CRYPTYX evaluates the conditions and reports the historical outcomes of prior instances, with sample sizes and base rates.

## What's under the hood

- **Asset intelligence:** Signal or noise: every factor class and horizon on one asset or a basket, ranked against the market, with the historical outcomes of similar readings.
- **Market scan:** scan every asset CRYPTYX covers for a condition on any metric and horizon.
- **Strategy research and backtesting:** one reading or several factors at once on the full daily history (back to 2021), every horizon vs the base rate.
- **Statistical outliers** by factor class (volatility expansion, trend emergence, flow turns), found by scanning a metric across all assets.

## Connect

**[Connect your agent](https://cryptyx.ai/c/plugin)**

Remote MCP: `https://mcp.cryptyx.ai/api/mcp`. Sign in through your client's OAuth flow. The overview, asset study, episode study, coverage and data freshness are free with daily limits; scans and backtests are on Pro.

## Skills

| Skill | Purpose |
| --- | --- |
| [cryptyx](skills/cryptyx/SKILL.md) | Entry point: routes each question by the user's goal |
| [cryptyx-holdings](skills/cryptyx-holdings/SKILL.md) | The asset study on each asset you hold or watch |
| [cryptyx-investigate](skills/cryptyx-investigate/SKILL.md) | Going deeper: every prior instance of a move and its historical outcomes, backtests |
| [cryptyx-build-setup](skills/cryptyx-build-setup/SKILL.md) | Test your own idea: from one reading to a multi-factor, multi-horizon combination, with episodes, hit rate, drawdowns and the base rate |

## Install

- **Grok Build:** install `cryptyx` from the Grok Build plugin marketplace.
- **Claude Code:** `/plugin marketplace add cryptyx-ai/cryptyx-agents`, then install `cryptyx`. Open `/mcp` to sign in.
- **Any MCP client:** add `https://mcp.cryptyx.ai/api/mcp` as a remote MCP server and sign in with OAuth.

## Network endpoints and credentials

- The only network endpoint is the CRYPTYX remote MCP server, `https://mcp.cryptyx.ai/api/mcp`, over HTTPS.
- Credentials: OAuth sign-in handled by your client. The plugin contains no API keys, scripts, hooks or local executables.
- Data sent: asset symbols and the analysis parameters of a rule (such as a reading, threshold and horizon). Never balances, position sizes, wallet addresses or exchange account identifiers.

## Packages

The repository root is itself a plugin in three layouts: `plugin.json` with `mcp.json` ([Agent Plugins 1.0.0](https://agent-plugins.org/), for Cursor, Hermes Agent and other compatible agents), `.claude-plugin/` with `.mcp.json` (Claude Code and Grok Build) and `.cursor-plugin/plugin.json` with `.mcp.json` (the Cursor / Grok Build marketplace). `python3 scripts/build-distributions.py dist` also builds five standalone packages under `dist/packages/`, with a `SHA256SUMS` file:

- `cryptyx-agent-plugin-vX.Y.Z`: portable [Agent Plugins 1.0.0](https://agent-plugins.org/) package (Cursor, Hermes and other compatible clients).
- `cryptyx-claude-vX.Y.Z`: Claude Code package (also readable by Grok Build).
- `cryptyx-cursor-vX.Y.Z`: Cursor / Grok Build marketplace package (`.cursor-plugin/plugin.json`, `.mcp.json`, `skills/`, `assets/logo.svg`).
- `cryptyx-codex-vX.Y.Z`: Codex marketplace containing the portable package.
- `cryptyx-chatgpt-vX.Y.Z` and `dist/cryptyx-chatgpt-vX.Y.Z.zip`: the ChatGPT and Codex plugin directory package (`.codex-plugin/plugin.json`, `.mcp.json`, `skills/`, `assets/`). The build runs `scripts/chatgpt_zip_check.py` on the ZIP and fails on a secret, hook, script, reviewer field, second MCP server, invalid SKILL.md frontmatter, a listing field over the directory's limits, or pricing and plan wording. Tier labels are removed from its skills. Icons: `python3 scripts/render-icons.py` re-renders them from the Level mark.

Claude Code: `claude --plugin-dir "$PWD"` from the extracted Claude package, then `/mcp` to sign in.

`assets/logo.svg` is the plugin logo and `assets/catalog-card.png` (1280 x 640) the catalog card.

## Privacy

CRYPTYX receives asset symbols and the analysis parameters of a rule (such as a reading, threshold and horizon), never balances, position sizes, wallet addresses or exchange account identifiers. Requests for assets not yet covered are counted per symbol and day, with no personal data, to decide which assets to add next.

## Legal notice

CRYPTYX provides historical market statistics. Nothing here is an offer, a solicitation or investment advice, and historical results do not predict future results. Digital assets carry substantial risk of loss.

## License

MIT. The license does not grant rights to CRYPTYX names or logos.
