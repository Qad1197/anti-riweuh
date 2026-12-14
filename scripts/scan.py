#!/usr/bin/env python3
"""Zero-dependency MCP & Skill hygiene scanner for AI coding agents."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

SECRET_KEY_FRAGMENTS = (
    "key",
    "token",
    "secret",
    "password",
    "authorization",
    "cookie",
)

OVERLAP_DOMAINS: Dict[str, Tuple[str, ...]] = {
    "excel": ("excel", "xlsx", "spreadsheet"),
    "context": ("context", "ctx"),
    "cad": ("autocad", "cad", "dxf", "dwg"),
    "blender": ("blender",),
    "browser": ("playwright", "puppeteer", "chrome", "browser", "devtools"),
    "search": ("search", "perplexity", "exa", "tavily", "scrape"),
    "figma": ("figma",),
    "sheets": ("sheets", "gsheets"),
}

STOPWORDS = frozenset(
    {
        "about",
        "after",
        "also",
        "always",
        "before",
        "between",
        "build",
        "code",
        "command",
        "config",
        "create",
        "current",
        "data",
        "default",
        "description",
        "does",
        "each",
        "example",
        "file",
        "files",
        "first",
        "from",
        "have",
        "into",
        "json",
        "line",
        "list",
        "make",
        "more",
        "must",
        "name",
        "need",
        "only",
        "other",
        "output",
        "path",
        "project",
        "read",
        "rule",
        "rules",
        "should",
        "skill",
        "skills",
        "step",
        "steps",
        "such",
        "that",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "tool",
        "tools",
        "user",
        "using",
        "version",
        "when",
        "where",
        "which",
        "while",
        "with",
        "work",
        "workflow",
        "write",
        "your",
    }
)

CONTEXT_BUDGET_SKILL_THRESHOLD = 80
OVERSIZED_SKILL_BYTES = 15000
REMINDER_DAYS_THRESHOLD = 14
REMINDER_SKILL_GROWTH = 10
REMINDER_MCP_GROWTH = 2
WORD_RE = re.compile(r"[a-z0-9]{4,}")


def is_secret_key(key: str) -> bool:
    lowered = key.lower()
    if lowered.endswith("_tokens"):
        return False
    return any(fragment in lowered for fragment in SECRET_KEY_FRAGMENTS)


def redact_secrets(obj: Any) -> Any:
    """Recursively redact sensitive keys and inline bearer/query secrets."""
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            if is_secret_key(str(k)) and isinstance(v, str):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = redact_secrets(v)
        return cleaned
    if isinstance(obj, list):
        return [redact_secrets(item) for item in obj]
    if isinstance(obj, str):
        masked = re.sub(
            r"(?i)(bearer\s+)[A-Za-z0-9._\-]+",
            r"\1[REDACTED]",
            obj,
        )
        masked = re.sub(
            r"(?i)([?&](?:api_?key|token|secret|access_token)=)[^&\s]+",
            r"\1[REDACTED]",
            masked,
        )
        return masked
    return obj


def safe_load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError):
        return None


def classify_startup(server_cfg: Dict[str, Any]) -> str:
    if "url" in server_cfg or "serverUrl" in server_cfg:
        return "remote-url"
    command = str(server_cfg.get("command", "")).lower()
    args = " ".join(str(a).lower() for a in server_cfg.get("args", []) if a is not None)
    combined = f"{command} {args}"
    if "npx" in combined or "uvx" in combined or "bunx" in combined:
        return "npx/uvx (slow-start)"
    return "local-binary"


def check_mcp_health(server_cfg: Dict[str, Any], startup: str) -> str:
    if startup == "remote-url":
        return "remote"
    if "slow-start" in startup:
        return "npx"
    command = str(server_cfg.get("command", "")).strip()
    if "/" in command or "\\" in command:
        return "ok" if Path(command).exists() else "broken-path"
    return "ok"


def detect_domains(name: str, server_cfg: Dict[str, Any]) -> List[str]:
    haystack = " ".join(
        [
            name.lower(),
            str(server_cfg.get("command", "")).lower(),
            " ".join(str(a).lower() for a in server_cfg.get("args", [])),
            str(server_cfg.get("url", "")).lower(),
        ]
    )
    return [
        domain
        for domain, keywords in OVERLAP_DOMAINS.items()
        if any(kw in haystack for kw in keywords)
    ]


def collect_mcp_servers(home_dir: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    candidate_files = [
        ("antigravity-global", home_dir / ".gemini" / "config" / "mcp_config.json"),
        ("antigravity-app", home_dir / ".gemini" / "antigravity" / "mcp_config.json"),
        ("claude-settings", home_dir / ".claude" / "settings.json"),
        ("claude-user", home_dir / ".claude.json"),
        ("cursor", home_dir / ".cursor" / "mcp.json"),
    ]
    servers: List[Dict[str, Any]] = []
    scanned_paths: List[str] = []

    for source_label, path in candidate_files:
        data = safe_load_json(path)
        if not isinstance(data, dict):
            continue
        scanned_paths.append(str(path))
        mcp_map = data.get("mcpServers")
        if not isinstance(mcp_map, dict):
            continue
        for name, raw_cfg in mcp_map.items():
            if not isinstance(raw_cfg, dict):
                continue
            startup = classify_startup(raw_cfg)
            redacted_cfg = redact_secrets(raw_cfg)
            serialized = json.dumps(redacted_cfg, ensure_ascii=False)
            servers.append(
                {
                    "name": name,
                    "source": source_label,
                    "path": str(path),
                    "startup": startup,
                    "health": check_mcp_health(raw_cfg, startup),
                    "domains": detect_domains(name, raw_cfg),
                    "config_bytes": len(serialized.encode("utf-8")),
                    "est_config_tokens": max(1, len(serialized) // 4),
                    "disabled": bool(raw_cfg.get("disabled", False)),
                }
            )
    return servers, scanned_paths


def collect_plugins(home_dir: Path) -> List[Dict[str, Any]]:
    plugins_dir = home_dir / ".gemini" / "config" / "plugins"
    config_data = safe_load_json(home_dir / ".gemini" / "config" / "config.json")
    plugin_states = (
        config_data.get("plugins", {}) if isinstance(config_data, dict) else {}
    )
    plugins: List[Dict[str, Any]] = []

    if not plugins_dir.is_dir():
        return plugins

    for entry in sorted(plugins_dir.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir():
            continue
        state_entry = plugin_states.get(entry.name, {})
        enabled = True
        if isinstance(state_entry, dict) and "enabled" in state_entry:
            enabled = bool(state_entry["enabled"])
        rules_bytes = 0
        agents_md = entry / "rules" / "AGENTS.md"
        if agents_md.is_file():
            rules_bytes = agents_md.stat().st_size
        plugins.append(
            {
                "name": entry.name,
                "enabled": enabled,
                "rules_bytes": rules_bytes,
                "est_rules_tokens": rules_bytes // 4,
            }
        )
    return plugins


def parse_skill_health(text: str, size: int) -> Tuple[bool, bool, Set[str]]:
    """Return (is_malformed, is_oversized, normalized_word_set)."""
    is_malformed = True
    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            frontmatter = parts[1]
            if re.search(r"(?im)^\s*description\s*:\s*\S+", frontmatter):
                is_malformed = False
            body = parts[2]
    is_oversized = size > OVERSIZED_SKILL_BYTES
    snippet = body[:4096].lower()
    words = {w for w in WORD_RE.findall(snippet) if w not in STOPWORDS}
    return is_malformed, is_oversized, words


def find_content_duplicates(
    word_sets: List[Tuple[str, Set[str]]],
    threshold: float = 0.65,
    max_results: int = 20,
) -> List[Dict[str, Any]]:
    """Find skill pairs with high Jaccard similarity using an inverted index."""
    inverted: Dict[str, List[int]] = defaultdict(list)
    for idx, (_name, words) in enumerate(word_sets):
        if len(words) < 8:
            continue
        for word in words:
            inverted[word].append(idx)

    pair_hits: Counter[Tuple[int, int]] = Counter()
    for indices in inverted.values():
        if len(indices) < 2 or len(indices) > 50:
            continue
        for pos_a in range(len(indices)):
            idx_a = indices[pos_a]
            for pos_b in range(pos_a + 1, len(indices)):
                idx_b = indices[pos_b]
                pair_hits[(idx_a, idx_b)] += 1

    duplicates: List[Dict[str, Any]] = []
    for (idx_a, idx_b), shared_rare in pair_hits.items():
        if shared_rare < 2:
            continue
        name_a, words_a = word_sets[idx_a]
        name_b, words_b = word_sets[idx_b]
        union_size = len(words_a | words_b)
        if union_size == 0:
            continue
        similarity = len(words_a & words_b) / union_size
        if similarity >= threshold:
            duplicates.append(
                {
                    "skill_a": name_a,
                    "skill_b": name_b,
                    "similarity": round(similarity, 2),
                }
            )

    duplicates.sort(key=lambda d: d["similarity"], reverse=True)
    return duplicates[:max_results]


def collect_skills(home_dir: Path, top_n: int) -> Dict[str, Any]:
    skill_roots = [
        home_dir / ".agents" / "skills",
        home_dir / ".claude" / "skills",
    ]
    seen_paths = set()
    skills: List[Dict[str, Any]] = []
    malformed_skills: List[str] = []
    oversized_skills: List[Dict[str, Any]] = []
    word_sets: List[Tuple[str, Set[str]]] = []
    prefix_counts: Counter[str] = Counter()
    prefix_bytes: Counter[str] = Counter()

    for root in skill_roots:
        if not root.is_dir():
            continue
        for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if not entry.is_dir():
                continue
            skill_md = entry / "SKILL.md"
            if not skill_md.is_file():
                continue
            resolved = str(skill_md.resolve())
            if resolved in seen_paths:
                continue
            seen_paths.add(resolved)
            size = skill_md.stat().st_size
            try:
                content = skill_md.read_text(encoding="utf-8", errors="replace")
            except OSError:
                content = ""
            is_malformed, is_oversized, words = parse_skill_health(content, size)
            if is_malformed:
                malformed_skills.append(entry.name)
            if is_oversized:
                oversized_skills.append(
                    {"name": entry.name, "bytes": size, "est_tokens": size // 4}
                )
            word_sets.append((entry.name, words))
            skills.append(
                {
                    "name": entry.name,
                    "root": str(root),
                    "bytes": size,
                    "est_tokens": max(1, size // 4),
                }
            )
            prefix = entry.name.split("-", 1)[0] if "-" in entry.name else entry.name
            prefix_counts[prefix] += 1
            prefix_bytes[prefix] += size

    clusters = [
        {
            "prefix": f"{prefix}-*",
            "count": count,
            "total_bytes": prefix_bytes[prefix],
            "est_tokens": prefix_bytes[prefix] // 4,
        }
        for prefix, count in prefix_counts.most_common()
        if count >= 3
    ]

    largest = sorted(skills, key=lambda s: s["bytes"], reverse=True)[:top_n]
    oversized_skills.sort(key=lambda s: s["bytes"], reverse=True)
    content_duplicates = find_content_duplicates(word_sets)
    total_bytes = sum(s["bytes"] for s in skills)

    return {
        "total_skills": len(skills),
        "total_bytes": total_bytes,
        "est_total_tokens": total_bytes // 4,
        "context_budget_warning": len(skills) > CONTEXT_BUDGET_SKILL_THRESHOLD,
        "malformed_skills": malformed_skills,
        "oversized_skills": oversized_skills[:top_n],
        "content_duplicates": content_duplicates,
        "prefix_clusters": clusters,
        "largest_skills": largest,
    }


def detect_overlaps(servers: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    domain_map: Dict[str, List[str]] = defaultdict(list)
    for srv in servers:
        if srv["disabled"]:
            continue
        for domain in srv["domains"]:
            domain_map[domain].append(f"{srv['name']} ({srv['source']})")
    return [
        {"domain": domain, "servers": names}
        for domain, names in sorted(domain_map.items())
        if len(names) > 1
    ]


def evaluate_reminder(
    home_dir: Path,
    skill_count: int,
    mcp_count: int,
    now_ts: float | None = None,
) -> Dict[str, Any]:
    state_path = home_dir / ".agent-hygiene-state.json"
    state = safe_load_json(state_path)
    current_ts = now_ts if now_ts is not None else time.time()

    if not isinstance(state, dict) or "last_audited_ts" not in state:
        return {
            "due": True,
            "reasons": ["never audited before"],
        }

    reasons: List[str] = []
    days_elapsed = (current_ts - float(state.get("last_audited_ts", 0))) / 86400.0
    if days_elapsed >= REMINDER_DAYS_THRESHOLD:
        reasons.append(f"{int(days_elapsed)} days since last audit")

    skill_delta = skill_count - int(state.get("skill_count", 0))
    if skill_delta >= REMINDER_SKILL_GROWTH:
        reasons.append(f"+{skill_delta} new skills since last audit")

    mcp_delta = mcp_count - int(state.get("mcp_count", 0))
    if mcp_delta >= REMINDER_MCP_GROWTH:
        reasons.append(f"+{mcp_delta} new MCP servers since last audit")

    return {"due": bool(reasons), "reasons": reasons}


def save_audit_state(home_dir: Path, skill_count: int, mcp_count: int) -> None:
    state_path = home_dir / ".agent-hygiene-state.json"
    payload = {
        "last_audited_ts": int(time.time()),
        "skill_count": skill_count,
        "mcp_count": mcp_count,
    }
    state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def scan_environment(home_dir: Path, top_n: int = 10) -> Dict[str, Any]:
    servers, scanned_configs = collect_mcp_servers(home_dir)
    plugins = collect_plugins(home_dir)
    skills = collect_skills(home_dir, top_n=top_n)
    overlaps = detect_overlaps(servers)
    slow_mcps = [
        s["name"] for s in servers if not s["disabled"] and "slow-start" in s["startup"]
    ]
    broken_mcps = [s["name"] for s in servers if s["health"] == "broken-path"]
    active_mcp_count = sum(1 for s in servers if not s["disabled"])
    reminder = evaluate_reminder(
        home_dir,
        skill_count=skills["total_skills"],
        mcp_count=active_mcp_count,
    )

    report = {
        "home": str(home_dir),
        "scanned_configs": scanned_configs,
        "reminder": reminder,
        "mcp_servers": servers,
        "plugins": plugins,
        "overlaps": overlaps,
        "slow_start_mcps": slow_mcps,
        "broken_mcps": broken_mcps,
        "skills": skills,
    }
    return redact_secrets(report)


def format_markdown(report: Dict[str, Any]) -> str:
    lines: List[str] = ["# Agent Hygiene Audit Report", ""]
    reminder = report.get("reminder", {})
    if reminder.get("due"):
        reasons = ", ".join(reminder.get("reasons", []))
        lines.append(f"> **Hygiene Reminder:** Audit recommended ({reasons}).")
        lines.append("")

    lines.append(f"- **Scanned Configs:** {len(report['scanned_configs'])}")
    lines.append(f"- **MCP Servers Found:** {len(report['mcp_servers'])}")
    lines.append(f"- **Plugins Found:** {len(report['plugins'])}")
    skills_info = report["skills"]
    lines.append(
        f"- **Installed Skills:** {skills_info['total_skills']} "
        f"(~{skills_info['est_total_tokens']} est. tokens across SKILL.md files)"
    )
    if skills_info["context_budget_warning"]:
        lines.append(
            f"- **WARNING:** Skill count exceeds {CONTEXT_BUDGET_SKILL_THRESHOLD} "
            "(high risk of context budget overflow)."
        )
    if report["broken_mcps"]:
        lines.append(
            f"- **BROKEN MCP PATHS:** {', '.join(report['broken_mcps'])}"
        )
    lines.append("")

    lines.append("## 1. MCP Servers")
    if report["mcp_servers"]:
        lines.append("| Server | Source | Startup | Health | Domains | Status |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for srv in report["mcp_servers"]:
            domains = ", ".join(srv["domains"]) or "-"
            status = "disabled" if srv["disabled"] else "active"
            lines.append(
                f"| `{srv['name']}` | {srv['source']} | {srv['startup']} | "
                f"{srv['health']} | {domains} | {status} |"
            )
    else:
        lines.append("_No MCP servers found._")
    lines.append("")

    lines.append("## 2. Functional Overlaps")
    if report["overlaps"]:
        for item in report["overlaps"]:
            lines.append(f"- **{item['domain']}**: {', '.join(item['servers'])}")
    else:
        lines.append("_No functional MCP overlaps detected._")
    lines.append("")

    lines.append("## 3. Content-Level Duplicate Skills")
    dups = skills_info.get("content_duplicates", [])
    if dups:
        lines.append("| Skill A | Skill B | Similarity |")
        lines.append("| :--- | :--- | ---: |")
        for dup in dups:
            lines.append(
                f"| `{dup['skill_a']}` | `{dup['skill_b']}` | {int(dup['similarity'] * 100)}% |"
            )
    else:
        lines.append("_No near-duplicate skill bodies detected._")
    lines.append("")

    lines.append("## 4. Dead-Weight & Malformed Skills")
    malformed = skills_info.get("malformed_skills", [])
    oversized = skills_info.get("oversized_skills", [])
    if malformed:
        lines.append(
            f"- **Malformed Frontmatter ({len(malformed)}):** "
            + ", ".join(f"`{name}`" for name in malformed[:20])
        )
    if oversized:
        lines.append(
            f"- **Oversized (>15 KB, {len(oversized)} shown):** "
            + ", ".join(
                f"`{item['name']}` (~{item['est_tokens']} tok)"
                for item in oversized
            )
        )
    if not malformed and not oversized:
        lines.append("_No malformed or oversized skills detected._")
    lines.append("")

    lines.append("## 5. Skill Prefix Clusters (>= 3 skills)")
    if skills_info["prefix_clusters"]:
        lines.append("| Cluster | Count | Est. Tokens |")
        lines.append("| :--- | ---: | ---: |")
        for cluster in skills_info["prefix_clusters"]:
            lines.append(
                f"| `{cluster['prefix']}` | {cluster['count']} | ~{cluster['est_tokens']} |"
            )
    else:
        lines.append("_No large skill clusters found._")
    lines.append("")

    lines.append("## 6. Top Largest Skills")
    if skills_info["largest_skills"]:
        lines.append("| Skill | Bytes | Est. Tokens |")
        lines.append("| :--- | ---: | ---: |")
        for sk in skills_info["largest_skills"]:
            lines.append(f"| `{sk['name']}` | {sk['bytes']} | ~{sk['est_tokens']} |")
    else:
        lines.append("_No skills found._")
    lines.append("")

    if report["plugins"]:
        lines.append("## 7. Installed Plugins")
        lines.append("| Plugin | Enabled | Rules Est. Tokens |")
        lines.append("| :--- | :--- | ---: |")
        for pl in report["plugins"]:
            lines.append(
                f"| `{pl['name']}` | {pl['enabled']} | ~{pl['est_rules_tokens']} |"
            )
        lines.append("")

    return "\n".join(lines)


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only MCP & Skill hygiene scanner (zero dependencies)."
    )
    parser.add_argument(
        "--format",
        choices=("md", "json"),
        default="md",
        help="Output format (default: md).",
    )
    parser.add_argument(
        "--home",
        type=Path,
        default=Path.home(),
        help="Override home directory (useful for testing).",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="Number of largest skills to display (default: 10).",
    )
    parser.add_argument(
        "--mark-audited",
        action="store_true",
        help="Record current counts and timestamp to ~/.agent-hygiene-state.json.",
    )
    args = parser.parse_args(argv)

    report = scan_environment(args.home, top_n=args.top)
    if args.mark_audited:
        active_mcps = sum(1 for s in report["mcp_servers"] if not s["disabled"])
        save_audit_state(
            args.home,
            skill_count=report["skills"]["total_skills"],
            mcp_count=active_mcps,
        )

    if args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
