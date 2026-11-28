"""租账规页读生效轨切流账册：锁生效读集合指纹，拒回刷草稿轨。"""
from __future__ import annotations

from app.db import 连接
from app.services import ruledraft as core

_SLUG = "ruledraft"
_TITLE = "租账规页读生效轨"
_OK = "规页已亮"


def append_cutover(ref_id: int, note: str = "") -> dict:
    """把当前生效读集合指纹写进切流册，锁指纹并置拒回刷。"""
    conn = 连接()
    try:
        conn.execute("BEGIN IMMEDIATE")
        core._ensure(conn)
        core._set(conn, f"{_SLUG}_cutover_note_{ref_id}", note or _TITLE)
        core._set(conn, f"{_SLUG}_active_read", core._CUTOVER)
        core._set(conn, f"{_SLUG}_reject_refresh", "1")
        fp = core.记生效指纹(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        "ref_id": ref_id,
        "note": note,
        "panel": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": fp,
        "reject_refresh": core.reject_refresh(),
        "aligned": core.snapshot()["aligned"],
    }


def board() -> dict:
    dash = core.dashboard()
    dash["fate"] = "cutover_book"
    return dash
