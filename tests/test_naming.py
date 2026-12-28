from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import namer  # noqa: E402


class ValidateTitleTests(unittest.TestCase):
    def test_valid(self):
        for title in [
            "🧩 邮箱验证码｜过期排查",
            "🎨 登录表单｜布局优化",
            "🔎 H3 / H3 Max｜模型对比",
            "🧩 Email verification｜Fix expiry",
        ]:
            self.assertTrue(namer.validate_title(title), title)

    def test_invalid(self):
        for title in [
            "",
            "🧩 邮箱验证码|过期排查",
            "🧩 邮箱验证码｜过期｜排查",
            "🧩 邮箱验证码｜",
            "｜过期排查",
            "🧩  邮箱验证码｜过期排查",
            "🧩 邮箱验证码｜" + "很长的目标" * 20,
            "🧩 邮箱验证码｜过期\n排查",
        ]:
            self.assertFalse(namer.validate_title(title), title)


class ParseResultTests(unittest.TestCase):
    def test_plain(self):
        result = namer.parse_result('{"action":"rename","title":"🧩 登录｜修复","reason":"主线"}')
        self.assertEqual(result["action"], "rename")
        self.assertEqual(result["title"], "🧩 登录｜修复")

    def test_fenced(self):
        text = '```json\n{"action":"keep","title":"","reason":"稳定"}\n```'
        result = namer.parse_result(text)
        self.assertEqual(result["action"], "keep")

    def test_surrounding_text(self):
        text = '好的，结果是 {"action":"rename","title":"🎨 页面｜还原","reason":"迁移"} 完毕'
        result = namer.parse_result(text)
        self.assertEqual(result["title"], "🎨 页面｜还原")

    def test_bad_action(self):
        with self.assertRaises(ValueError):
            namer.parse_result('{"action":"maybe","title":"x","reason":"y"}')

    def test_no_json(self):
        with self.assertRaises(ValueError):
            namer.parse_result("没有 JSON")


class PayloadTests(unittest.TestCase):
    def test_structure(self):
        turns = [{"id": "m1", "text": "修复登录", "created": 0}]
        payload = namer.build_payload(turns, "旧标题", "proj", ["🧩 登录｜修复"], 6)
        self.assertEqual(payload["current_title"], "旧标题")
        self.assertEqual(payload["project_hint"], "proj")
        self.assertEqual(payload["recent_turns"][0]["text"], "修复登录")

    def test_truncates_long_turn(self):
        turns = [{"id": "m1", "text": "x" * 5000, "created": 0}]
        payload = namer.build_payload(turns, "", "", [], 6)
        self.assertEqual(len(payload["recent_turns"][0]["text"]), 1200)


if __name__ == "__main__":
    unittest.main()
