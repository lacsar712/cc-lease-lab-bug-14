from __future__ import annotations

from app.db import 连接
from app.services import 校验

# 读轨分册：
#  - 生效轨（齐边轨）：租账规 表中的非「草稿」键。规页、续约、互证、详情共用此读集合。
#  - 丢边轨（草稿影子）：只进只读归档（租约元 表的 ruledraft_archive_*），
#    任何生效读面都不得把它当成生效值；规页也不回显。
_草稿前缀 = "草稿"


def _是草稿(键) -> bool:
    return str(键).startswith(_草稿前缀)


def _读规行(conn) -> dict:
    rows = conn.execute("SELECT 键,值 FROM 租账规").fetchall()
    return {r["键"]: r["值"] for r in rows}


def 生效读集(conn=None) -> dict:
    """生效轨整表读集合：唯一被规页/续约/互证/详情引用的一侧。"""
    自开 = conn is None
    conn = conn or 连接()
    try:
        return {k: v for k, v in _读规行(conn).items() if not _是草稿(k)}
    finally:
        if 自开:
            conn.close()


def 草稿读集(conn=None) -> dict:
    """丢边轨：草稿影子，只读；仅供只读归档面使用。"""
    自开 = conn is None
    conn = conn or 连接()
    try:
        return {k: v for k, v in _读规行(conn).items() if _是草稿(k)}
    finally:
        if 自开:
            conn.close()


def 租账规() -> dict:
    """所有在用读面（续约 / 申领 / 回收 / 概览）只读生效轨。"""
    return 生效读集()


def 规页() -> dict:
    """规页只读生效轨，绝不把草稿影子回显成生效值。"""
    d = 生效读集()
    d["徽章"] = "已发布"
    return d


def 写规于事务(conn, body: dict) -> None:
    """在调用方已开的 IMMEDIATE 写事务内落规：生效键写生效轨，草稿键归档，指纹同事务重算。"""
    from app.services import ruledraft as _轨

    生效体 = {k: v for k, v in body.items() if not _是草稿(k) and k != "徽章"}
    草稿体 = {k: v for k, v in body.items() if _是草稿(k)}
    for k, v in 生效体.items():
        键 = 校验.非空("键", k)
        值 = 校验.非空("值", v)
        conn.execute(
            "INSERT INTO 租账规(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
            (键, 值),
        )
    _轨.归档草稿(conn, 草稿体)
    # 指纹在同一写事务内由最新生效集算出并落册，落库即对齐。
    _轨.记生效指纹(conn)


def 改租账规(body: dict) -> dict:
    """规页保存：生效键写生效轨；草稿键（丢边轨）转只读归档，不混入生效读集合。

    写事务整段 IMMEDIATE：先取写锁再读-改-写，避免并发写者的
    “读后升级为写”死锁与指纹 TOCTOU（读到旧集却记新写）。
    """
    conn = 连接()
    try:
        conn.execute("BEGIN IMMEDIATE")
        写规于事务(conn, body)
        conn.commit()
        return 租账规()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def 概览() -> dict:
    conn = 连接()
    try:
        def c(sql, *a):
            return conn.execute(sql, a).fetchone()[0]

        return {
            "资源池数": c("SELECT COUNT(*) FROM 资源池"),
            "启用池": c("SELECT COUNT(*) FROM 资源池 WHERE 启用=1"),
            "租约总数": c("SELECT COUNT(*) FROM 租约"),
            "待生效": c("SELECT COUNT(*) FROM 租约 WHERE 状态='待生效'"),
            "生效中": c("SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约')"),
            "已回收": c("SELECT COUNT(*) FROM 租约 WHERE 状态='已回收'"),
            "心跳条数": c("SELECT COUNT(*) FROM 心跳"),
            "回收匣待处置": c("SELECT COUNT(*) FROM 回收匣 WHERE 状态='待回收'"),
            "互证报告数": c("SELECT COUNT(*) FROM 互证报告"),
            "租账规": 租账规(),
        }
    finally:
        conn.close()


def 仓情() -> dict:
    from app.services import ruledraft as _ruledraft
    _snap = _ruledraft.dashboard()
    return {
        "主链": "资源池 → 申领租约 → 心跳续约 → 到期回收匣 → 租账互证对齐池占用",
        "领域": "应用开发全栈 · 资源租约台",
        "技术": "FastAPI + 多页原生 JS · 左侧栏冷灰琥珀",
        "ruledraft_board": _snap,
        "ruledraft_chip": _snap.get("panel_chip", "规页已亮"),
        "ruledraft_truth": _snap.get("truth", "读生效轨"),
        "ruledraft_aligned": bool(_snap.get("aligned")),
        "ruledraft_title": "租账规页读生效轨",
    }


def 资源池列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 资源池 ORDER BY 池键").fetchall()]
    finally:
        conn.close()


def 租约列表(状态: str | None = None) -> list:
    conn = 连接()
    try:
        if 状态:
            rows = conn.execute(
                "SELECT * FROM 租约 WHERE 状态=? ORDER BY 更新时 DESC", (状态,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM 租约 ORDER BY 更新时 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 租约一条(租约号: str) -> dict | None:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 租约 WHERE 租约号=?", (租约号,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def 心跳列表(租约号: str | None = None) -> list:
    conn = 连接()
    try:
        if 租约号:
            rows = conn.execute(
                "SELECT * FROM 心跳 WHERE 租约号=? ORDER BY 时刻 DESC", (租约号,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM 心跳 ORDER BY 时刻 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 回收列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 回收匣 ORDER BY 入匣时 DESC").fetchall()]
    finally:
        conn.close()


def 互证列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 互证报告 ORDER BY 报告号 DESC").fetchall()]
    finally:
        conn.close()


def 留痕列表() -> list:
    conn = 连接()
    try:
        return [
            dict(r)
            for r in conn.execute("SELECT * FROM 操作留痕 ORDER BY 编号 DESC LIMIT 80").fetchall()
        ]
    finally:
        conn.close()