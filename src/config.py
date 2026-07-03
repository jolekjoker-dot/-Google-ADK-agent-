"""
项目配置模块

集中管理所有可配置项，避免硬编码散落在各个文件中。
所有可覆盖项优先从环境变量读取，未设置时使用默认值。
"""
import os
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class Settings:
    """项目配置（环境变量可覆盖）"""

    # 模型配置
    MODEL_NAME: str = field(
        default_factory=lambda: os.getenv("MODEL_NAME", "openai/mimo-v2.5")
    )

    # 路径配置
    SKILLS_DIR: Path = field(
        default_factory=lambda: Path(os.getenv("SKILLS_DIR", Path(__file__).parent.parent / "skills"))
    )


# 全局配置实例
settings = Settings()
