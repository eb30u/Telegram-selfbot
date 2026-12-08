"""Exercise Rich HTML commands without starting Telegram clients."""
import ast
import html
import re
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from urllib.parse import urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]


class RichFormattingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        names = {
            "esc", "web_link", "answer_markup", "normalize_reply_cmd",
            "classify_reply_cmd", "text_to_rich", "handle_reply_rich",
            "zeroself_v3_commands", "_outgoing_commands_impl",
        }
        source = ast.parse((ROOT / "ketaself.py").read_text(encoding="utf-8"))
        constants = {"SUMMARIZE_COMMANDS", "FACTCHECK_COMMANDS", "RICH_COMMANDS"}
        defs = [node for node in source.body if getattr(node, "name", None) in names or (
            isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id in constants for target in node.targets
            )
        )]
        self.card = AsyncMock()
        self.model = AsyncMock(return_value="<h3>قالب مدل</h3>")
        self.scope = {
            "re": re, "html": html, "time": time, "Any": Any,
            "urlsplit": urlsplit, "ElementTree": ElementTree,
            "db": SimpleNamespace(data={"prefix": ".", "backup": {}}),
            "ZHTML": object(), "AI_EMOJI_MAP": {},
            "_llm_configured": lambda: True, "llm_answer": self.model,
            "replace_plain_emojis_with_premium": lambda value: value,
            "send_answer_card": self.card,
        }
        exec(compile(ast.Module(body=defs, type_ignores=[]), "ketaself.py", "exec"), self.scope)

    async def run_command(self, raw, reply=None):
        event = SimpleNamespace(
            raw_text=raw, is_reply=reply is not None,
            get_reply_message=AsyncMock(return_value=SimpleNamespace(text=reply)),
            edit=AsyncMock(),
        )
        await self.scope["_outgoing_commands_impl"](event)
        return self.card.await_args.args[2:]

    async def test_readme_example_sends_heading_and_table_without_model(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        sample = re.search(r"```text\n(\.rich .+?)\n```", readme, re.S).group(1)
        markup, fallback = await self.run_command(sample)
        self.assertIn("<h3>برنامهٔ امروز</h3>", markup)
        self.assertIn("<table>", markup)
        self.assertIn("<th>وضعیت</th>", markup)
        self.assertIn("<td>انجام شد</td>", markup)
        self.assertEqual(fallback, sample.split(maxsplit=1)[1])
        self.model.assert_not_awaited()

    async def test_reply_alias_preserves_literal_pipe_and_formats_list(self):
        original = "نسخه A | B & C\n## مراحل\n۱. بررسی\n۲. تست"
        markup, fallback = await self.run_command(".ریچ", reply=original)
        self.assertIn("<p>نسخه A | B &amp; C</p>", markup)
        self.assertIn("<h3>مراحل</h3>", markup)
        self.assertIn("<ol><li>بررسی</li><li>تست</li></ol>", markup)
        self.assertEqual(fallback, original)
        self.model.assert_not_awaited()

    async def test_ai_rich_still_opts_in_to_model(self):
        original = "متن آزمایشی"
        markup, fallback = await self.run_command(".ai rich", reply=original)
        self.model.assert_awaited_once()
        self.assertEqual(self.model.await_args.kwargs["user_prompt_override"], original)
        self.assertEqual(markup, "<h3>قالب مدل</h3>")
        self.assertEqual(fallback, original)

    async def test_table_does_not_consume_ragged_row(self):
        original = "| عنوان | مقدار |\n| اول | ۱ |\n| یادداشت | ۲ | سه |"
        markup, _ = await self.run_command(".rich " + original)
        self.assertIn("<td>۱</td></tr>\n</table>", markup)
        self.assertIn("<p>| یادداشت | ۲ | سه |</p>", markup)


if __name__ == "__main__":
    unittest.main()
