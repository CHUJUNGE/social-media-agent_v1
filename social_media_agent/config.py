from __future__ import annotations

import os
import json
from typing import Any
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass(frozen=True)
class Settings:
    model_api_key: str
    model_base_url: str
    model_name: str
    openai_api_key: str
    openai_image_base_url: str
    openai_image_model: str
    image_output_dir: Path
    feishu_app_id: str
    feishu_app_secret: str
    feishu_base_app_token: str
    runs_dir: Path
    log_level: str = "INFO"
    feishu_api_base_url: str = "https://open.feishu.cn/open-apis"
    model_timeout_seconds: float = 180.0

    @classmethod
    def load(cls, env_file: str | Path = ".env") -> "Settings":
        _load_dotenv(Path(env_file))

        return cls(
            model_api_key=os.getenv("MODEL_API_KEY", ""),
            model_base_url=os.getenv("MODEL_BASE_URL", "").rstrip("/"),
            model_name=os.getenv("MODEL_NAME", ""),
            openai_api_key=os.getenv("OPENAI_API_KEY", "") or os.getenv("MODEL_API_KEY", ""),
            openai_image_base_url=os.getenv(
                "OPENAI_IMAGE_BASE_URL", "https://api.chatanywhere.tech/v1"
            ).rstrip("/"),
            openai_image_model=os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2"),
            image_output_dir=Path(os.getenv("IMAGE_OUTPUT_DIR", "./runs/images")),
            feishu_app_id=os.getenv("FEISHU_APP_ID", ""),
            feishu_app_secret=os.getenv("FEISHU_APP_SECRET", ""),
            feishu_base_app_token=os.getenv("FEISHU_BASE_APP_TOKEN", ""),
            runs_dir=Path(os.getenv("RUNS_DIR", "./runs")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            feishu_api_base_url=os.getenv(
                "FEISHU_API_BASE_URL", "https://open.feishu.cn/open-apis"
            ).rstrip("/"),
            model_timeout_seconds=float(os.getenv("MODEL_TIMEOUT_SECONDS", "180")),
        )

    def require_feishu(self) -> None:
        missing = [
            name
            for name, value in [
                ("FEISHU_APP_ID", self.feishu_app_id),
                ("FEISHU_APP_SECRET", self.feishu_app_secret),
                ("FEISHU_BASE_APP_TOKEN", self.feishu_base_app_token),
            ]
            if not value
        ]
        if missing:
            raise ValueError(
                "Missing required Feishu config: "
                + ", ".join(missing)
                + ". Put them in .env or environment variables."
            )

    def require_model(self) -> None:
        missing = [
            name
            for name, value in [
                ("MODEL_API_KEY", self.model_api_key),
                ("MODEL_BASE_URL", self.model_base_url),
                ("MODEL_NAME", self.model_name),
            ]
            if not value
        ]
        if missing:
            raise ValueError(
                "Missing required model config: "
                + ", ".join(missing)
                + ". Put them in .env or environment variables."
            )

    def require_image_generation(self) -> None:
        missing = [
            name
            for name, value in [
                ("OPENAI_API_KEY", self.openai_api_key),
                ("OPENAI_IMAGE_BASE_URL", self.openai_image_base_url),
                ("OPENAI_IMAGE_MODEL", self.openai_image_model),
            ]
            if not value
        ]
        if missing:
            raise ValueError(
                "Missing required image generation config: "
                + ", ".join(missing)
                + ". Put them in .env or environment variables."
            )


@dataclass(frozen=True)
class CompanyProfile:
    company_name: str
    positioning: str
    audiences: list[str]
    core_domains: list[str]
    priority_industries: list[str]
    default_scout_themes: list[str]
    scout_lenses: list[str]
    excluded_topics: list[str]

    @classmethod
    def load(cls, path: str | Path = "config/company_profile.json") -> "CompanyProfile":
        profile_path = Path(path)
        if not profile_path.exists():
            return cls.default()
        data = json.loads(profile_path.read_text(encoding="utf-8-sig"))
        return cls(
            company_name=_text(data.get("company_name")) or "MindSight",
            positioning=_text(data.get("positioning"))
            or "一家做消费者洞察的AI产品公司",
            audiences=_text_list(data.get("audiences")),
            core_domains=_text_list(data.get("core_domains")),
            priority_industries=_text_list(data.get("priority_industries")),
            default_scout_themes=_text_list(data.get("default_scout_themes")),
            scout_lenses=_text_list(data.get("scout_lenses")),
            excluded_topics=_text_list(data.get("excluded_topics")),
        )

    @classmethod
    def default(cls) -> "CompanyProfile":
        return cls(
            company_name="MindSight",
            positioning="一家做消费者洞察的AI产品公司",
            audiences=["品牌团队", "产品团队", "消费者研究团队", "营销团队"],
            core_domains=[
                "消费者洞察",
                "AI调研",
                "数字日记",
                "品牌创新",
                "产品创新",
                "品类趋势",
                "用户需求",
                "消费场景",
                "小红书消费趋势",
            ],
            priority_industries=["食饮", "服饰", "宠物", "美妆护肤"],
            default_scout_themes=[
                "AI产品 AI工具 AI营销 AI调研 食饮 服饰 宠物 美妆护肤",
                "消费者洞察 用户研究 品牌洞察 食饮 服饰 宠物 美妆护肤",
                "食饮 服饰 宠物 美妆护肤 快消行业趋势 新消费 品类创新",
            ],
            scout_lenses=[
                "新兴消费人群",
                "具体品类机会",
                "消费者原话和趋势词",
                "品牌或产品创新案例",
                "AI改变市场研究和用户研究",
                "生活方式变化带来的新场景",
            ],
            excluded_topics=["纯融资新闻", "无消费者行为信息的公司通稿"],
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "company_name": self.company_name,
            "positioning": self.positioning,
            "audiences": self.audiences,
            "core_domains": self.core_domains,
            "priority_industries": self.priority_industries,
            "default_scout_themes": self.default_scout_themes,
            "scout_lenses": self.scout_lenses,
            "excluded_topics": self.excluded_topics,
        }


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _text_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [text for item in value if (text := _text(item))]
