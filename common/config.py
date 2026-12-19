"""读取 config/config.yaml，并允许环境变量覆盖。"""
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _load() -> dict:
    with open(ROOT / "config" / "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["base_url"] = os.getenv("API_BASE_URL", cfg["base_url"]).rstrip("/")
    cfg["default_password"] = os.getenv("API_DEFAULT_PASSWORD", cfg["default_password"])
    return cfg


CONFIG = _load()


def load_data(name: str):
    """读取 data/ 目录下的 YAML 测试数据。"""
    with open(ROOT / "data" / name, encoding="utf-8") as f:
        return yaml.safe_load(f)
