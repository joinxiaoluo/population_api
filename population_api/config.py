# -*- coding: utf-8 -*-
# @File  : config.py
# @Author: Mr.L
# @Date  : 2026/03/13/16:55
# config.py
import os
from typing import Optional
from pydantic import BaseSettings
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()


class Settings(BaseSettings):
    """应用配置"""

    # API配置
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", 8000))
    API_WORKERS: int = int(os.getenv("API_WORKERS", 4))
    API_DEBUG: bool = os.getenv("API_DEBUG", "False").lower() == "true"

    # Neo4j配置
    NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://101.126.156.211:7687")
    NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD: str = os.getenv("NEO4J_PASSWORD", "12345678")

    # 生成配置
    MIN_CONNECTIONS: int = int(os.getenv("MIN_CONNECTIONS", 3))
    MAX_CONNECTIONS: int = int(os.getenv("MAX_CONNECTIONS", 12))
    DEFAULT_SEED: int = int(os.getenv("DEFAULT_SEED", 42))

    # 数据存储配置
    DATA_STORAGE_PATH: str = os.getenv("DATA_STORAGE_PATH", "./data")

    # 限流配置
    RATE_LIMIT_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", 60))

    # 城市配置
    SUPPORTED_CITIES = {
        "北京": {
            "districts": [
                "东城区", "西城区", "朝阳区", "丰台区", "石景山区", "海淀区",
                "门头沟区", "房山区", "通州区", "顺义区", "昌平区", "大兴区",
                "怀柔区", "平谷区", "密云区", "延庆区"
            ],
            "coordinate_range": {
                "lat": (39.4, 41.6),
                "lng": (115.7, 117.4)
            }
        },
        "上海": {
            "districts": [
                "黄浦区", "徐汇区", "长宁区", "静安区", "普陀区", "虹口区",
                "杨浦区", "闵行区", "宝山区", "嘉定区", "浦东新区", "金山区",
                "松江区", "青浦区", "奉贤区", "崇明区"
            ],
            "coordinate_range": {
                "lat": (30.5, 31.8),
                "lng": (120.8, 122.0)
            }
        },
        "深圳": {
            "districts": [
                "福田区", "罗湖区", "南山区", "盐田区", "宝安区", "龙岗区",
                "龙华区", "坪山区", "光明区", "大鹏新区"
            ],
            "coordinate_range": {
                "lat": (22.4, 22.9),
                "lng": (113.8, 114.5)
            }
        },
        "广州": {
            "districts": [
                "荔湾区", "越秀区", "海珠区", "天河区", "白云区", "黄埔区",
                "番禺区", "花都区", "南沙区", "从化区", "增城区"
            ],
            "coordinate_range": {
                "lat": (22.5, 23.5),
                "lng": (112.8, 114.2)
            }
        },
        "杭州": {
            "districts": [
                "上城区", "下城区", "江干区", "拱墅区", "西湖区", "滨江区",
                "萧山区", "余杭区", "富阳区", "临安区", "建德市", "桐庐县", "淳安县"
            ],
            "coordinate_range": {
                "lat": (29.1, 30.5),
                "lng": (118.9, 120.5)
            }
        }
    }

    class Config:
        env_file = ".env"


# 全局配置实例
settings = Settings()

# 创建数据存储目录
os.makedirs(settings.DATA_STORAGE_PATH, exist_ok=True)