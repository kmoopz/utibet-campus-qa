from dataclasses import dataclass, field
from enum import Enum
import datetime
from datetime import date
from typing import ClassVar

from pydantic import BaseModel, Field

class Role(str, Enum):
    """用户角色"""
    STUDENT = '师生用户'
    ADMIN = '平台管理员'
    EDITOR = '部门编辑'
    AUDITOR = '业务审核人'
    OPS = '运维人员'

    @property
    def is_management(self):
        """是否为管理角色"""
        return self in (self.ADMIN, self.EDITOR, self.AUDITOR, self.OPS)


class AnswerState(str, Enum):
    """回答状态"""
    SUFFICIENT = '依据充分'
    CONDITION_MISSING = '条件不足'
    CONFLICT = '依据冲突'
    NO_EVIDENCE = '未检索到依据'

    @property
    def code(self):
        """状态码，主要是给程序用"""
        return _STATE_CODE[self]


_STATE_CODE = {
    AnswerState.SUFFICIENT: 'sufficient',
    AnswerState.CONDITION_MISSING: 'condition_missing',
    AnswerState.CONFLICT: 'conflict',
    AnswerState.NO_EVIDENCE: 'no_evidence',
}


class SourceType(str, Enum):
    """文件类型"""
    DOCUMENT = '知识库文件'
    FAQ = '日常问答'


class SourceState(str, Enum):
    """知识库文件或FAQ状态"""
    DRAFT = '草稿'
    PUBLISHED = '已发布'
    PENDING = '待审核'
    RECHECK = '待复核'
    OFFLINE = '已下线'
    INVALID = '已失效'


# 受众权限族：同一族内的不同表述（如"本科生"与"本科新生"）视为同一类受众，
# 避免用户身份标签与文档受众标签写法不同就把本应可见的文档过滤掉。
_AUDIENCE_FAMILY = {
    '本科生': 'undergraduate',
    '本科': 'undergraduate',
    '本科新生': 'undergraduate',
    '研究生': 'graduate',
    '研究生新生': 'graduate',
    '教职工': 'faculty',
    '教师': 'faculty',
}


def _audience_family(value: str) -> str:
    """把受众标签归一到权限族，未知标签保持原样。"""
    return _AUDIENCE_FAMILY.get(value, value)


class _VersionBase(BaseModel):
    """知识库文件与日常问答资源的基类。"""
    version: str = 'V1.0'
    category: str = ''
    dept: str = ''
    scope_campus: list[str] = field(default_factory=lambda: ['全校'])
    scope_audience: list[str] = field(default_factory=lambda: ['全校'])
    status: SourceState = SourceState.PUBLISHED
    effective_from: str = '2025-09-01'
    effective_to: str | None = None
    allowed_roles: list[Role] = field(default_factory=lambda: [Role.STUDENT])

    def is_active(self, today: date | None = None):
        """是否处于有效状态"""
        if today is None:
            today = datetime.date.today()
        start = datetime.date.fromisoformat(self.effective_from)
        end = datetime.date.fromisoformat(self.effective_to) if self.effective_to else None
        return (
            self.status == SourceState.PUBLISHED
            and start <= today
            and (end is None or today <= end)
        )

    def is_allowed_role(self, role: Role):
        """是否允许指定的角色访问；平台管理员/运维用于受控排障，可查看全部。"""
        if role in (Role.ADMIN, Role.OPS):
            return True
        return role in self.allowed_roles

    def is_allowed_campus(self, campus: str):
        """是否允许指定的校区访问；'全校'或空值表示不限定校区。"""
        if not campus or campus == '全校':
            return True
        return '全校' in self.scope_campus or campus in self.scope_campus

    def is_allowed_audience(self, audience: str):
        """是否允许指定的受众访问；'全体'或空值表示不限定受众。

        同一权限族内的表述（本科生/本科新生、研究生/研究生新生）互相兼容，
        但跨族仍严格拒绝，避免越权。
        """
        if not audience or audience == '全体' or '全体' in self.scope_audience:
            return True
        family = _audience_family(audience)
        return any(
            scoped == audience or _audience_family(scoped) == family
            for scoped in self.scope_audience
        )

    def covers_year(self, year: int | str | None) -> bool:
        """目标年度是否在有效区间内；年份无法解析时不限制。"""
        if year is None or year == "":
            return True
        try:
            parsed = int(year)
        except (TypeError, ValueError):
            return True
        start = datetime.date.fromisoformat(self.effective_from)
        end = datetime.date.fromisoformat(self.effective_to) if self.effective_to else None
        return start.year <= parsed <= (end.year if end else 9999)


class DocumentVersion(_VersionBase):
    """知识库文档的版本条目"""
    source_type: ClassVar[SourceType] = SourceType.DOCUMENT
    version_id: str
    doc_id: str
    name: str
    doc_no: str
    official_url: str | None
    site_name: str | None
    link_checked_at: str | None
    source_file: str

    @property
    def source_id(self):
        return self.version_id


class FAQVersion(_VersionBase):
    """FAQ 问答条目"""
    source_type: ClassVar[SourceType] = SourceType.FAQ
    faq_id: str
    standard_question: str
    similar_questions: list[str]
    answer: str
    evidence_ref: str | None
    dept_verified_at: str

    @property
    def source_id(self):
        return self.faq_id


class Chunk(_VersionBase):
    """知识点"""
    chunk_id: str
    source_type: SourceType
    source_id: str
    doc_no: str
    article: str
    seq: int
    text: str
    official_url: str
    site_name: str
    name: str = ""
    link_checked_at: str | None = None
    dept_verified_at: str | None = None
    evidence_ref: str | None = None


class Scope(BaseModel):
    """从问题中提取的查询条件范围"""
    campus: list[str] = Field(None, description='校区范围: 新校区/老校区')
    audience: list[str] = Field(None, description='受众范围: 本科新生/本科生/研究生/全体')
    year: list[str] = Field(None, description='4位年份')
    category: list[str] = Field(None, description='知识库分类: 学籍/奖助/报到/后勤')
    topic: str = Field('', description='去掉条件后的问题主题，主要用于进行检索')

    def missing(self, required: list[str]) -> list[str]:
        """缺少哪些条件"""
        return [k for k in required if getattr(self, k) is None]


@dataclass(frozen=True)
class Answer:
    """一次问答的返回结果。"""

    question: str
    answer: str
    thread_id: str
    state: AnswerState | None = None
    evidence_ids: list[str] = field(default_factory=list)
    elapsed_ms: float = 0.0
    understanding: dict = field(default_factory=dict)
    sources: list[dict] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    conflict: str = ""
    missing: list[str] = field(default_factory=list)
        