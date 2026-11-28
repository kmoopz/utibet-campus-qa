"""模型层：聊天模型、提示词与调用链。"""

from .chains import QAChains
from .models import get_llm

__all__ = ["get_llm", "QAChains"]
