"""Selectable LLM profiles for the campus agent.

Profiles never expose API keys.  A request may choose any available profile;
the model id and temperature are persisted with each answer for later analysis.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from langchain_openai import ChatOpenAI

from ..config import Settings


@dataclass(frozen=True)
class ModelProfile:
    id: str
    label: str
    provider: str  # openai | mock
    base_url: str
    model: str
    api_key: str
    description: str
    default_temperature: float = 0.2

    @property
    def available(self) -> bool:
        if self.provider == "mock":
            return True
        return bool(self.base_url and self.model and self.api_key)

    def public(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "provider": self.provider,
            "model": self.model,
            "description": self.description,
            "default_temperature": self.default_temperature,
            "available": self.available,
        }


class ModelRegistry:
    def __init__(self, settings: Settings):
        self.settings = settings
        profiles: list[ModelProfile] = []
        profiles.append(
            ModelProfile(
                id="mock",
                label="本地演示（检索模板）",
                provider="mock",
                base_url="",
                model="mock-campus-v1",
                api_key="",
                description="不调用外部模型，用检索片段拼装答案，适合无 Key/离线演示。",
                default_temperature=0.1,
            )
        )
        if settings.llm_provider != "mock" and settings.llm_api_key and settings.llm_base_url and settings.llm_model:
            profiles.append(
                ModelProfile(
                    id="qwen",
                    label=f"{settings.llm_model}（DashScope）",
                    provider="openai",
                    base_url=settings.llm_base_url,
                    model=settings.llm_model,
                    api_key=settings.llm_api_key,
                    description="OpenAI 兼容接口，支持流式与温度控制。",
                    default_temperature=0.2,
                )
            )
        for extra in self._extra_profiles():
            if any(item.id == extra.id for item in profiles):
                continue
            profiles.append(extra)
        self.profiles = profiles
        available = [item for item in profiles if item.available]
        real = [item for item in available if item.provider != "mock"]
        self.default_id = (real[0].id if real else (available[0].id if available else "mock"))

    def _extra_profiles(self) -> list[ModelProfile]:
        raw = os.getenv("LLM_EXTRA_MODELS", "").strip()
        if not raw:
            return []
        try:
            records = json.loads(raw)
        except json.JSONDecodeError:
            return []
        profiles: list[ModelProfile] = []
        for record in records if isinstance(records, list) else []:
            if not isinstance(record, dict):
                continue
            api_key = str(record.get("api_key", ""))
            if not api_key and record.get("api_key_env"):
                api_key = os.getenv(str(record["api_key_env"]), "")
            profile = ModelProfile(
                id=str(record.get("id") or record.get("model") or "extra"),
                label=str(record.get("label") or record.get("model") or "自定义模型"),
                provider=str(record.get("provider") or "openai"),
                base_url=str(record.get("base_url") or ""),
                model=str(record.get("model") or ""),
                api_key=api_key,
                description=str(record.get("description") or "OpenAI 兼容模型"),
                default_temperature=float(record.get("default_temperature", 0.2)),
            )
            if profile.model:
                profiles.append(profile)
        return profiles

    def get(self, model_id: str | None) -> ModelProfile:
        if model_id:
            for profile in self.profiles:
                if profile.id == model_id and profile.available:
                    return profile
        for profile in self.profiles:
            if profile.id == self.default_id:
                return profile
        return self.profiles[0]

    def public(self) -> dict:
        return {
            "default": self.default_id,
            "models": [profile.public() for profile in self.profiles],
            "temperature": {
                "min": 0.0,
                "max": 1.5,
                "default": 0.2,
                "guidance": [
                    {"range": "0.0–0.3", "label": "稳定严谨", "use": "制度条款、金额、时限等事实问答"},
                    {"range": "0.4–0.7", "label": "平衡", "use": "需要归纳多个条款的咨询"},
                    {"range": "0.8–1.5", "label": "发散", "use": "头脑风暴、改写表达（不建议用于政策引用）"},
                ],
            },
        }

    def build_llm(self, profile: ModelProfile, temperature: float) -> ChatOpenAI | None:
        if profile.provider == "mock":
            return None
        return ChatOpenAI(
            model=profile.model,
            base_url=profile.base_url,
            api_key=profile.api_key,
            temperature=float(temperature),
            timeout=self.settings.llm_timeout_seconds,
            max_retries=1,
        )
