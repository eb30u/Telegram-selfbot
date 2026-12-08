"""Verify Railway/Docker deployment readiness and startup config checks."""
import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import List
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def _load_ketaself_defs(names):
    source = ast.parse((ROOT / "ketaself.py").read_text(encoding="utf-8"))
    defs = [node for node in source.body if getattr(node, "name", None) in names]
    return compile(ast.Module(body=defs, type_ignores=[]), "ketaself.py", "exec")


class DeployReadinessTests(unittest.TestCase):
    def test_dockerfile_installs_runtime_tools_and_sets_env(self):
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("COPY ketaself.py rich_extras.py .", dockerfile)
        for pkg in ("ffmpeg", "curl", "tzdata"):
            self.assertIn(pkg, dockerfile)
        for env_pair in ("DATA_DIR=/data", "PYTHONUNBUFFERED=1", "NO_PROXY=1"):
            self.assertIn(env_pair, dockerfile)

    def test_llm_provider_defaults_and_configured_states(self):
        code = _load_ketaself_defs({"_resolve_llm_provider", "_llm_configured"})
        scope = {}
        exec(code, scope)
        resolve_provider = scope["_resolve_llm_provider"]

        # Railway default: only GEMINI_API_KEYS set, LLM_PROVIDER omitted
        self.assertEqual(resolve_provider("", "", True), "gemini")
        scope.update(LLM_PROVIDER=resolve_provider("", "", True), GEMINI_KEYS=["AIzaTest"], LLM_API_KEY="")
        self.assertTrue(scope["_llm_configured"]())

        # Explicit OpenAI override
        self.assertEqual(resolve_provider("openai", "", False), "openai")
        scope.update(LLM_PROVIDER="openai", GEMINI_KEYS=[], LLM_API_KEY="sk-test")
        self.assertTrue(scope["_llm_configured"]())

        # Legacy base URL without GEMINI_API_KEYS falls back to openai
        self.assertEqual(resolve_provider("", "https://example.invalid/v1", False), "openai")

    def test_validate_startup_config_rejects_missing_and_accepts_valid(self):
        code = _load_ketaself_defs({"_validate_startup_config"})
        with tempfile.TemporaryDirectory() as tmp:
            scope = {
                "os": os,
                "sys": SimpleNamespace(stdin=SimpleNamespace(isatty=lambda: False)),
                "List": List,
                "_RAW_API_ID": "",
                "API_ID": 12345678,
                "API_HASH": "your_api_hash_here",
                "BOT_TOKEN": "your_helper_bot_token_here",
                "SESSION_STRING": "",
                "_TG_SESSION_DIR": Path(tmp),
            }
            exec(code, scope)
            with patch.dict(os.environ, {"RAILWAY_ENVIRONMENT": "production"}, clear=False):
                errors = scope["_validate_startup_config"]()
            self.assertEqual(len(errors), 4)
            self.assertTrue(any("API_ID" in e for e in errors))
            self.assertTrue(any("API_HASH" in e for e in errors))
            self.assertTrue(any("BOT_TOKEN" in e for e in errors))
            self.assertTrue(any("SESSION_STRING" in e for e in errors))

            scope.update(
                _RAW_API_ID="999999",
                API_ID=999999,
                API_HASH="0123456789abcdef",
                BOT_TOKEN="123456:ABC-DEF",
                SESSION_STRING="1BVtsOH...",
            )
            with patch.dict(os.environ, {"RAILWAY_ENVIRONMENT": "production"}, clear=False):
                self.assertEqual(scope["_validate_startup_config"](), [])

    def test_no_stale_owner_references(self):
        for rel in ("ketaself.py", ".env.example"):
            content = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("achhlhzadh9-ctrl", content)


if __name__ == "__main__":
    unittest.main()
