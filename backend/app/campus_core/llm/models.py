"""大模型实例构建。"""

from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel

from ..core import settings, get_logger

logger = get_logger(__name__)


def get_llm(**kwargs) -> BaseChatModel:
    """根据配置构建并返回聊天大模型对象。"""
    settings.require_llm()
    logger.info(f'模型装配完成: {settings.llm_model} - {settings.llm_base_url}')
    return init_chat_model(
        model=settings.llm_model,
        model_provider="openai",
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        temperature=settings.temperature,
        timeout=settings.timeout,
        max_retries=settings.retry_times,
        **kwargs,
    )
