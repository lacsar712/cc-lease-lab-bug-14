"""租账规读轨测试夹具：为每个用例铺一张独立的租约台库。

被测面：
- 生效轨（齐边轨）= 租账规 表中的非草稿键，规页 / 续约 / 互证 / 详情的唯一读集合。
- 丢边轨（草稿影子）= 只读归档，任何读取面不得把它当成生效值。
"""
from __future__ import annotations

import contextlib
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@contextlib.contextmanager
def 隔离库():
    """把 app.db 的库路径指向临时目录，播完种后交出控制权。"""
    import app.db as db
    from app import seed

    临时 = Path(tempfile.mkdtemp(prefix="lease-rule-track-"))
    旧目录, 旧库 = db.数据目录, db.库路径
    db.数据目录 = 临时
    db.库路径 = 临时 / "租约台.db"
    try:
        seed.初始化库()
        yield db
    finally:
        db.数据目录 = 旧目录
        db.库路径 = 旧库


def 读生效() -> dict:
    from app.services import 说明

    return 说明.租账规()


def 读规页() -> dict:
    from app.services import 说明

    return 说明.规页()


def 写草稿(key: str, value: str) -> dict:
    """走真实保存入口写一条草稿影子（键带草稿前缀）。"""
    from app.services import 说明

    return 说明.改租账规({key: value})


def 发一次心跳(租约号: str = "ls-active-01") -> dict:
    from app.services import 续约

    return 续约.发心跳({"租约号": 租约号})


def 到期分钟数(回报: dict) -> float:
    到期 = 回报.get("新到期时刻")
    assert 到期, f"心跳未返回新到期时刻: {回报}"
    dt = datetime.fromisoformat(str(到期).replace("Z", "+00:00"))
    return (dt - datetime.now(timezone.utc)).total_seconds() / 60.0


def 申领一条(租约号: str = "ls-rule-probe", 分钟: int = 60) -> dict:
    from app.services import 租约

    return 租约.申领(
        {
            "池键": "pool-compute",
            "租户": "rule-probe",
            "租期分钟": 分钟,
            "立即生效": True,
            "租约号": 租约号,
        }
    )
