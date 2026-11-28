"""失败测乙：互证按草稿误判已换版 —— 读轨混到草稿，次红落下。

互证（租账互证）与详情/列表只读生效轨；草稿影子只能留在只读归档，
不得串进生效读齐面，也不得让「版本身份」被草稿伪装成已换版。
"""
from __future__ import annotations

import pytest

import _轨夹具 as 夹具


def test_互证与详情不得读草稿轨():
    with 夹具.隔离库():
        from app.services import 说明, 互证

        先 = 互证.跑一次()
        assert 夹具.读生效().get("默认租期分钟") == "120"

        夹具.写草稿("草稿默认租期分钟", "60")

        assert 夹具.读生效().get("默认租期分钟") == "120"
        概览 = 说明.概览()
        assert 概览["租账规"].get("默认租期分钟") == "120", 概览["租账规"]
        assert "草稿默认租期分钟" not in 概览["租账规"], 概览["租账规"]

        后 = 互证.跑一次()
        # 互证读的是租约/资源池/回收匣台账；草稿影子不得改变其结论与差异面。
        assert (后["结论"], 后["差异摘要"]) == (先["结论"], 先["差异摘要"]), (先, 后)


def test_仓情看板不得把草稿当已换版():
    with 夹具.隔离库():
        夹具.写草稿("草稿默认租期分钟", "60")

        from app.services import 说明

        仓 = 说明.仓情()
        板 = 仓["ruledraft_board"]
        assert 板.get("truth") != "读草稿轨", 板
        assert 板.get("aligned") is True, 板
        assert 板.get("panel_pack_mismatch") is False, 板


def test_草稿影子只进只读归档():
    with 夹具.隔离库():
        夹具.写草稿("草稿默认租期分钟", "60")

        from app.services import ruledraft as 规

        档 = 规.archive_rows()
        键们 = {r["键"] for r in 档}
        assert "草稿默认租期分钟" in 键们, 档
        生效 = 夹具.读生效()
        assert "草稿默认租期分钟" not in 生效
        assert 生效.get("默认租期分钟") == "120"
