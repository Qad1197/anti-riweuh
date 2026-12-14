# Changelog

All notable changes to this project will be documented in this file.

## [1.0.0] - 2026-12-14

### Added
- Initial release of **Agent Hygiene** (`SKILL.md` + zero-dependency `scripts/scan.py` + `tests/test_scan.py`).
- Multi-agent discovery for Antigravity, Claude Code, and Cursor across Windows, macOS, and Linux.
- Functional MCP domain overlap detection and `npx`/`uvx`/`bunx` slow-start flagging.
- Broken local MCP executable path verification (`broken-path`).
- Content-level near-duplicate `SKILL.md` detection via inverted-index Jaccard similarity (`>= 65%`).
- Malformed frontmatter and oversized (`> 15 KB`) dead-weight skill detection.
- Skill prefix clustering, token estimation, and context budget overflow warning (`> 80` skills).
- Periodic hygiene drift reminder with `--mark-audited` state tracking (`~/.agent-hygiene-state.json`).
- Automatic recursive secret redaction for API keys, tokens, cookies, and bearer headers.
