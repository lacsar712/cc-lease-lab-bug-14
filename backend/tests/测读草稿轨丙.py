"""失败测丙：改草稿与续约并打互盖 —— 争用失败测，这支也红。

两路同时动：
- 路一：规页保存（改租账规）写生效轨。
- 路二：续约（发心跳）读生效轨的「默认租期分钟」。

要求：
1. 两路互不覆盖对方的键（草稿影子 ≠ 生效键）。
2. 续约读到的必须是本会话已提交的生效值，不能是半截/被草稿盖回的旧值。
3. 两路并发落库后，生效轨仍对齐，且草稿影子留在只读归档。
"""
from __future__ import annotations

import threading

import _轨夹具 as 夹具


def test_改规与续约并发互盖():
    with 夹具.隔离库():
        from app.services import 说明

        说明.改租账规({"默认租期分钟": "48"})

        结果: dict[str, object] = {}
        起跑 = threading.Barrier(2)

        def 路一_改规():
            起跑.wait()
            for _ in range(20):
                说明.改租账规({"默认租期分钟": "48"})
            结果["改规"] = 夹具.读生效().get("默认租期分钟")

        def 路二_续约():
            起跑.wait()
            记录 = []
            for _ in range(20):
                回报 = 夹具.发一次心跳()
                记录.append(夹具.到期分钟数(回报))
            结果["续约"] = 记录

        甲 = threading.Thread(target=路一_改规)
        乙 = threading.Thread(target=路二_续约)
        甲.start()
        乙.start()
        甲.join(timeout=30)
        乙.join(timeout=30)

        assert 结果.get("改规") == "48", 结果.get("改规")
        续约记录 = 结果.get("续约") or []
        assert len(续约记录) == 20, 续约记录
        # 48 // 4 = 12 分钟；每次续约都应按 48 走，不得被草稿/旧值盖回成 30(120//4)
        for 剩余 in 续约记录:
            assert 10 <= 剩余 <= 14, f"并发下续约走了旧规: 剩余≈{剩余:.1f}分"

        # 生效轨仍齐，无草稿串入
        生效 = 夹具.读生效()
        assert 生效.get("默认租期分钟") == "48", 生效
        assert not any(str(k).startswith("草稿") for k in 生效), 生效


def test_两路写不静默成功互盖():
    """改规与写草稿互不覆盖：各自落到各自读集合。"""
    with 夹具.隔离库():
        from app.services import 说明

        说明.改租账规({"默认租期分钟": "50"})
        夹具.写草稿("草稿默认租期分钟", "70")

        生效 = 夹具.读生效()
        页 = 夹具.读规页()
        assert 生效.get("默认租期分钟") == "50", 生效
        assert 页.get("默认租期分钟") == "50", 页
        assert "草稿默认租期分钟" not in 页, 页

        from app.services import ruledraft as 规

        档键 = {r["键"] for r in 规.archive_rows()}
        assert "草稿默认租期分钟" in 档键, 档键
