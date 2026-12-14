"""Unit tests for scripts/scan.py (zero external dependencies)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import scan  # noqa: E402


class TestAgentHygieneScanner(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.home = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_mcp_discovery_overlap_npx_and_broken_path(self) -> None:
        existing_exe = self.home / "spreadsheet-local-mcp.exe"
        existing_exe.write_text("stub", encoding="utf-8")
        missing_exe = self.home / "does-not-exist" / "missing-mcp.exe"

        cfg_dir = self.home / ".gemini" / "antigravity"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "mcp_config.json").write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "spreadsheet-local-mcp": {
                            "command": str(existing_exe),
                            "args": ["stdio"],
                        },
                        "spreadsheet-npx-mcp": {
                            "command": "cmd",
                            "args": ["/c", "npx", "--yes", "@example/spreadsheet-mcp"],
                        },
                        "broken-local-mcp": {
                            "command": str(missing_exe),
                            "args": [],
                        },
                    }
                }
            ),
            encoding="utf-8",
        )

        report = scan.scan_environment(self.home)
        self.assertEqual(len(report["mcp_servers"]), 3)
        self.assertIn("spreadsheet-npx-mcp", report["slow_start_mcps"])
        self.assertIn("broken-local-mcp", report["broken_mcps"])
        self.assertNotIn("spreadsheet-local-mcp", report["broken_mcps"])
        overlap_domains = [o["domain"] for o in report["overlaps"]]
        self.assertIn("excel", overlap_domains)

    def test_skill_clustering_malformed_oversized_and_content_duplicates(self) -> None:
        skills_dir = self.home / ".agents" / "skills"
        for idx in range(4):
            d = skills_dir / f"blender-tool-{idx}"
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(
                f"---\nname: blender-tool-{idx}\ndescription: Render scene {idx}\n---\n"
                + f"# Unique section {idx} camera lighting shader mesh {idx}\n" * 10,
                encoding="utf-8",
            )

        # Malformed skill (missing frontmatter)
        malformed_dir = skills_dir / "broken-skill"
        malformed_dir.mkdir(parents=True)
        (malformed_dir / "SKILL.md").write_text("Just plain text without frontmatter", encoding="utf-8")

        # Oversized skill (>15 KB)
        oversized_dir = skills_dir / "huge-skill"
        oversized_dir.mkdir(parents=True)
        (oversized_dir / "SKILL.md").write_text(
            "---\nname: huge-skill\ndescription: Huge manual\n---\n" + ("word " * 4000),
            encoding="utf-8",
        )

        # Two differently named skills with near-identical body content
        shared_body = (
            "Analyze architectural floorplans export DXF layers check structural beams "
            "validate concrete column schedules inspect plumbing elevation drawings "
            "generate quantity takeoff spreadsheet automatically."
        )
        for folder_name in ("alpha-reviewer", "omega-inspector"):
            dup_dir = skills_dir / folder_name
            dup_dir.mkdir(parents=True)
            (dup_dir / "SKILL.md").write_text(
                f"---\nname: {folder_name}\ndescription: {folder_name}\n---\n{shared_body}\n",
                encoding="utf-8",
            )

        report = scan.scan_environment(self.home)
        skills = report["skills"]
        self.assertEqual(skills["total_skills"], 8)
        self.assertGreater(skills["est_total_tokens"], 0)
        clusters = {c["prefix"]: c["count"] for c in skills["prefix_clusters"]}
        self.assertEqual(clusters.get("blender-*"), 4)
        self.assertIn("broken-skill", skills["malformed_skills"])
        oversized_names = [s["name"] for s in skills["oversized_skills"]]
        self.assertIn("huge-skill", oversized_names)
        dup_pairs = {
            tuple(sorted((d["skill_a"], d["skill_b"])))
            for d in skills["content_duplicates"]
        }
        self.assertIn(("alpha-reviewer", "omega-inspector"), dup_pairs)

    def test_hygiene_reminder_triggers_on_skill_growth(self) -> None:
        skills_dir = self.home / ".agents" / "skills"
        skills_dir.mkdir(parents=True)
        scan.save_audit_state(self.home, skill_count=1, mcp_count=0)

        for idx in range(12):
            d = skills_dir / f"sample-skill-{idx}"
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(
                f"---\nname: sample-skill-{idx}\ndescription: Sample {idx}\n---\n",
                encoding="utf-8",
            )

        report = scan.scan_environment(self.home)
        self.assertTrue(report["reminder"]["due"])
        self.assertTrue(
            any("new skills" in reason for reason in report["reminder"]["reasons"])
        )

    def test_secret_redaction_in_json_and_markdown(self) -> None:
        raw_secret = "SUPER_SECRET_API_KEY_987654321"
        cfg_dir = self.home / ".gemini" / "config"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "mcp_config.json").write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "remote-scraper": {
                            "url": f"https://example.com/mcp?api_key={raw_secret}",
                            "headers": {"x-api-key": raw_secret},
                        }
                    }
                }
            ),
            encoding="utf-8",
        )

        redacted = scan.redact_secrets({"headers": {"x-api-key": raw_secret}})
        self.assertEqual(redacted["headers"]["x-api-key"], "[REDACTED]")

        report = scan.scan_environment(self.home)
        json_out = json.dumps(report)
        md_out = scan.format_markdown(report)
        self.assertNotIn(raw_secret, json_out)
        self.assertNotIn(raw_secret, md_out)


if __name__ == "__main__":
    unittest.main()
