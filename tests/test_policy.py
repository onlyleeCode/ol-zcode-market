from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import policy  # noqa: E402


class AckTests(unittest.TestCase):
    def test_pure_ack(self):
        for text in ["好的", "收到", "谢谢", "继续", "ok", "thanks", "继续吧", "没问题", "嗯嗯"]:
            self.assertTrue(policy.is_pure_ack(text), text)

    def test_not_ack(self):
        for text in [
            "帮我修复登录页的报错",
            "继续写支付回调的单元测试",
            "ok 但是要先改数据库",
            "对比一下 Gemini 和 Claude 的上下文能力",
        ]:
            self.assertFalse(policy.is_pure_ack(text), text)


class SkipTests(unittest.TestCase):
    def session(self, **kwargs):
        base = {
            "id": "s1",
            "title": "🧩 登录｜修复",
            "title_source": "generated",
            "title_message_id": None,
            "parent_id": None,
            "time_archived": None,
            "time_deleted": None,
        }
        base.update(kwargs)
        return base

    def turns(self, texts):
        return [{"id": "m%d" % index, "text": text, "created": 0} for index, text in enumerate(texts)]

    def config(self, **kwargs):
        base = {"enabled": True, "paused": False}
        base.update(kwargs)
        return base

    def test_subagent(self):
        reason = policy.skip_reason(self.session(parent_id="p"), self.turns(["hi"]), self.config(), {}, "")
        self.assertEqual(reason, "subagent")

    def test_archived(self):
        reason = policy.skip_reason(self.session(time_archived=1), self.turns(["hi"]), self.config(), {}, "")
        self.assertEqual(reason, "archived")

    def test_paused(self):
        reason = policy.skip_reason(self.session(), self.turns(["hi"]), self.config(paused=True), {}, "")
        self.assertEqual(reason, "paused")

    def test_locked(self):
        reason = policy.skip_reason(self.session(), self.turns(["hi"]), self.config(), {"s1": {}}, "")
        self.assertEqual(reason, "locked")

    def test_manual_title(self):
        reason = policy.skip_reason(
            self.session(title_source="custom", title="我的标题"),
            self.turns(["hi"]),
            self.config(),
            {},
            "🧩 登录｜修复",
        )
        self.assertEqual(reason, "manual_title")

    def test_our_own_applied_title_is_not_manual(self):
        reason = policy.skip_reason(
            self.session(title_source="custom", title="🧩 登录｜修复"),
            self.turns(["hi"]),
            self.config(),
            {},
            "🧩 登录｜修复",
        )
        self.assertNotEqual(reason, "manual_title")

    def test_same_turn(self):
        reason = policy.skip_reason(
            self.session(title_message_id="m0"), self.turns(["hi"]), self.config(), {}, ""
        )
        self.assertEqual(reason, "same_turn")

    def test_pure_ack(self):
        reason = policy.skip_reason(self.session(), self.turns(["好的"]), self.config(), {}, "")
        self.assertEqual(reason, "pure_ack")

    def test_proceed(self):
        reason = policy.skip_reason(
            self.session(), self.turns(["帮我修复登录页的报错"]), self.config(), {}, ""
        )
        self.assertEqual(reason, "")


if __name__ == "__main__":
    unittest.main()
