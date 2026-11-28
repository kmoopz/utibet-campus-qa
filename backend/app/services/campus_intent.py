"""Campus intent taxonomy, suggested questions and follow-up prompts."""

from __future__ import annotations

INTENT_LABELS: dict[str, str] = {
    "registration": "迎新报到",
    "leave": "请假考勤",
    "status": "学籍管理",
    "scholarship": "奖助评优",
    "library": "图书馆",
    "card": "一卡通",
    "logistics": "后勤服务",
    "policy": "制度与版本",
    "small_talk": "问候",
    "feedback": "反馈建议",
    "other": "其他咨询",
}

INTENT_OPTIONS = [{"intent": key, "label": value} for key, value in INTENT_LABELS.items()]

SUGGESTED_QUESTIONS = [
    {"question": "请假超过3天需要谁审批？", "intent": "leave"},
    {"question": "研究生可以借几本书？借多久？", "intent": "library"},
    {"question": "本科生奖学金一等奖多少钱？", "intent": "scholarship"},
    {"question": "新校区2026级本科新生报到要带哪些材料？", "intent": "registration"},
    {"question": "一卡通丢了怎么补办？", "intent": "card"},
    {"question": "新校区宿舍可以自己装路由器吗？", "intent": "logistics"},
]

FOLLOWUPS: dict[str, list[str]] = {
    "registration": ["报到时间是什么时候？", "可以提前报到吗？", "学费怎么缴纳？"],
    "leave": ["病假需要什么证明？", "请假超过7天怎么办？", "续假怎么申请？"],
    "status": ["休学需要什么条件？", "复学怎么办理？", "学籍异动找哪个部门？"],
    "scholarship": ["奖学金申请条件是什么？", "什么时候发放？", "有补考还能申请吗？"],
    "library": ["本科生能借几本？", "逾期会怎样？", "座位怎么预约？"],
    "card": ["补卡要多少钱？", "挂失后怎么恢复？", "老校区去哪里补卡？"],
    "logistics": ["宿舍网络怎么开通？", "食堂开放时间？", "可以自己装路由器吗？"],
    "policy": ["这条规定还有效吗？", "不同版本以哪个为准？", "去哪里看原文？"],
    "small_talk": ["报到需要带什么？", "怎么申请奖学金？", "图书馆几点开门？"],
    "feedback": ["可以转人工吗？", "怎么联系业务部门？"],
    "other": ["可以补充具体校区吗？", "应该咨询哪个部门？"],
}

CATEGORY_TO_INTENT = {
    "迎新": "registration",
    "学籍": "status",
    "奖助": "scholarship",
    "后勤": "logistics",
    "图书馆": "library",
}


def intent_for_category(category: str | None, question: str = "") -> tuple[str, str]:
    text = question or ""
    if any(word in text for word in ("请假", "考勤", "续假", "病假")):
        key = "leave"
    elif any(word in text for word in ("一卡通", "饭卡", "补卡", "挂失")):
        key = "card"
    elif any(word in text for word in ("图书馆", "借书", "借几本", "借阅", "还书", "续借", "逾期", "自习")):
        key = "library"
    elif any(word in text for word in ("冲突", "版本", "失效", "草稿", "权限")):
        key = "policy"
    elif any(word in text for word in ("你好", "谢谢", "在吗")):
        key = "small_talk"
    else:
        key = CATEGORY_TO_INTENT.get(category or "", "other")
    return key, INTENT_LABELS[key]


def followups_for(intent: str) -> list[str]:
    return list(FOLLOWUPS.get(intent, FOLLOWUPS["other"]))[:3]


def needs_human(state: str, has_evidence: bool) -> bool:
    return state != "sufficient" or not has_evidence
