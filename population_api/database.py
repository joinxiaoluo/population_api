# -*- coding: utf-8 -*-
# @File  : database.py
# @Author: Mr.L
# @Date  : 2026/03/13/16:55
# database.py
from neo4j import GraphDatabase, basic_auth
from typing import Optional, List, Dict, Any
import logging
from contextlib import contextmanager
from config import settings

logger = logging.getLogger(__name__)


class Neo4jDatabase:
    """Neo4j数据库连接管理"""

    def __init__(self):
        self.driver = None
        self.connected = False
        self.connect()

    def connect(self):
        """连接到Neo4j数据库"""
        try:
            self.driver = GraphDatabase.driver(
                settings.NEO4J_URI,
                auth=basic_auth(settings.NEO4J_USER, settings.NEO4J_PASSWORD)
            )

            # 测试连接
            with self.driver.session() as session:
                result = session.run("RETURN 1 AS test")
                if result.single()["test"] == 1:
                    logger.info(f"✅ Neo4j连接成功: {settings.NEO4J_URI}")
                    self.connected = True
                    return True

        except Exception as e:
            logger.error(f"❌ Neo4j连接失败: {e}")
            self.connected = False
            self.driver = None

        return False

    def disconnect(self):
        """断开数据库连接"""
        if self.driver:
            self.driver.close()
            logger.info("数据库连接已关闭")

    def execute_query(self, query: str, parameters: Dict = None) -> List[Dict]:
        """执行查询"""
        if not self.connected:
            logger.error("数据库未连接")
            return []

        try:
            with self.driver.session() as session:
                result = session.run(query, parameters or {})
                return [dict(record) for record in result]
        except Exception as e:
            logger.error(f"查询执行失败: {e}")
            return []

    def clear_database(self, task_id: str = None) -> bool:
        """清空数据库"""
        try:
            with self.driver.session() as session:
                if task_id:
                    # 只清空特定任务的数据
                    session.run("""
                    MATCH (a:Agent {task_id: $task_id})
                    DETACH DELETE a
                    """, {"task_id": task_id})
                else:
                    # 清空整个数据库
                    session.run("MATCH (n) DETACH DELETE n")

                logger.info(f"数据库已清空")
                return True

        except Exception as e:
            logger.error(f"清空数据库失败: {e}")
            return False

    def create_constraints(self) -> bool:
        """创建数据库约束"""
        try:
            with self.driver.session() as session:
                constraints = [
                    "CREATE CONSTRAINT agent_id IF NOT EXISTS FOR (a:Agent) REQUIRE a.agent_id IS UNIQUE",
                    "CREATE CONSTRAINT task_id IF NOT EXISTS FOR (a:Agent) REQUIRE a.task_id IS NODE KEY"
                ]

                for constraint in constraints:
                    try:
                        session.run(constraint)
                    except Exception as e:
                        logger.warning(f"创建约束失败: {e}")

                logger.info("数据库约束已创建")
                return True

        except Exception as e:
            logger.error(f"创建约束失败: {e}")
            return False

    def save_agents(self, agents: List[Dict], task_id: str) -> bool:
        """保存Agent数据到Neo4j"""
        if not self.connected:
            logger.error("数据库未连接")
            return False

        try:
            batch_size = 100
            total_agents = len(agents)

            logger.info(f"开始保存 {total_agents} 个Agent到Neo4j...")

            for i in range(0, total_agents, batch_size):
                batch = agents[i:i + batch_size]

                with self.driver.session() as session:
                    # 批量创建节点
                    query = """
                    UNWIND $agents AS agent
                    CREATE (a:Agent {
                        agent_id: agent.agent_id,
                        task_id: agent.task_id,
                        name: agent.name,
                        age_group: agent.demographics.age_group,
                        age_exact: agent.demographics.age_exact,
                        gender: agent.demographics.gender,
                        location: agent.demographics.location,
                        education: agent.demographics.education,
                        occupation: agent.demographics.occupation,
                        income_level: agent.demographics.income_level,
                        marital_status: agent.demographics.marital_status,
                        mbti: agent.personality.mbti,
                        interest_tags: agent.interest_tags,
                        agent_tags: agent.agent_tags,
                        stubbornness: agent.behavior_params.stubbornness,
                        expression_threshold: agent.behavior_params.expression_threshold,
                        base_trust_radius: agent.behavior_params.base_trust_radius,
                        activation_level: agent.state.activation_level,
                        last_active_time: agent.state.last_active_time
                    })
                    """

                    session.run(query, {
                        "agents": [{
                            **agent,
                            "task_id": task_id
                        } for agent in batch]
                    })

            logger.info(f"✅ 已保存 {total_agents} 个Agent节点")
            return True

        except Exception as e:
            logger.error(f"保存Agent数据失败: {e}")
            return False

    def save_connections(self, connections: List[Dict], task_id: str) -> bool:
        """保存连接数据到Neo4j"""
        if not self.connected:
            logger.error("数据库未连接")
            return False

        try:
            batch_size = 100
            total_connections = len(connections)

            logger.info(f"开始保存 {total_connections} 条连接到Neo4j...")

            for i in range(0, total_connections, batch_size):
                batch = connections[i:i + batch_size]

                with self.driver.session() as session:
                    # 批量创建关系
                    query = """
                    UNWIND $connections AS conn
                    MATCH (source:Agent {agent_id: conn.source_id, task_id: $task_id})
                    MATCH (target:Agent {agent_id: conn.target_id, task_id: $task_id})
                    CREATE (source)-[:CONNECTED_TO {
                        intimacy: conn.intimacy,
                        influence_weight: conn.influence_weight,
                        relationship_type: conn.relationship_type,
                        last_interaction: conn.last_interaction,
                        task_id: $task_id
                    }]->(target)
                    """

                    session.run(query, {
                        "connections": batch,
                        "task_id": task_id
                    })

            logger.info(f"✅ 已保存 {total_connections} 条连接")
            return True

        except Exception as e:
            logger.error(f"保存连接数据失败: {e}")
            return False


# 全局数据库实例
database = Neo4jDatabase()


@contextmanager
def get_database():
    """数据库上下文管理器"""
    try:
        yield database
    except Exception as e:
        logger.error(f"数据库操作失败: {e}")
        raise