# -*- coding: utf-8 -*-
# @File  : models.py
# @Author: Mr.L
# @Date  : 2026/03/13/16:55
# models.py
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum
import json


class GenerationRequest(BaseModel):
    """生成请求模型"""
    name: str = Field(..., min_length=1, max_length=100, description="项目名称")
    agentCount: int = Field(..., ge=1, le=10000, description="人口数量")
    city: str = Field(..., description="城市名称")

    @validator('city')
    def validate_city(cls, v):
        from config import settings
        if v not in settings.SUPPORTED_CITIES:
            raise ValueError(f"不支持的城市: {v}。支持的城市: {', '.join(settings.SUPPORTED_CITIES.keys())}")
        return v


class AgentData(BaseModel):
    """Agent数据模型"""
    agent_id: str
    name: str
    demographics: Dict[str, Any]
    personality: Dict[str, str]
    agent_tags: List[str]
    opinions: List[str]
    behavior_params: Dict[str, float]
    state: Dict[str, Any]
    network: Dict[str, List[Dict]]


class ConnectionData(BaseModel):
    """连接数据模型"""
    source_id: str
    target_id: str
    intimacy: float
    influence_weight: float
    relationship_type: str
    last_interaction: str


class GenerationResponse(BaseModel):
    """生成响应模型"""
    task_id: str
    name: str
    city: str
    agentCount: int
    status: str
    message: str
    generated_at: str
    neo4j_status: str
    data_ready: bool
    statistics: Optional[Dict[str, Any]] = None
    data_summary: Optional[Dict[str, Any]] = None


class DataResponse(BaseModel):
    """数据响应模型"""
    task_id: str
    name: str
    city: str
    agentCount: int
    generated_at: str
    agents: List[Dict[str, Any]]
    connections: List[Dict[str, Any]]
    statistics: Dict[str, Any]
    metadata: Dict[str, Any]


class TaskStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    NOT_FOUND = "not_found"


class TaskInfo(BaseModel):
    """任务信息模型"""
    task_id: str
    request: GenerationRequest
    status: TaskStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    neo4j_status: str
    data_path: Optional[str] = None
    statistics: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None

    class Config:
        json_encoders = {
            datetime: lambda dt: dt.isoformat()
        }