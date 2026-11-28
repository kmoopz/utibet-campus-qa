from dotenv import load_dotenv
import os
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ConfigError

load_dotenv()

def _str(key: str, default: str = '') -> str:
    """读取字符串类型的环境变量值"""
    return os.getenv(key, default).strip()


def _int(key: str, default: int = 0) -> int:
    """读取整数类型的环境变量值"""
    try:
        return int(_str(key, str(default)))
    except ValueError:
        return default


def _float(key: str, default: float = 0.0) -> float:
    """读取浮点数类型的环境变量值"""
    try:
        return float(_str(key, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    # 应用基本信息
    app_name = '西藏大学校园智能问答'
    app_version = 'V2.0.0'
    app_env = _str('APP_ENV', 'development')
    log_level = _str('LOG_LEVEL', 'INFO').upper()

    # 知识库相关配置
    data_dir: Path = field(
        default_factory=lambda: Path(_str(
            'CAMPUS_DATA_DIR',
            str(Path(__file__).resolve().parents[2] / 'data' / 'utibet'),
        ))
    )

    # 检索与重排相关配置
    top_k: int = _int('TOP_K', 20)
    rerank_candidates: int = _int('RERANK_CANDIDATES', 12)
    final_top_n: int = _int('FINAL_TOP_N', 5)
    min_coverage: float = _float('MIN_COVERAGE', 0.2)
    neighbor_expand: int = _int('NEIGHBOR_EXPAND', 1)
    # 业务基准日：为空则使用系统当天日期，便于演示/测试固定时效判断
    business_date: str = _str('BUSINESS_DATE', '')

    # 大模型相关配置
    llm_base_url: str = _str('LLM_BASE_URL', 'https://ws-36gk4zxpo35pkbji.cn-beijing.maas.aliyuncs.com/compatible-mode/v1')
    llm_api_key: str = _str('LLM_API_KEY')
    llm_model: str = _str('LLM_MODEL', 'qwen3.8-max-0902')
    temperature: float = _float('TEMPERATURE', 0.8)
    timeout: int = _int('TIMEOUT', 30000)
    retry_times: int = _int('RETRY_TIMES', 3)

    def require_llm(self) -> None:
        """启动时检查大模型配置是否完整"""
        if not self.llm_api_key:
            raise ConfigError('未配置 LLM_API_KEY，请在 .env 文件中进行配置')


settings = Settings()
