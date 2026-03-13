# -*- coding: utf-8 -*-
# @File  : population_generator.py
# @Author: Mr.L
# @Date  : 2026/03/13/16:55
# population_generator.py
import json
import random
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional, Any
import logging
import hashlib
import uuid
import pandas as pd
import numpy as np
from faker import Faker
import asyncio
from concurrent.futures import ThreadPoolExecutor

from config import settings
from models import AgentData, ConnectionData
from database import database

logger = logging.getLogger(__name__)


class PopulationGenerator:
    """人口数据生成器"""

    def __init__(self, city: str, task_id: str):
        """初始化生成器"""
        self.city = city
        self.task_id = task_id
        self.fake = Faker('zh_CN')

        # 获取城市配置
        city_config = settings.SUPPORTED_CITIES.get(city, settings.SUPPORTED_CITIES["北京"])
        self.districts = city_config["districts"]
        self.coordinate_range = city_config["coordinate_range"]

        # 定义可用的选项
        self.age_groups = ['青年', '中年', '老年']
        self.genders = ['男', '女']
        self.education_levels = ['小学', '初中', '高中', '专科', '本科', '硕士', '博士']
        self.occupations = [
            'UI设计师', '软件工程师', '产品经理', '数据分析师', '市场专员',
            '销售经理', '教师', '医生', '护士', '律师', '会计师',
            '建筑师', '记者', '编辑', '摄影师', '厨师', '司机',
            '行政助理', '人力资源专员', '财务总监', '运营经理',
            '项目经理', 'CTO', 'CEO', 'CFO', 'COO', 'CMO',
            '公务员', '研究员', '科学家', '工程师', '设计师',
            '作家', '画家', '音乐家', '演员', '导演', '主持人'
        ]
        self.income_levels = ['低收入等级', '中等收入等级', '高收入等级']
        self.marital_statuses = ['未婚', '已婚', '离异', '丧偶']
        self.mbti_types = ['INTJ', 'INTP', 'ENTJ', 'ENTP', 'INFJ', 'INFP', 'ENFJ', 'ENFP',
                           'ISTJ', 'ISFJ', 'ESTJ', 'ESFJ', 'ISTP', 'ISFP', 'ESTP', 'ESFP']

        # 兴趣标签池
        self.interest_tags = [
            '瑜伽', '咖啡', '设计', '旅行', '电影', '音乐', '阅读', '写作',
            '摄影', '烹饪', '健身', '跑步', '篮球', '足球', '羽毛球',
            '游戏', '编程', '绘画', '书法', '舞蹈', '唱歌', '园艺',
            '宠物', '养猫', '养狗', '登山', '滑雪', '游泳', '自行车',
            '购物', '美食', '品茶', '品酒', '手工', '收藏', '模型',
            '科技', '人工智能', '区块链', '加密货币', '投资', '股票',
            '志愿者', '公益', '环保', '教育', '心理', '哲学', '历史',
            '政治', '经济', '管理', '营销', '创业', '投资', '理财',
            '时尚', '美容', '美妆', '健康', '养生', '医疗', '生物',
            '天文', '地理', '物理', '化学', '数学', '语言', '外语'
        ]

        # 关系类型
        self.relationship_types = {
            '家人': {'intimacy_range': (0.7, 0.95), 'influence_base': 0.6},
            '密友': {'intimacy_range': (0.6, 0.85), 'influence_base': 0.5},
            '朋友': {'intimacy_range': (0.4, 0.7), 'influence_base': 0.4},
            '同事': {'intimacy_range': (0.3, 0.6), 'influence_base': 0.5},
            '同学': {'intimacy_range': (0.3, 0.65), 'influence_base': 0.3},
            '邻居': {'intimacy_range': (0.2, 0.5), 'influence_base': 0.2},
            '合作伙伴': {'intimacy_range': (0.25, 0.55), 'influence_base': 0.4}
        }

        # 数据存储
        self.agents = []
        self.connections = []
        self.statistics = {}

    def calculate_similarity_score(self, agent1: Dict, agent2: Dict) -> float:
        """计算相似度分数"""
        score = 0.0
        total_weight = 0.0

        # 年龄相似度
        age_diff = abs(agent1['demographics']['age_exact'] - agent2['demographics']['age_exact'])
        age_similarity = max(0, 1 - age_diff / 80)
        score += age_similarity * 0.15
        total_weight += 0.15

        # 性别相似度
        gender_similarity = 1.0 if agent1['demographics']['gender'] == agent2['demographics']['gender'] else 0.3
        score += gender_similarity * 0.10
        total_weight += 0.10

        # 地区相似度
        location_similarity = 1.0 if agent1['demographics']['location'] == agent2['demographics']['location'] else 0.1
        score += location_similarity * 0.20
        total_weight += 0.20

        # 教育相似度
        edu_order = ['小学', '初中', '高中', '专科', '本科', '硕士', '博士']
        try:
            edu1_idx = edu_order.index(agent1['demographics']['education'])
            edu2_idx = edu_order.index(agent2['demographics']['education'])
            edu_diff = abs(edu1_idx - edu2_idx)
            edu_similarity = 1.0 - (edu_diff / 6.0)
        except:
            edu_similarity = 0.5
        score += edu_similarity * 0.15
        total_weight += 0.15

        # 职业相似度
        occupation_similarity = 1.0 if agent1['demographics']['occupation'] == agent2['demographics'][
            'occupation'] else 0.2
        score += occupation_similarity * 0.20
        total_weight += 0.20

        # 兴趣相似度
        try:
            interests1 = set(agent1.get('interest_tags', []))
            interests2 = set(agent2.get('interest_tags', []))
            if interests1 and interests2:
                jaccard = len(interests1 & interests2) / len(interests1 | interests2)
            else:
                jaccard = 0
        except:
            jaccard = 0
        score += jaccard * 0.20
        total_weight += 0.20

        return score / total_weight if total_weight > 0 else 0

    def calculate_influence_factors(self, agent: Dict) -> Dict:
        """计算影响力因子"""
        factors = {
            'age_factor': 0.0,
            'education_factor': 0.0,
            'income_factor': 0.0,
            'occupation_factor': 0.0,
            'personality_factor': 0.0
        }

        # 年龄因子
        age = agent['demographics']['age_exact']
        if age < 30:
            factors['age_factor'] = 0.3
        elif age < 50:
            factors['age_factor'] = 0.7
        else:
            factors['age_factor'] = 0.5

        # 教育因子
        edu_order = ['小学', '初中', '高中', '专科', '本科', '硕士', '博士']
        try:
            edu_idx = edu_order.index(agent['demographics']['education'])
            factors['education_factor'] = edu_idx / 6.0
        except:
            factors['education_factor'] = 0.5

        # 收入因子
        income_levels = ['低收入等级', '中等收入等级', '高收入等级']
        try:
            income_idx = income_levels.index(agent['demographics']['income_level'])
            factors['income_factor'] = income_idx / 2.0
        except:
            factors['income_factor'] = 0.5

        # 职业因子
        high_status_occupations = ['CTO', 'CEO', 'CFO', 'COO', 'CMO', '财务总监', '运营经理', '项目经理']
        mid_status_occupations = ['软件工程师', '产品经理', '数据分析师', '医生', '律师', '会计师', '建筑师']

        if agent['demographics']['occupation'] in high_status_occupations:
            factors['occupation_factor'] = 0.8
        elif agent['demographics']['occupation'] in mid_status_occupations:
            factors['occupation_factor'] = 0.5
        else:
            factors['occupation_factor'] = 0.3

        # 人格因子
        mbti = agent['personality']['mbti']
        if mbti.startswith('E'):  # 外向型
            factors['personality_factor'] = 0.7
        elif mbti.startswith('I'):  # 内向型
            factors['personality_factor'] = 0.3
        else:
            factors['personality_factor'] = 0.5

        return factors

    def calculate_connection_intimacy(self, agent1: Dict, agent2: Dict,
                                      relationship_type: str, similarity: float) -> float:
        """计算连接亲密度"""
        base_range = self.relationship_types[relationship_type]['intimacy_range']

        # 相似度调整
        similarity_adjust = (similarity - 0.5) * 0.4

        # 年龄差调整
        age_diff = abs(agent1['demographics']['age_exact'] - agent2['demographics']['age_exact'])
        age_adjust = max(0, 0.1 - (age_diff * 0.002))

        # 兴趣共同点调整
        try:
            interests1 = set(agent1.get('interest_tags', []))
            interests2 = set(agent2.get('interest_tags', []))
            common_interests = len(interests1 & interests2)
            interest_adjust = min(0.15, common_interests * 0.03)
        except:
            interest_adjust = 0

        # 计算基础亲密度
        base_intimacy = random.uniform(base_range[0], base_range[1])

        # 计算最终亲密度
        final_intimacy = base_intimacy + similarity_adjust + age_adjust + interest_adjust

        return max(0.0, min(1.0, final_intimacy))

    def calculate_influence_weight(self, source_agent: Dict, target_agent: Dict,
                                   relationship_type: str, intimacy: float) -> float:
        """计算影响权重"""
        # 基础影响力
        base_influence = self.relationship_types[relationship_type]['influence_base']

        # 亲密度影响
        intimacy_factor = intimacy * 0.3

        # 计算源Agent的影响力因子
        source_factors = self.calculate_influence_factors(source_agent)
        source_influence = sum(source_factors.values()) / len(source_factors)

        # 计算目标Agent的易感性
        target_factors = self.calculate_influence_factors(target_agent)
        target_susceptibility = 1.0 - (sum(target_factors.values()) / len(target_factors))

        # 计算最终影响权重
        influence_weight = (base_influence * 0.3 +
                            intimacy_factor * 0.3 +
                            source_influence * 0.2 +
                            target_susceptibility * 0.2)

        # 添加随机波动
        random_factor = random.uniform(-0.1, 0.1)
        influence_weight += random_factor

        return max(0.01, min(0.5, influence_weight))

    def generate_agent(self, index: int) -> Dict:
        """生成单个Agent数据"""
        # 基础信息
        age_group = random.choice(self.age_groups)
        if age_group == '青年':
            age_exact = random.randint(18, 35)
        elif age_group == '中年':
            age_exact = random.randint(36, 60)
        else:  # 老年
            age_exact = random.randint(61, 85)

        # 生成坐标
        lat = random.uniform(self.coordinate_range['lat'][0], self.coordinate_range['lat'][1])
        lng = random.uniform(self.coordinate_range['lng'][0], self.coordinate_range['lng'][1])

        # 构建Agent数据
        agent = {
            "agent_id": f"{self.city}_{self.task_id[:8]}_{index:06d}",
            "name": self.fake.name(),
            "demographics": {
                "age_group": age_group,
                "age_exact": age_exact,
                "gender": random.choice(self.genders),
                "location": f"{self.city}_{random.choice(self.districts)}",
                "latitude": round(lat, 6),
                "longitude": round(lng, 6),
                "education": random.choices(
                    self.education_levels,
                    weights=[0.05, 0.1, 0.2, 0.15, 0.3, 0.15, 0.05]
                )[0],
                "occupation": random.choice(self.occupations),
                "income_level": random.choices(
                    self.income_levels,
                    weights=[0.3, 0.5, 0.2]
                )[0],
                "marital_status": random.choice(self.marital_statuses)
            },
            "personality": {
                "mbti": random.choice(self.mbti_types)
            },
            "interest_tags": random.sample(self.interest_tags, random.randint(3, 8)),
            "agent_tags": [],
            "opinions": [],
            "behavior_params": {
                "stubbornness": round(random.uniform(0.1, 0.8), 2),
                "expression_threshold": round(random.uniform(0.2, 0.7), 2),
                "base_trust_radius": round(random.uniform(0.1, 0.5), 2)
            },
            "state": {
                "activation_level": 0.0,
                "last_active_time": (datetime.now() -
                                     timedelta(days=random.randint(0, 30))).isoformat() + "Z"
            },
            "network": {
                "connections": []
            }
        }

        # 生成标签
        agent["agent_tags"] = agent["interest_tags"] + [
            agent["demographics"]["age_group"],
            agent["demographics"]["gender"],
            agent["demographics"]["occupation"],
            agent["demographics"]["location"].split("_")[-1],
            agent["demographics"]["education"],
            agent["demographics"]["income_level"],
            agent["personality"]["mbti"]
        ]

        return agent

    def generate_connections_for_agent(self, agent: Dict, all_agents: List[Dict],
                                       agent_dict: Dict[str, Dict], agent_ids: List[str]) -> List[Dict]:
        """为单个Agent生成连接"""
        agent_id = agent["agent_id"]

        # 确定连接数量
        if agent["personality"]["mbti"].startswith("E"):  # 外向型
            num_connections = random.randint(5, 12)
        elif agent["personality"]["mbti"].startswith("I"):  # 内向型
            num_connections = random.randint(3, 8)
        else:
            num_connections = random.randint(4, 10)

        # 调整连接数
        num_connections = max(settings.MIN_CONNECTIONS,
                              min(num_connections, settings.MAX_CONNECTIONS, len(all_agents) - 1))

        # 计算相似度
        similarities = []
        for other_id in agent_ids:
            if other_id == agent_id:
                continue

            other_agent = agent_dict[other_id]
            similarity = self.calculate_similarity_score(agent, other_agent)
            similarities.append((other_id, similarity))

        # 按相似度排序并选择
        similarities.sort(key=lambda x: x[1], reverse=True)
        candidate_count = min(num_connections * 2, len(similarities))
        candidates = similarities[:candidate_count]
        selected = random.sample(candidates, num_connections)

        connections = []
        for target_id, similarity in selected:
            target_agent = agent_dict[target_id]

            # 选择关系类型
            if similarity > 0.7:
                rel_probs = [0.3, 0.4, 0.1, 0.1, 0.05, 0.03, 0.02]
            elif similarity > 0.4:
                rel_probs = [0.1, 0.2, 0.3, 0.2, 0.1, 0.05, 0.05]
            else:
                rel_probs = [0.05, 0.1, 0.2, 0.3, 0.15, 0.1, 0.1]

            relationship_type = random.choices(list(self.relationship_types.keys()),
                                               weights=rel_probs)[0]

            # 计算亲密度
            intimacy = self.calculate_connection_intimacy(agent, target_agent,
                                                          relationship_type, similarity)

            # 计算影响权重
            influence_weight = self.calculate_influence_weight(agent, target_agent,
                                                               relationship_type, intimacy)

            # 生成最后交互时间
            if intimacy > 0.7:
                days_ago = random.randint(0, 7)
            elif intimacy > 0.4:
                days_ago = random.randint(0, 30)
            else:
                days_ago = random.randint(0, 90)

            last_interaction = (datetime.now() -
                                timedelta(days=days_ago)).isoformat() + "Z"

            connections.append({
                "source_id": agent_id,
                "target_id": target_id,
                "intimacy": round(intimacy, 3),
                "influence_weight": round(influence_weight, 3),
                "relationship_type": relationship_type,
                "last_interaction": last_interaction
            })

        return connections

    def generate_population(self, agent_count: int, seed: int = None) -> Tuple[List[Dict], List[Dict], Dict]:
        """生成人口数据"""
        if seed:
            random.seed(seed)
            np.random.seed(seed)

        logger.info(f"开始生成 {agent_count} 个Agent数据...")

        # 生成Agent
        self.agents = []
        for i in range(agent_count):
            agent = self.generate_agent(i)
            self.agents.append(agent)

        # 创建Agent字典
        agent_dict = {agent["agent_id"]: agent for agent in self.agents}
        agent_ids = list(agent_dict.keys())

        # 生成连接
        self.connections = []
        for agent in self.agents:
            connections = self.generate_connections_for_agent(agent, self.agents,
                                                              agent_dict, agent_ids)
            self.connections.extend(connections)

            # 更新Agent的网络连接
            agent_connections = []
            for conn in connections:
                agent_connections.append({
                    "target_id": conn["target_id"],
                    "intimacy": conn["intimacy"],
                    "influence_weight": conn["influence_weight"],
                    "relationship_type": conn["relationship_type"],
                    "last_interaction": conn["last_interaction"]
                })
            agent["network"]["connections"] = agent_connections

        # 生成统计信息
        self.generate_statistics()

        logger.info(f"✅ 生成完成: {len(self.agents)} 个Agent, {len(self.connections)} 条连接")

        return self.agents, self.connections, self.statistics

    def generate_statistics(self):
        """生成统计数据"""
        intimacy_values = [conn['intimacy'] for conn in self.connections]
        influence_values = [conn['influence_weight'] for conn in self.connections]

        # 关系类型统计
        relationship_counts = {}
        for conn in self.connections:
            rel_type = conn['relationship_type']
            relationship_counts[rel_type] = relationship_counts.get(rel_type, 0) + 1

        # 人口统计
        age_groups = {}
        genders = {}
        occupations = {}
        education_levels = {}

        for agent in self.agents:
            # 年龄组
            age_group = agent['demographics']['age_group']
            age_groups[age_group] = age_groups.get(age_group, 0) + 1

            # 性别
            gender = agent['demographics']['gender']
            genders[gender] = genders.get(gender, 0) + 1

            # 职业
            occupation = agent['demographics']['occupation']
            occupations[occupation] = occupations.get(occupation, 0) + 1

            # 教育
            education = agent['demographics']['education']
            education_levels[education] = education_levels.get(education, 0) + 1

        self.statistics = {
            "population_size": len(self.agents),
            "total_connections": len(self.connections),
            "avg_connections_per_agent": len(self.connections) / len(self.agents) if self.agents else 0,
            "intimacy_stats": {
                "min": min(intimacy_values) if intimacy_values else 0,
                "max": max(intimacy_values) if intimacy_values else 0,
                "mean": np.mean(intimacy_values) if intimacy_values else 0,
                "std": np.std(intimacy_values) if intimacy_values else 0
            },
            "influence_stats": {
                "min": min(influence_values) if influence_values else 0,
                "max": max(influence_values) if influence_values else 0,
                "mean": np.mean(influence_values) if influence_values else 0,
                "std": np.std(influence_values) if influence_values else 0
            },
            "relationship_distribution": relationship_counts,
            "age_distribution": age_groups,
            "gender_distribution": genders,
            "occupation_distribution": dict(sorted(occupations.items(),
                                                   key=lambda x: x[1], reverse=True)[:10]),
            "education_distribution": education_levels,
            "city": self.city,
            "generated_at": datetime.now().isoformat()
        }

        return self.statistics

    def save_to_json(self, filepath: str) -> bool:
        """保存数据到JSON文件"""
        try:
            data = {
                "metadata": {
                    "task_id": self.task_id,
                    "city": self.city,
                    "agent_count": len(self.agents),
                    "generated_at": datetime.now().isoformat()
                },
                "agents": self.agents,
                "connections": self.connections,
                "statistics": self.statistics
            }

            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            logger.info(f"✅ 数据已保存到 {filepath}")
            return True

        except Exception as e:
            logger.error(f"❌ 保存JSON文件失败: {e}")
            return False

    async def save_to_neo4j_async(self) -> bool:
        """异步保存到Neo4j"""
        try:
            # 保存Agent
            agents_for_neo4j = []
            for agent in self.agents:
                agent_data = {
                    "agent_id": agent["agent_id"],
                    "name": agent["name"],
                    "demographics": agent["demographics"],
                    "personality": agent["personality"],
                    "interest_tags": json.dumps(agent["interest_tags"], ensure_ascii=False),
                    "agent_tags": json.dumps(agent["agent_tags"], ensure_ascii=False),
                    "behavior_params": agent["behavior_params"],
                    "state": agent["state"]
                }
                agents_for_neo4j.append(agent_data)

            # 在单独的线程中执行数据库操作
            loop = asyncio.get_event_loop()
            with ThreadPoolExecutor() as pool:
                # 保存Agent
                agent_success = await loop.run_in_executor(
                    pool, database.save_agents, agents_for_neo4j, self.task_id
                )

                if not agent_success:
                    return False

                # 保存连接
                connection_success = await loop.run_in_executor(
                    pool, database.save_connections, self.connections, self.task_id
                )

                if not connection_success:
                    return False

            return True

        except Exception as e:
            logger.error(f"保存到Neo4j失败: {e}")
            return False