# Agent Hygiene

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-3776AB.svg)](https://www.python.org/)
[![Dependencies: Zero](https://img.shields.io/badge/Dependencies-Zero-brightgreen.svg)](#)
[![Cross-Agent](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Cursor-purple.svg)](#)
[![Tests: 4/4 Passing](https://img.shields.io/badge/Tests-4%2F4%20Passing-success.svg)](#verified-benchmark--test-results)

**Audit, deduplicate, and slim down bloated MCP servers, plugins, and Agent Skills — without losing your API keys or burning tokens.**

---

## Why Agent Hygiene?

Power users of AI coding agents (**Antigravity**, **Claude Code**, **Cursor**) quickly accumulate dozens of MCP servers and hundreds (or thousands) of skills. That causes four silent problems:

1. **Token Burn:** Long MCP tool lists, plugin `AGENTS.md` rules, and massive `SKILL.md` collections eat context on every turn.
2. **Context Budget Overflow:** Agents silently truncate or drop skills once your skill count exceeds budget limits.
3. **Redundant & Slow Tools:** Duplicate MCP servers (e.g., 3 Excel MCPs or 2 Context MCPs) confuse tool selection, and `npx`/`uvx` servers add startup lag.
4. **Silent Dead Weight:** Broken local MCP paths, malformed `SKILL.md` files, and near-identical skills under different folder names stay invisible.

**Agent Hygiene** solves this with a **zero-dependency local Python scanner** (`scripts/scan.py`) paired with a strict **4-phase `SKILL.md` workflow**. Instead of making your AI read 100+ files into context, the scanner summarizes everything locally in seconds.

---

## Comparison: Agent Hygiene vs. Alternatives

| Capability | Generic Skill Linters | Manual Cleanup | **Agent Hygiene** |
| :--- | :---: | :---: | :---: |
| **Zero external dependencies (stdlib only)** | Rarely | N/A | **Yes (Python 3.8+)** |
| **Scans Antigravity, Claude Code & Cursor** | Partial | Manual | **Yes (Auto-detected)** |
| **Token & context budget overflow estimator** | No | Guesswork | **Yes (Per cluster & skill)** |
| **Functional MCP overlap & `npx` lag check** | No | Manual | **Yes** |
| **Broken local MCP path detector (`broken-path`)** | No | No | **Yes** |
| **Content-level duplicate skill detection (Jaccard)** | No | No | **Yes (`>=65%` body match)** |
| **Malformed & oversized (`>15 KB`) skill flags** | Format only | No | **Yes** |
| **Hibernate parking lot (`mcp_config.disabled.json`)** | No | Lose API keys | **Yes (Preserves credentials)** |
| **Periodic drift reminder (`--mark-audited`)** | No | No | **Yes (14d / `+10` skills)** |
| **Automatic secret & API key redaction** | Rarely | N/A | **Yes** |

---

## How It Works

```mermaid
flowchart LR
    A["Phase 1: Local Scan<br/>python scripts/scan.py --format md"] --> B["Phase 2: Analyze<br/>Overlaps, Broken Paths, Duplicates, Token Burn"]
    B --> C{"Phase 3: STOP<br/>User Approval Gate"}
    C -->|Approved| D["Phase 4: Safe Execute & Verify<br/>Backup, Hibernate, Prune, --mark-audited"]
```

1. **Zero-Bloat Local Scan:** The agent runs `scripts/scan.py` locally instead of reading hundreds of configs and `SKILL.md` files into the LLM prompt.
2. **Multi-Dimension Analysis:** Ranks Top Token Burners, flags functional MCP overlaps (`excel`, `context`, `cad`, `blender`, `browser`, `search`, `figma`, `sheets`), checks local executable paths, and detects near-duplicate skill bodies via an inverted-index Jaccard similarity check.
3. **`[STOP – WAIT FOR APPROVAL]` Gate:** Presents a clear action table (**Delete**, **Hibernate**, **Disable Plugin**, **Keep**) and waits for explicit user confirmation.
4. **Safe Execution & Baseline Tracking:** Backs up configs, parks seasonal MCPs in `mcp_config.disabled.json` with credentials intact, re-runs `scan.py --mark-audited` to verify savings, and sets a baseline for future drift reminders.

---

## Key Features

- **Zero-Bloat Local Scanner:** Pure Python stdlib (`Python 3.8+`, no `pip install`).
- **Broken MCP Health Check:** Detects local MCP binaries/scripts whose executable path no longer exists on disk (`broken-path`).
- **Functional & Content-Level Overlap Detection:** Flags duplicate MCP domains **and** catches near-duplicate `SKILL.md` bodies (`>=65%` Jaccard similarity) even when folder names differ.
- **Dead-Weight Skill Detector:** Flags malformed skills (missing YAML frontmatter or `description:`) and oversized `SKILL.md` files (`>15 KB`).
- **Periodic Hygiene Reminder (`--mark-audited`):** Tracks baseline counts in `~/.agent-hygiene-state.json` and reminds you to re-audit after 14 days or rapid MCP/skill bloat (`+10` skills / `+2` MCPs).
- **Startup Lag Detection:** Spots `npx`/`uvx`/`bunx` slow-start MCPs when local binary/venv alternatives exist.
- **Skill Prefix Clustering & Token Estimation:** Groups massive skill families (e.g., `azure-*`, `blender-*`, `remotion-*`) and warns on context budget overflow (`>80` skills).
- **Hibernate Workflow (`mcp_config.disabled.json`):** Park seasonal MCP servers without deleting their URLs, headers, or API keys.
- **Automatic Secret Redaction:** Recursively masks keys, tokens, passwords, cookies, query params, and bearer headers before printing any output.

---

## Verified Benchmark & Test Results

Verified on Windows 11 with **Python 3.15.2**:

- **Unit Test Suite (`py -3 -m unittest discover -s tests -v`):**
  - `4/4` tests passing (`OK` in `~0.41s`), covering MCP discovery, functional domain overlap, `npx` slow-start flagging, `broken-path` detection, skill clustering, malformed/oversized flags, content-level Jaccard duplicates, drift reminder triggers, and secret redaction.
- **Real-World Live Scan Benchmark:**
  - Scanned **3 config files**, **9 active MCP servers**, **21 plugins**, and **3,661 installed skills** (`~7,763,819` est. tokens across `SKILL.md` files) in **`~6.52s`**.
  - Detected **20 near-duplicate skill pairs** (`content_duplicates`), `0` broken MCP paths, and `0` malformed frontmatter entries—with **zero** leaked secrets.

---

## Sample Output

```markdown
# Agent Hygiene Audit Report

> **Hygiene Reminder:** Audit recommended (never audited before).

- **Scanned Configs:** 3
- **MCP Servers Found:** 9
- **Plugins Found:** 21
- **Installed Skills:** 3661 (~7763819 est. tokens across SKILL.md files)
- **WARNING:** Skill count exceeds 80 (high risk of context budget overflow).

## 1. MCP Servers
| Server | Source | Startup | Health | Domains | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `excel-mcp-server` | antigravity-app | local-binary | ok | excel | active |
| `negokaz-excel-mcp` | antigravity-app | npx/uvx (slow-start) | npx | excel | active |
```

---

## Installation

### Option A — Antigravity / Shared Agents (`~/.agents/skills`)

```bash
git clone https://github.com/Qad1197/agent-hygiene.git ~/.agents/skills/agent-hygiene
```

On Windows PowerShell:

```powershell
git clone https://github.com/Qad1197/agent-hygiene.git "$env:USERPROFILE\.agents\skills\agent-hygiene"
```

### Option B — Claude Code (`~/.claude/skills`)

```bash
git clone https://github.com/Qad1197/agent-hygiene.git ~/.claude/skills/agent-hygiene
```

---

## Usage & CLI Reference

### Run the standalone scanner

```bash
# Default Markdown report (read-only)
python scripts/scan.py --format md

# Structured JSON report
python scripts/scan.py --format json

# Show top 20 largest skills
python scripts/scan.py --top 20

# Record baseline for future drift reminders (~/.agent-hygiene-state.json)
python scripts/scan.py --format md --mark-audited
```

*(On Windows without `python` on `PATH`, use `py -3 scripts/scan.py ...`)*

### Ask your AI Agent

Once installed as a skill, simply ask your agent:

> *"Audit my MCPs and skills for overlaps, duplicates, broken paths, and token bloat."*

---

## Safety & Privacy Guarantees

- **Read-only by default:** `scripts/scan.py` never alters configs unless you explicitly pass `--mark-audited` (which only writes `~/.agent-hygiene-state.json`).
- **No network calls:** 100% local execution using Python's standard library.
- **Secret redaction:** Keys containing `key`, `token`, `secret`, `password`, `authorization`, or `cookie` (plus inline Bearer/query credentials) are redacted as `[REDACTED]` before serialization.

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## Contributing & License

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

Licensed under the [MIT License](LICENSE).
