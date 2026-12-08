"""Exercise Rich HTML commands without starting Telegram clients."""
import ast
import html
import importlib.util
import logging
import re
import sys
import time
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rich_extras import PACKS, PackEmoji, emoji_slots, replace_rich_emoji


class RichFormattingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        names = {
            "esc", "web_link", "answer_markup", "normalize_reply_cmd",
            "classify_reply_cmd", "text_to_rich", "handle_reply_rich",
            "zeroself_v3_commands", "_outgoing_commands_impl", "show_rich_packs",
            "resolve_rich_emoji", "load_rich_pack", "send_answer_card", "input_rich_html",
            "_ascii_digits",
        }
        source = ast.parse((ROOT / "ketaself.py").read_text(encoding="utf-8"))
        constants = {
            "SUMMARIZE_COMMANDS", "FACTCHECK_COMMANDS", "RICH_COMMANDS",
            "RICH_PACK_CACHE", "RICH_DEMO", "_DIGIT_TRANSLATION",
        }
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
            "PACKS": PACKS, "PackEmoji": PackEmoji, "emoji_slots": emoji_slots,
            "replace_rich_emoji": replace_rich_emoji, "logger": logging.getLogger("rich-test"),
            "RPCError": RuntimeError,
        }
        exec(compile(ast.Module(body=defs, type_ignores=[]), "ketaself.py", "exec"), self.scope)
        self.send_answer_card = self.scope["send_answer_card"]
        self.scope["send_answer_card"] = self.card
        self.load_pack = AsyncMock(return_value=(PackEmoji(5368324170671202286, "👍", True),))
        self.real_load_pack = self.scope["load_rich_pack"]
        self.scope["load_rich_pack"] = self.load_pack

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

    async def test_premium_tokens_are_rendered_outside_code_only(self):
        markup, fallback = await self.run_command(".rich ایموجی :iran:1: و کد " + chr(96) + ":iran:1:" + chr(96))
        self.assertIn('<tg-emoji emoji-id="5368324170671202286">👍</tg-emoji>', markup)
        self.assertIn("<code>:iran:1:</code>", markup)
        self.assertIn("👍", fallback)
        self.assertIn(":iran:1:", fallback)
        self.assertNotIn("tg-emoji", self.card.await_args.kwargs["unicode_html"])
        self.load_pack.assert_awaited_once_with("iran")

    async def test_native_example_has_disclosure_quote_divider_and_code(self):
        markup, _ = await self.run_command(".richdemo")
        for tag in ("<details><summary>", "<blockquote>", "<hr>", "<pre><code>", "<table>"):
            self.assertIn(tag, markup)
        self.assertIn('<input type="checkbox" checked>', markup)
        self.assertIn('<input type="checkbox">', markup)

    async def test_catalog_links_and_preview_tokens(self):
        catalog, _ = await self.run_command(".richpacks")
        for slug, _, _ in PACKS.values():
            self.assertIn(f"https://t.me/addemoji/{slug}", catalog)
        self.load_pack.assert_not_awaited()
        preview, _ = await self.run_command(".richpacks iran")
        self.assertIn("<code>:iran:1:</code>", preview)
        self.assertIn("آزاد", preview)

    async def test_send_one_pack_emoji(self):
        markup, fallback = await self.run_command(".richemoji iran 1")
        self.assertIn('emoji-id="5368324170671202286"', markup)
        self.assertEqual(fallback, "👍")

    async def test_persian_digits_in_richpacks_and_richemoji(self):
        preview, _ = await self.run_command(".richpacks iran ۱")
        self.assertIn("<code>:iran:1:</code>", preview)
        markup, fallback = await self.run_command(".richemoji iran ۱")
        self.assertIn('emoji-id="5368324170671202286"', markup)
        self.assertEqual(fallback, "👍")

    @unittest.skipUnless(importlib.util.find_spec("telethon"), "requires the pinned Telethon client")
    async def test_pack_lookup_uses_telegram_attributes_and_caches(self):
        from telethon import functions, types
        attr = types.DocumentAttributeCustomEmoji(
            alt="👍", stickerset=types.InputStickerSetShortName("Emojiran"), free=True,
        )
        client = AsyncMock(return_value=SimpleNamespace(
            set=SimpleNamespace(emojis=True),
            documents=[SimpleNamespace(id=42, attributes=[attr])],
        ))
        self.scope.update(user_client=client, functions=functions, types=types)
        self.assertEqual(await self.real_load_pack("iran"), (PackEmoji(42, "👍", True),))
        self.assertEqual(await self.real_load_pack("iran"), (PackEmoji(42, "👍", True),))
        client.assert_awaited_once()
        self.assertEqual(client.await_args.args[0].stickerset.short_name, "Emojiran")

    @unittest.skipUnless(importlib.util.find_spec("telethon"), "requires the pinned Telethon client")
    async def test_premium_rejection_retries_native_unicode_without_inline(self):
        from telethon import functions, types
        from telethon.errors import BadRequestError, RPCError

        calls = []
        random_ids = []
        async def rpc(request):
            bytes(request)  # check the pinned client's real TL serialization
            self.assertTrue(request.rich_message.rtl)
            self.assertEqual(request.reply_to.reply_to_msg_id, 42)
            calls.append(request.rich_message.html)
            random_ids.append(request.random_id)
            if len(calls) == 1:
                raise BadRequestError(request, "PREMIUM_ACCOUNT_REQUIRED")

        event = SimpleNamespace(
            get_input_chat=AsyncMock(return_value=types.InputPeerSelf()),
            reply_to_msg_id=42, delete=AsyncMock(),
        )
        self.scope.update(user_client=rpc, functions=functions, types=types, RPCError=RPCError)
        premium = '<p><tg-emoji emoji-id="5368324170671202286">👍</tg-emoji></p>'
        await self.send_answer_card(event, "ایموجی", premium, "👍", direct=True, unicode_html="<p>👍</p>")
        self.assertEqual(calls, [premium, "<p>👍</p>"])
        self.assertEqual(len(set(random_ids)), 2)
        event.delete.assert_awaited_once()

    @unittest.skipUnless(importlib.util.find_spec("telethon"), "requires the pinned Telethon client")
    async def test_direct_forbidden_falls_back_to_inline_or_plain(self):
        from telethon import functions, types
        from telethon.errors import ForbiddenError, RPCError

        class FakeClient:
            def __init__(self):
                self.direct_calls = 0
                self.inline_query = AsyncMock(return_value=[])

            async def __call__(self, request):
                self.direct_calls += 1
                raise ForbiddenError(request, "USER_BOT_REQUIRED")

        client = FakeClient()
        event = SimpleNamespace(
            chat_id=123,
            get_input_chat=AsyncMock(return_value=types.InputPeerSelf()),
            reply_to_msg_id=None, delete=AsyncMock(), edit=AsyncMock(),
        )
        self.scope.update(
            user_client=client, functions=functions, types=types, RPCError=RPCError,
            uuid=uuid, INLINE_RICH_CACHE={}, BOT_USERNAME="helper_bot",
        )
        await self.send_answer_card(event, "عنوان", "<p>متن</p>", "fallback text", direct=True)
        self.assertEqual(client.direct_calls, 1)
        client.inline_query.assert_awaited_once()
        event.edit.assert_awaited_once_with("fallback text", parse_mode=None, link_preview=False)
        event.delete.assert_not_awaited()

    @unittest.skipUnless(importlib.util.find_spec("telethon"), "requires the pinned Telethon client")
    async def test_unknown_transport_outcome_is_not_retried(self):
        from telethon import functions, types
        from telethon.errors import RPCError
        client = AsyncMock(side_effect=TimeoutError())
        event = SimpleNamespace(
            get_input_chat=AsyncMock(return_value=types.InputPeerSelf()),
            reply_to_msg_id=None, delete=AsyncMock(),
        )
        self.scope.update(user_client=client, functions=functions, types=types, RPCError=RPCError)
        with self.assertRaises(TimeoutError):
            await self.send_answer_card(event, "ایموجی", "<p>ایموجی</p>", "👍",
                                        direct=True, unicode_html="<p>👍</p>")
        client.assert_awaited_once()
        event.delete.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
