"""租账规页读草稿轨读轨审计。"""
from __future__ import annotations

from app.services import ruledraft as core
from app.services import ruledraft_cutover as cutover
from app.services import ruledraft_dualwrite as dual


def audit_summary() -> dict:
    return {
        "title": "租账规页读草稿轨审计",
        "core": core.dashboard(),
        "cutover": cutover.board(),
        "dualwrite": dual.dual_board(),
        "half": core.half_fix_display(),
    }
