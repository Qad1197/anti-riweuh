---
name: agent-hygiene
description: Audit, deduplicate, and optimize bloated MCP servers, plugins, and Agent Skills across Antigravity, Claude Code, and Cursor. Use when the user asks to audit MCPs or skills, find overlapping or token-heavy tools, fix context budget overflow, clean up unused skills, or hibernate seasonal MCP servers.
license: MIT
metadata:
  author: Qadryansyah WPR
  version: "1.0.0"
---

# Agent Hygiene — MCP & Skill Bloat Auditor

Keep AI coding agents fast, focused, and token-efficient without deleting credentials you might need later.

## Core Principles

1. **Never bloat context to save context:** Run the zero-dependency local scanner (`scripts/scan.py`) instead of reading dozens of config files and `SKILL.md` files into the prompt.
2. **Never delete secrets blindly:** Always offer **Hibernate** (`mcp_config.disabled.json` parking lot) for seasonal MCP servers with API keys, and never print raw keys/tokens in reports.
3. **Require explicit approval before any mutation:** Present a clear action table and stop before editing configs or deleting skill folders.

---

## Workflow

### Phase 1 — Zero-Bloat Local Scan

Run the read-only local scanner from this skill's directory (use `py -3` on Windows if `python` is not on `PATH`):

```bash
python scripts/scan.py --format md
```

If you need structured data for programmatic filtering, pass `--format json`. To inspect top N largest skills, pass `--top 15`.

### Phase 2 — Overlap, Health, Duplicate & Token-Burn Analysis

Analyze the scanner output across five dimensions:

1. **Top Token Burners & Dead Weight:**
   - Rank MCP servers and skill prefix clusters (`<prefix>-*`) by estimated token footprint.
   - Flag **Context Budget Overflow** if total installed skills exceed `80`.
   - Flag **Oversized** (`>15 KB`) or **Malformed** skills (missing YAML frontmatter or `description`).
2. **Broken MCP Health Check:**
   - Flag local MCP servers whose executable path no longer exists on disk (`broken-path`).
3. **Functional & Content-Level Overlap Detection:**
   - Identify MCP servers/plugins serving the same domain (e.g., duplicate Excel, Context, CAD, or Search tools).
   - Identify **Content-Level Duplicate Skills** (`>= 65%` body similarity) even when their folder names are completely different.
4. **Startup Performance:**
   - Flag `npx` / `uvx`-based MCP servers as **slow-start** when a local `.venv` or compiled binary alternative is available.
5. **Periodic Hygiene Reminder:**
   - Surface the `Hygiene Reminder` banner when it has been `>= 14 days` since the last audit or when `>= 10` skills / `>= 2` MCPs were added.

### Phase 3 — `[STOP – WAIT FOR APPROVAL]` Action Plan

Present a concise summary table before making any changes:

| Item | Type | Issue Found | Recommended Action |
| :--- | :--- | :--- | :--- |
| `<name>` | MCP / Plugin / Skill | Overlap / Slow `npx` / Unused / Overflow | **Delete** / **Hibernate** / **Disable Plugin** / **Keep** |

Ask the user to confirm which items to **Delete**, **Hibernate**, **Disable**, or **Keep**. **Do not modify any file or delete any folder until the user replies.**

### Phase 4 — Safe Execution & Verification

Once approved:

1. **Back up first:** Copy modified config files (e.g. `mcp_config.json` -> `mcp_config.json.bak`) or move hibernated MCP entries into `mcp_config.disabled.json` so API keys and args stay intact for future reactivation.
2. **Disable plugins cleanly:** Set `"enabled": false` in the agent's plugin config (e.g. `~/.gemini/config/config.json`) rather than deleting managed plugin files.
3. **Remove approved skills/duplicates:** Delete only the explicitly approved skill folders or duplicate MCP entries.
4. **Secret safety:** Never echo raw API keys, headers, or tokens in chat output.
5. **Verify & Record Audit State:** Re-run `python scripts/scan.py --format md --mark-audited` to confirm the reduced footprint and record the baseline for future drift reminders, and remind the user to start a new chat session or restart their agent IDE for MCP/plugin changes to take effect.
