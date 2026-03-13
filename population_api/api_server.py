# -*- coding: utf-8 -*-
# @File  : api_server.py
# @Author: Mr.L
# @Date  : 2026/03/13/16:54
# api_server.py
from fastapi import FastAPI, HTTPException, Depends, status, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi_limiter import FastAPILimiter
from fastapi_limiter.depends import RateLimiter
import redis.asyncio as redis
from contextlib import asynccontextmanager
import logging
import os
import json
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import asyncio
import aiofiles
from pathlib import Path

from config import settings
from models import (
    GenerationRequest, GenerationResponse, DataResponse, TaskInfo,
    TaskStatus, AgentData, ConnectionData
)
from population_generator import PopulationGenerator
from database import database

# 配置日志
logging.basicConfig(
    level=logging.DEBUG if settings.API_DEBUG else logging.INFO,
    format='%(asctime)s - %(levelname)s - [%(name)s] - %(message)s',
    handlers=[
        logging.FileHandler('api_server.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# 任务存储
tasks: Dict[str, TaskInfo] = {}
task_data: Dict[str, Dict[str, Any]] = {}

# 安全
security = HTTPBearer()


# 应用生命周期
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    logger.info("🚀 启动人口数据生成API服务")

    # 初始化限流器
    try:
        redis_client = redis.from_url("redis://localhost:6379", decode_responses=True)
        await FastAPILimiter.init(redis_client)
    except Exception as e:
        logger.warning(f"Redis连接失败，限流器不可用: {e}")

    # 连接数据库
    if not database.connected:
        logger.warning("Neo4j数据库连接失败")

    yield

    # 关闭时
    logger.info("🛑 关闭API服务")
    database.disconnect()


# 创建FastAPI应用
app = FastAPI(
    title="人口数据生成API",
    description="根据参数生成人口数据，存储到Neo4j并提供JSON数据给大模型",
    version="1.0.0",
    docs_url="/docs" if settings.API_DEBUG else None,
    redoc_url="/redoc" if settings.API_DEBUG else None,
    lifespan=lifespan
)

# 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["*"] if settings.API_DEBUG else ["localhost", "127.0.0.1"]
)


# 工具函数
def generate_task_id() -> str:
    """生成任务ID"""
    return f"task_{uuid.uuid4().hex[:8]}"


def get_data_filepath(task_id: str) -> str:
    """获取数据文件路径"""
    return os.path.join(settings.DATA_STORAGE_PATH, f"{task_id}.json")


async def save_task_data(task_id: str, data: Dict[str, Any]) -> str:
    """保存任务数据到文件"""
    filepath = get_data_filepath(task_id)

    try:
        async with aiofiles.open(filepath, 'w', encoding='utf-8') as f:
            await f.write(json.dumps(data, ensure_ascii=False, indent=2))

        logger.info(f"任务数据已保存: {filepath}")
        return filepath

    except Exception as e:
        logger.error(f"保存任务数据失败: {e}")
        raise


async def load_task_data(task_id: str) -> Optional[Dict[str, Any]]:
    """从文件加载任务数据"""
    filepath = get_data_filepath(task_id)

    if not os.path.exists(filepath):
        return None

    try:
        async with aiofiles.open(filepath, 'r', encoding='utf-8') as f:
            content = await f.read()
            return json.loads(content)
    except Exception as e:
        logger.error(f"加载任务数据失败: {e}")
        return None


async def cleanup_old_tasks():
    """清理旧任务"""
    now = datetime.now()
    task_ids_to_remove = []

    for task_id, task in list(tasks.items()):
        # 删除24小时前的已完成任务
        if task.status == TaskStatus.COMPLETED:
            if task.completed_at and (now - task.completed_at) > timedelta(hours=24):
                task_ids_to_remove.append(task_id)

        # 删除48小时前的失败任务
        elif task.status == TaskStatus.FAILED:
            if task.completed_at and (now - task.completed_at) > timedelta(hours=48):
                task_ids_to_remove.append(task_id)

    for task_id in task_ids_to_remove:
        # 删除任务记录
        if task_id in tasks:
            del tasks[task_id]

        # 删除内存中的数据
        if task_id in task_data:
            del task_data[task_id]

        # 删除文件
        filepath = get_data_filepath(task_id)
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
                logger.info(f"已清理任务文件: {filepath}")
            except Exception as e:
                logger.error(f"清理任务文件失败: {e}")

        # 清理数据库中的任务数据
        if database.connected:
            database.clear_database(task_id)

    if task_ids_to_remove:
        logger.info(f"已清理 {len(task_ids_to_remove)} 个旧任务")


# 路由
@app.get("/")
async def root():
    """根端点"""
    return {
        "service": "人口数据生成API",
        "version": "1.0.0",
        "description": "根据参数生成人口数据，存储到Neo4j并提供JSON数据给大模型",
        "endpoints": {
            "POST /generate": "生成人口数据",
            "GET /task/{task_id}": "获取任务状态",
            "GET /data/{task_id}": "获取生成的数据",
            "GET /download/{task_id}": "下载数据文件",
            "DELETE /task/{task_id}": "删除任务",
            "GET /tasks": "获取所有任务",
            "GET /health": "健康检查",
            "GET /config": "获取配置"
        },
        "supported_cities": list(settings.SUPPORTED_CITIES.keys())
    }


@app.get("/health")
async def health_check():
    """健康检查"""
    health_status = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "database": "connected" if database.connected else "disconnected",
        "storage": "ok" if os.path.exists(settings.DATA_STORAGE_PATH) else "error",
        "memory_usage": f"{len(tasks)} tasks, {len(task_data)} data entries"
    }

    return JSONResponse(content=health_status)


@app.get("/config")
async def get_config():
    """获取配置信息"""
    config_info = {
        "api": {
            "host": settings.API_HOST,
            "port": settings.API_PORT,
            "debug": settings.API_DEBUG
        },
        "generation": {
            "min_connections": settings.MIN_CONNECTIONS,
            "max_connections": settings.MAX_CONNECTIONS,
            "default_seed": settings.DEFAULT_SEED
        },
        "storage": {
            "data_path": settings.DATA_STORAGE_PATH,
            "exists": os.path.exists(settings.DATA_STORAGE_PATH)
        },
        "supported_cities": list(settings.SUPPORTED_CITIES.keys())
    }

    return config_info


@app.post("/generate", response_model=GenerationResponse, status_code=status.HTTP_201_CREATED)
async def generate_population(
        request: GenerationRequest,
        background_tasks: BackgroundTasks
):
    """
    生成人口数据

    参数:
    - name: 项目名称
    - agentCount: 人口数量 (1-10000)
    - city: 城市名称

    返回生成任务的信息
    """
    try:
        # 生成任务ID
        task_id = generate_task_id()

        # 创建任务记录
        task_info = TaskInfo(
            task_id=task_id,
            request=request,
            status=TaskStatus.PENDING,
            created_at=datetime.now(),
            neo4j_status="pending"
        )

        tasks[task_id] = task_info

        # 在后台启动生成任务
        background_tasks.add_task(
            generate_population_task,
            task_id,
            request.name,
            request.agentCount,
            request.city
        )

        logger.info(f"创建生成任务: {task_id}, 参数: {request.dict()}")

        # 返回响应
        return GenerationResponse(
            task_id=task_id,
            name=request.name,
            city=request.city,
            agentCount=request.agentCount,
            status=TaskStatus.PENDING.value,
            message="任务已创建，正在生成数据...",
            generated_at=datetime.now().isoformat(),
            neo4j_status="pending",
            data_ready=False
        )

    except Exception as e:
        logger.error(f"创建生成任务失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建任务失败: {str(e)}"
        )


async def generate_population_task(task_id: str, name: str, agent_count: int, city: str):
    """生成人口数据任务"""
    try:
        # 更新任务状态
        if task_id in tasks:
            tasks[task_id].status = TaskStatus.PROCESSING
            tasks[task_id].started_at = datetime.now()

        logger.info(f"开始执行生成任务: {task_id}")

        # 创建生成器
        generator = PopulationGenerator(city, task_id)

        # 生成数据
        agents, connections, statistics = generator.generate_population(
            agent_count,
            settings.DEFAULT_SEED
        )

        # 构建完整数据
        data = {
            "metadata": {
                "task_id": task_id,
                "name": name,
                "city": city,
                "agent_count": agent_count,
                "generated_at": datetime.now().isoformat()
            },
            "agents": agents,
            "connections": connections,
            "statistics": statistics
        }

        # 保存到JSON文件
        filepath = get_data_filepath(task_id)
        generator.save_to_json(filepath)

        # 保存到Neo4j
        neo4j_success = False
        if database.connected:
            try:
                neo4j_success = await generator.save_to_neo4j_async()
            except Exception as e:
                logger.error(f"保存到Neo4j失败: {e}")

        # 更新任务状态
        if task_id in tasks:
            tasks[task_id].status = TaskStatus.COMPLETED
            tasks[task_id].completed_at = datetime.now()
            tasks[task_id].neo4j_status = "completed" if neo4j_success else "failed"
            tasks[task_id].data_path = filepath
            tasks[task_id].statistics = statistics

        # 存储数据到内存
        task_data[task_id] = data

        logger.info(f"生成任务完成: {task_id}, 生成 {agent_count} 个Agent")

    except Exception as e:
        logger.error(f"生成任务失败: {task_id}, 错误: {e}")

        # 更新任务状态为失败
        if task_id in tasks:
            tasks[task_id].status = TaskStatus.FAILED
            tasks[task_id].completed_at = datetime.now()
            tasks[task_id].neo4j_status = "failed"
            tasks[task_id].error_message = str(e)


@app.get("/task/{task_id}", response_model=TaskInfo)
async def get_task_status(task_id: str):
    """获取任务状态"""
    if task_id not in tasks:
        # 尝试从文件恢复任务
        data = await load_task_data(task_id)
        if data:
            # 创建任务记录
            task_info = TaskInfo(
                task_id=task_id,
                request=GenerationRequest(
                    name=data["metadata"]["name"],
                    agentCount=data["metadata"]["agent_count"],
                    city=data["metadata"]["city"]
                ),
                status=TaskStatus.COMPLETED,
                created_at=datetime.fromisoformat(data["metadata"]["generated_at"]),
                completed_at=datetime.fromisoformat(data["metadata"]["generated_at"]),
                neo4j_status="unknown",
                data_path=get_data_filepath(task_id),
                statistics=data["statistics"]
            )
            tasks[task_id] = task_info
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"任务不存在: {task_id}"
            )

    return tasks[task_id]


@app.get("/data/{task_id}", response_model=DataResponse)
async def get_task_data(task_id: str):
    """
    获取生成的数据

    大模型调用此接口获取JSON格式的数据
    """
    # 检查任务状态
    if task_id not in tasks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"任务不存在: {task_id}"
        )

    task = tasks[task_id]

    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"任务尚未完成，当前状态: {task.status}"
        )

    # 从内存或文件加载数据
    if task_id in task_data:
        data = task_data[task_id]
    else:
        data = await load_task_data(task_id)
        if not data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"任务数据不存在: {task_id}"
            )
        task_data[task_id] = data

    # 构建响应
    return DataResponse(
        task_id=task_id,
        name=data["metadata"]["name"],
        city=data["metadata"]["city"],
        agentCount=data["metadata"]["agent_count"],
        generated_at=data["metadata"]["generated_at"],
        agents=data["agents"],
        connections=data["connections"],
        statistics=data["statistics"],
        metadata={
            "task_id": task_id,
            "data_source": "population_generator",
            "format_version": "1.0"
        }
    )


@app.get("/download/{task_id}")
async def download_task_data(task_id: str):
    """下载任务数据文件"""
    if task_id not in tasks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"任务不存在: {task_id}"
        )

    task = tasks[task_id]

    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"任务尚未完成，当前状态: {task.status}"
        )

    filepath = task.data_path
    if not filepath or not os.path.exists(filepath):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"数据文件不存在: {task_id}"
        )

    return FileResponse(
        path=filepath,
        filename=f"{task_id}_data.json",
        media_type="application/json"
    )


@app.delete("/task/{task_id}")
async def delete_task(task_id: str):
    """删除任务"""
    if task_id not in tasks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"任务不存在: {task_id}"
        )

    # 删除文件
    if tasks[task_id].data_path and os.path.exists(tasks[task_id].data_path):
        try:
            os.remove(tasks[task_id].data_path)
        except Exception as e:
            logger.error(f"删除文件失败: {e}")

    # 清理数据库
    if database.connected:
        database.clear_database(task_id)

    # 删除内存数据
    if task_id in task_data:
        del task_data[task_id]

    # 删除任务记录
    del tasks[task_id]

    logger.info(f"已删除任务: {task_id}")

    return {"message": f"任务 {task_id} 已删除"}


@app.get("/tasks")
async def list_tasks(status: Optional[str] = None, limit: int = 100, offset: int = 0):
    """获取任务列表"""
    task_list = list(tasks.values())

    # 按状态过滤
    if status:
        task_list = [task for task in task_list if task.status.value == status]

    # 分页
    task_list = task_list[offset:offset + limit]

    # 转换为字典
    result = [task.dict() for task in task_list]

    return {
        "total": len(tasks),
        "filtered": len(task_list),
        "tasks": result
    }


@app.post("/cleanup")
async def cleanup_tasks():
    """清理旧任务"""
    await cleanup_old_tasks()
    return {"message": "清理完成"}


# 示例端点
@app.get("/sample")
async def get_sample_data(city: str = "北京", count: int = 10):
    """获取示例数据（不保存）"""
    if count > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="示例数据最多100条"
        )

    if city not in settings.SUPPORTED_CITIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的城市: {city}"
        )

    # 生成示例数据
    task_id = f"sample_{uuid.uuid4().hex[:8]}"
    generator = PopulationGenerator(city, task_id)
    agents, connections, statistics = generator.generate_population(count, 123)

    return {
        "metadata": {
            "type": "sample",
            "city": city,
            "agent_count": count,
            "generated_at": datetime.now().isoformat()
        },
        "agents": agents[:5],  # 只返回前5个
        "connections": connections[:10],  # 只返回前10个
        "statistics": {
            "population_size": statistics["population_size"],
            "total_connections": statistics["total_connections"],
            "city": statistics["city"]
        }
    }


# 错误处理
@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """HTTP异常处理"""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "path": request.url.path,
            "timestamp": datetime.now().isoformat()
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """通用异常处理"""
    logger.error(f"未处理的异常: {exc}", exc_info=True)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "内部服务器错误",
            "detail": str(exc) if settings.API_DEBUG else "请查看服务器日志",
            "path": request.url.path,
            "timestamp": datetime.now().isoformat()
        }
    )


if __name__ == "__main__":
    import uvicorn

    logger.info(f"启动服务器: {settings.API_HOST}:{settings.API_PORT}")

    uvicorn.run(
        "api_server:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        workers=settings.API_WORKERS,
        reload=settings.API_DEBUG
    )