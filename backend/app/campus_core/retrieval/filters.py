"""可见性过滤：有效性、权限、校区、受众、年份五项条件全部满足才可见。"""

from datetime import date

from ..domain.models import Chunk, Role


def is_visible(
    chunk: Chunk,
    role: Role,
    campus: str,
    audience: str,
    today: date | None = None,
    year: int | str | None = None,
) -> bool:
    """判断文档块对指定用户是否可见。

    五个条件需同时满足：处于有效状态、角色被允许、校区匹配、受众群体匹配、
    目标年份落在版本的生效区间内。任一条件不满足即不可见。
    """
    return (
        chunk.is_active(today)
        and chunk.is_allowed_role(role)
        and chunk.is_allowed_campus(campus)
        and chunk.is_allowed_audience(audience)
        and chunk.covers_year(year)
    )


def filter_chunks(
    chunks: list[Chunk],
    role: Role,
    campus: str,
    audience: str,
    today: date | None = None,
    year: int | str | None = None,
) -> list[Chunk]:
    """批量过滤出可见的文档块，保留原有顺序。"""
    return [
        chunk for chunk in chunks
        if is_visible(chunk, role, campus, audience, today, year)
    ]
