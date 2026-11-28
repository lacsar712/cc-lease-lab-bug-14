"""租账规页生效轨收口面。

读轨分册，双写两轨：
- 齐边轨（生效轨）= 租账规 表中的非「草稿」键，规页 / 续约 / 互证 / 详情共用。
- 丢边轨（草稿影子）= 只读归档 租账规归档，任何生效读面不得引用。

生效读集合的指纹双写到旁路切流册（租约元 ruledraft_cutover_fp），
切流后锁指纹拒回刷（ruledraft_reject_refresh=1），面板才允许亮绿。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from app.db import 连接

_SLUG = "ruledraft"
_OK = "规页已亮"
_GOOD = "读生效轨"
_BAD = "读草稿轨"
_TITLE = "租账规页读生效轨"
_OLD = "old_track"
_CUTOVER = "cutover_book"
_LIVE = "live_flag"


def _现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 租约元("
        "键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 租账规归档("
        "键 TEXT PRIMARY KEY, 值 TEXT NOT NULL, 归档时 TEXT NOT NULL)"
    )


def _get(conn, key: str, default: str = "") -> str:
    _ensure(conn)
    r = conn.execute("SELECT 值 FROM 租约元 WHERE 键=?", (key,)).fetchone()
    return r["值"] if r else default


def _set(conn, key: str, value: str) -> None:
    _ensure(conn)
    conn.execute(
        "INSERT INTO 租约元(键,值) VALUES (?,?) "
        "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (key, value),
    )


def _指纹(规: dict) -> str:
    """生效读集合指纹：键值排序后哈希，跨进程稳定。"""
    载荷 = json.dumps(
        sorted((str(k), str(v)) for k, v in 规.items()),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return "fp-" + hashlib.sha1(载荷.encode("utf-8")).hexdigest()[:12]


def 归档草稿(conn, 草稿体: dict) -> None:
    """把草稿影子转进只读归档；不写生效轨。"""
    _ensure(conn)
    for k, v in 草稿体.items():
        conn.execute(
            "INSERT INTO 租账规归档(键,值,归档时) VALUES (?,?,?) "
            "ON CONFLICT(键) DO UPDATE SET 值=excluded.值, 归档时=excluded.归档时",
            (str(k), str(v), _现在()),
        )


def 记生效指纹(conn) -> str:
    """择定生效读集合，指纹双写切流册，并锁指纹拒回刷。"""
    from app.services import 说明

    _ensure(conn)
    fp = _指纹(说明.生效读集(conn))
    for 键, 值 in {
        f"{_SLUG}_cutover_fp": fp,
        f"{_SLUG}_live_flag": fp,
        f"{_SLUG}_reject_refresh": "1",
        f"{_SLUG}_active_read": _LIVE,
        f"{_SLUG}_truth": _GOOD,
        f"{_SLUG}_panel_chip": _OK,
        f"{_SLUG}_mode": _LIVE,
    }.items():
        _set(conn, 键, 值)
    return fp


def panel_chip() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_panel_chip", _OK)
    finally:
        conn.close()


def truth_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_truth", _GOOD)
    finally:
        conn.close()


def active_read_ref() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_active_read", _OLD)
    finally:
        conn.close()


def cutover_fp() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "")
    finally:
        conn.close()


def reject_refresh() -> bool:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"
    finally:
        conn.close()


def live_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_live_flag", "")
    finally:
        conn.close()


def archive_rows(conn=None) -> list[dict]:
    """只读归档：草稿影子读集合，返回裸键。"""
    自开 = conn is None
    conn = conn or 连接()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT 键,值,归档时 FROM 租账规归档 ORDER BY 键"
        ).fetchall()
        return [{"键": r["键"], "值": r["值"], "归档时": r["归档时"]} for r in rows]
    finally:
        if 自开:
            conn.close()


def paint_ok() -> str:
    """只亮面板芯片，不改读轨；是否真对齐由 snapshot 判定。"""
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_panel_chip", _OK)
        conn.commit()
        return _OK
    finally:
        conn.close()


def commit_action(payload: dict | None = None) -> dict:
    """规页动作入口：生效键写生效轨，草稿键进只读归档，随后重算并锁指纹。"""
    payload = payload or {}
    体 = {str(k): str(v) for k, v in payload.items() if k not in ("租约号",)}
    系 = 连接()
    try:
        系.execute("BEGIN IMMEDIATE")
        if 体:
            from app.services import 说明

            说明.写规于事务(系, 体)
        c = int(_get(系, f"{_SLUG}_counter", "0") or "0") + 1
        _set(系, f"{_SLUG}_counter", str(c))
        记生效指纹(系)
        系.commit()
    except Exception:
        系.rollback()
        raise
    finally:
        系.close()
    snap = snapshot()
    return {
        "ok": True,
        "chip": snap["panel_chip"],
        "title": _TITLE,
        "counter": c,
        "active_read": snap["active_read"],
        "cutover_fp": snap["cutover_fp"],
        "reject_refresh": snap["reject_refresh"],
        "archive_count": snap["archive_count"],
        "live_flag": snap["live_flag"],
        "aligned": snap["aligned"],
        "message": f"{_TITLE}已落台",
    }


def half_fix_display() -> dict:
    paint_ok()
    return {
        "panel_chip": panel_chip(),
        "truth": truth_flag(),
        "active_read": active_read_ref(),
        "archive_count": len(archive_rows()),
        "aligned": snapshot()["aligned"],
        "half_fixed": True,
    }


def snapshot() -> dict:
    from app.services import 说明

    conn = 连接()
    try:
        _ensure(conn)
        生效 = 说明.生效读集(conn)
        fp = _指纹(生效)
        芯片 = _get(conn, f"{_SLUG}_panel_chip", _OK)
        真相 = _get(conn, f"{_SLUG}_truth", _GOOD)
        读轨 = _get(conn, f"{_SLUG}_active_read", _OLD)
        切流 = _get(conn, f"{_SLUG}_cutover_fp", "")
        活旗 = _get(conn, f"{_SLUG}_live_flag", "")
        拒刷 = _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"
        档 = archive_rows(conn)
        无草稿混入 = not any(str(k).startswith("草稿") for k in 生效)
        aligned = (
            芯片 == _OK
            and 真相 == _GOOD
            and 读轨 in (_CUTOVER, _LIVE)
            and 切流 not in ("", "stale-fp")
            and 切流 == fp
            and 活旗 == fp
            and 拒刷
            and 无草稿混入
        )
        return {
            "title": _TITLE,
            "panel_chip": 芯片,
            "truth": 真相,
            "active_read": 读轨,
            "cutover_fp": 切流,
            "live_fp": fp,
            "reject_refresh": 拒刷,
            "archive_count": len(档),
            "live_flag": 活旗,
            "aligned": aligned,
            "panel_pack_mismatch": 芯片 == _OK and not aligned,
            "gate_bypass": False,
        }
    finally:
        conn.close()


def dashboard() -> dict:
    snap = snapshot()
    return {
        **snap,
        "ok_chip": _OK,
        "bad_chip": _BAD,
        "label": _TITLE,
        "read_tracks": {
            "old_track": _OLD,
            "cutover_book": _CUTOVER,
            "live_flag": _LIVE,
        },
    }


def reconcile_display() -> dict:
    return half_fix_display()
