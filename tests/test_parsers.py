"""公告解析与份额匹配的回归测试。

跑法：
    python -m unittest discover -s tests -v
或双击 run_tests.bat

修改 sources.py 里的正则/匹配逻辑后，先跑这里；失败的用例说明解析被改坏了。
夹具来自真实公告（tools/make_fixtures.py 生成），不是手写样例。
"""
import io
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "qdii"))
sys.path.insert(0, os.path.join(ROOT, ".pylib"))

import sources  # noqa: E402
import config  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures")


def load(name):
    with io.open(os.path.join(FIXTURES, name + ".txt"), encoding="utf-8") as fh:
        return fh.read()


class TestShareClass(unittest.TestCase):
    def test_common_names(self):
        cases = {
            "南方纳斯达克100指数发起(QDII)I": "I",
            "大成纳斯达克100ETF联接(QDII)A": "A",
            "易方达纳斯达克100ETF联接(QDII-LOF)C(人民币)": "C",
            "广发纳指100ETF联接(QDII)人民币F": "F",
            "建信纳斯达克100指数(QDII)A美元现汇": "A",
            "建信纳斯达克100指数(QDII)D人民币": "D",
            "天弘纳斯达克100指数发起(QDII)D": "D",
        }
        for name, expect in cases.items():
            with self.subTest(name=name):
                self.assertEqual(sources.share_class(name), expect)

    def test_unknown(self):
        self.assertIsNone(sources.share_class(None))
        self.assertIsNone(sources.share_class("某某基金"))


class TestExtractLimits(unittest.TestCase):
    """真实公告夹具。期望值 = 业务确认过的口径（代销 / 直销，单位元）。"""

    CASES = {
        # 南方按份额分别发公告：A/C 10 元，I 类 200 元
        "nanfang_a": (10.0, 10.0),
        "nanfang_i": (200.0, 200.0),
        # 大成：一笔公告同时写 代销 10 / 直销 100，且 PDF 折行把“直销”和“100元”拆开
        "dacheng_a": (10.0, 100.0),
        # 建信：写的是“累计高于 10 元”，另有直销 50 元
        "jianxin_a": (10.0, 50.0),
        # 万家：代销渠道 5 元、直销渠道“限制仍为 100 元”——“仍为”曾漏解析成 None
        "wanjia_a": (5.0, 100.0),
        # 华泰柏瑞：金额在表格里（单位：人民币元）5
        "huatai_a": (5.0, 5.0),
        "changxin": (500.0, 500.0),
    }

    def test_fixtures(self):
        for tag, (agency, direct) in self.CASES.items():
            with self.subTest(fixture=tag):
                got = sources.extract_limits(load(tag))
                self.assertEqual(got.get("agency", (None,))[0], agency,
                                 f"{tag} 代销限额不符")
                self.assertEqual(got.get("direct", (None,))[0], direct,
                                 f"{tag} 直销限额不符")

    def test_amount_and_sentence(self):
        got = sources.extract_limits(load("dacheng_a"))
        self.assertEqual(got.get("amount"), 10.0)
        self.assertTrue(got.get("sentence"))


class TestExtractForms(unittest.TestCase):
    """各种措辞/排版形态的合成用例，覆盖历史上的踩坑点。"""

    def check(self, text, agency=None, direct=None, amount=None):
        got = sources.extract_limits(text)
        if agency is not None:
            self.assertEqual(got.get("agency", (None,))[0], agency, text)
        if direct is not None:
            self.assertEqual(got.get("direct", (None,))[0], direct, text)
        if amount is not None:
            self.assertEqual(got.get("amount"), amount, text)

    def test_bu_chaoguo(self):
        self.check("单日单个基金账户累计申购金额应不超过10元人民币。", agency=10, direct=10)

    def test_gaoyu(self):
        self.check("投资者单日累计高于10元的申购，本公司有权拒绝。", agency=10, direct=10)

    def test_table_form(self):
        self.check("限制申购金额（单位：人民币元）5", agency=5, direct=5)

    def test_wan_unit(self):
        self.check("单日累计申购金额不得超过5万元。", agency=50000, direct=50000)

    def test_channel_split(self):
        text = ("投资人通过本公司直销渠道申购，单日累计金额应不超过100元人民币；"
                "通过各代销机构申购，单日累计金额应不超过10元人民币。")
        self.check(text, agency=10, direct=100)

    def test_wrapped_lines(self):
        # PDF 折行：直销 与 金额 被拆到两行，应先合并再匹配
        text = "投资人通过本公司直销渠道（含官网、APP）申购本基金\nA类份额单日累计金额应不超过100元人民币。"
        self.check(text, direct=100)

    def test_no_match(self):
        self.assertEqual(sources.extract_limits("本基金恢复办理大额申购业务。"), {})

    def test_multi_fund_table_scoped_by_code_and_channel(self):
        text = (
            "1017641 摩根标普500指数(QDII)人民币A代销机构：限额1 元"
            "直销机构：暂停申购"
            "019305 摩根标普500指数(QDII)人民币C 暂停申购"
        )
        got_a = sources.extract_limits(text, code="017641")
        self.assertEqual(got_a.get("agency", (None,))[0], 1.0)
        self.assertIsNone(got_a.get("direct", (None,))[0])
        self.assertEqual(sources.extract_limits(text, code="019305"), {})

    def test_share_class_specific_clauses(self):
        text = ("投资人申购本基金A类人民币份额单日累计金额应不超过100元人民币，"
                "申购本基金C类人民币份额单日累计金额应不超过100元人民币，"
                "申购本基金E类人民币份额单日累计金额应不超过2000元人民币。")
        self.assertEqual(
            sources.extract_limits(text, name="某基金E")["amount"], 2000.0)
        self.assertEqual(
            sources.extract_limits(text, name="某基金C")["amount"], 100.0)
        only_i = "投资人申购本基金I类份额单日累计金额应不超过100元人民币。"
        self.assertEqual(sources.extract_limits(only_i, name="某基金C"), {})

    def test_all_channels_phrase(self):
        text = ("本基金A类份额和C类份额全渠道（本公司直销和代销渠道）"
                "单日累计申购金额限制调整为5元。")
        got = sources.extract_limits(text, name="某基金C")
        self.assertEqual(got.get("agency", (None,))[0], 5.0)
        self.assertEqual(got.get("direct", (None,))[0], 5.0)


class TestIsLimitAnnouncement(unittest.TestCase):
    """限额公告的筛选：休市临时公告（同时暂停申购和赎回）不是限额公告。"""

    def test_real_limit_titles(self):
        for title in (
            "关于大成纳斯达克100ETF联接（QDII）调整大额申购（含定期定额申购）的公告",
            "长信标普100等权重指数（QDII）暂停大额申购（含定期定额投资）业务的公告",
            "关于限制某基金申购金额的公告",
        ):
            with self.subTest(title=title):
                self.assertTrue(sources.is_limit_announcement(title))

    def test_holiday_suspension_is_not_limit(self):
        title = ("长信美国标准普尔100等权重指数增强型证券投资基金"
                 "暂停申购、赎回、定期定额投资等业务的公告")
        self.assertFalse(sources.is_limit_announcement(title))

    def test_unrelated(self):
        self.assertFalse(sources.is_limit_announcement("关于恢复大额申购业务的公告"))
        self.assertFalse(sources.is_limit_announcement("关于基金经理变更的公告"))


class TestPickAnnouncement(unittest.TestCase):
    def ann(self, title, iid="1"):
        return {"instanceid": iid, "title": title}

    def test_prefers_matching_class(self):
        anns = [self.ann("关于调整某基金I类份额申购金额限制的公告", "i"),
                self.ann("关于调整某基金申购金额限制的公告", "g")]
        self.assertEqual(sources.pick_announcement(
            anns, "南方纳斯达克100指数发起(QDII)I")["instanceid"], "i")

    def test_falls_back_to_generic(self):
        anns = [self.ann("关于调整某基金I类份额申购金额限制的公告", "i"),
                self.ann("关于调整某基金申购金额限制的公告", "g")]
        self.assertEqual(sources.pick_announcement(
            anns, "南方纳斯达克100指数发起(QDII)A")["instanceid"], "g")

    def test_returns_none_when_only_other_class(self):
        # 只有 I 类公告、问的是 A 类时要返回 None，
        # 否则会把 I 类的 200 元套到 A 类上（南方踩过的坑）
        anns = [self.ann("关于调整某基金I类份额申购金额限制的公告", "i")]
        self.assertIsNone(sources.pick_announcement(anns, "某基金A"))

    def test_newer_generic_beats_older_class_specific(self):
        # 天弘 D 类：2025 年有单独的 D 类公告，但 2026-09 的通用公告更新
        anns = [
            {"instanceid": "old-d",
             "title": "关于调整某基金D类基金份额大额申购业务的公告",
             "date": "2025-03-11"},
            {"instanceid": "new-g",
             "title": "关于恢复申购及限制大额申购业务的公告",
             "date": "2026-09-01"},
        ]
        got = sources.pick_announcement(anns, "某基金(QDII-FOF)D")
        self.assertEqual(got["instanceid"], "new-g")

    def test_newer_class_specific_beats_older_generic(self):
        anns = [
            {"instanceid": "old-g",
             "title": "关于调整某基金申购金额限制的公告",
             "date": "2026-01-01"},
            {"instanceid": "new-i",
             "title": "关于调整某基金I类份额申购金额限制的公告",
             "date": "2026-02-01"},
        ]
        got = sources.pick_announcement(anns, "某基金I")
        self.assertEqual(got["instanceid"], "new-i")

    def test_combined_class_title_is_not_generic(self):
        # 博时 E 类：“A、C两类份额暂停申购”不适用于 E 类
        anns = [
            {"instanceid": "ac", "title": "某基金A、C两类份额暂停申购业务公告"},
            {"instanceid": "e", "title": "某基金E类份额暂停申购业务公告"},
        ]
        self.assertEqual(
            sources.pick_announcement(anns, "博时标普500ETF联接E(人民币)")["instanceid"],
            "e")
        self.assertEqual(sources.share_class("博时标普500ETF联接E(人民币)"), "E")
        self.assertIsNone(sources.pick_announcement(anns[:1], "某基金E"))


class TestFetchLimitFallback(unittest.TestCase):
    def test_falls_back_only_when_source_fails(self):
        calls = []

        def primary(code, name):
            calls.append("primary")
            return sources._limit_payload("primary", False, reason="HTTPError: 405")

        def backup(code, name):
            calls.append("backup")
            return sources._limit_payload("backup", True, True, None, amount=5.0)

        from unittest.mock import patch
        with patch.dict(sources.LIMIT_PROVIDERS,
                        {"primary": primary, "backup": backup}, clear=True):
            got = sources.fetch_limit("000834", "某基金A",
                                      source_order=["primary", "backup"])
        self.assertTrue(got["ok"])
        self.assertTrue(got["found"])
        self.assertEqual(got["source"], "backup")
        self.assertEqual(got["amount"], 5.0)
        self.assertEqual(calls, ["primary", "backup"])
        self.assertIn("HTTPError: 405", got.get("fallback_from", ""))

    def test_no_fallback_when_source_succeeds_without_amount(self):
        calls = []

        def primary(code, name):
            calls.append("primary")
            return sources._limit_payload("primary", True, False, "未找到申购限制公告")

        def backup(code, name):
            calls.append("backup")
            return sources._limit_payload("backup", True, True, None, amount=99.0)

        from unittest.mock import patch
        with patch.dict(sources.LIMIT_PROVIDERS,
                        {"primary": primary, "backup": backup}, clear=True):
            got = sources.fetch_limit("000834", "某基金A",
                                      source_order=["primary", "backup"])
        self.assertTrue(got["ok"])
        self.assertFalse(got["found"])
        self.assertEqual(got["source"], "primary")
        self.assertEqual(calls, ["primary"])

    def test_all_sources_fail_is_ok_false(self):
        def broken(code, name):
            return sources._limit_payload("broken", False, reason="超时")

        from unittest.mock import patch
        with patch.dict(sources.LIMIT_PROVIDERS, {"broken": broken}, clear=True):
            got = sources.fetch_limit("000834", "某基金A",
                                      source_order=["broken", "missing"])
        self.assertFalse(got["ok"])
        self.assertFalse(got["found"])
        self.assertIn("超时", got["reason"])
        self.assertIn("未知数据源", got["reason"])


class TestLimitSourceConfig(unittest.TestCase):
    def test_env_overrides_file_and_normalizes(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {"LIMIT_SOURCES": " EID, Eastmoney "}):
            self.assertEqual(config.load_limit_sources(), ["eid", "eastmoney"])

    def test_default_order(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LIMIT_SOURCES", None)
            with patch.object(config, "_load_sources_env",
                              return_value="eastmoney,eid"):
                self.assertEqual(config.load_limit_sources(),
                                 ["eastmoney", "eid"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
