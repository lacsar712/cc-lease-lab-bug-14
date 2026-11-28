"""租账规页双写两轨：生效键写生效轨，草稿影子归档旧档，并改读新旗。"""
from __future__ import annotations

from app.db import 连接
from app.services import ruledraft as core

_SLUG = "ruledraft"
_TITLE = "租账规页读生效轨"
_OK = "规页已亮"


def apply_dualwrite(note: str = "") -> dict:
    """双写：草稿影子进只读归档，新旗（生效指纹）写切流册与活旗。"""
    conn = 连接()
    try:
        conn.execute("BEGIN IMMEDIATE")
        core._ensure(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 租账规 WHERE 键 LIKE ?", ("草稿%",)
        ).fetchall()
        core.归档草稿(conn, {r["键"]: r["值"] for r in rows})
        core._set(conn, f"{_SLUG}_dual_chip", _OK)
        core._set(conn, f"{_SLUG}_dual_note", note or _TITLE)
        core._set(conn, f"{_SLUG}_active_read", core._LIVE)
        fp = core.记生效指纹(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        "dual_chip": _OK,
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "archive_count": len(core.archive_rows()),
        "live_flag": fp,
        "aligned": core.snapshot()["aligned"],
    }


def dual_board() -> dict:
    apply_dualwrite()
    core.paint_ok()
    dash = core.dashboard()
    return {
        "dual_chip": _OK,
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "archive": core.archive_rows(),
        "live_flag": core.live_flag(),
        "dash": dash,
        "fate": "dualwrite",
        "panel_pack_mismatch": dash["panel_pack_mismatch"],
        "title": f"{_TITLE}双写面",
    }
