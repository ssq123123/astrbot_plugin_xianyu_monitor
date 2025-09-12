"""
闲鱼智能监控系统 AstrBot 插件（修复版）
支持多关键词独立价格配置，实时推送符合条件的商品信息
"""

import asyncio
import json
import os
import re
import time
import hashlib
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Any

try:
    import aiohttp
    AIOHTTP_AVAILABLE = True
except ImportError:
    AIOHTTP_AVAILABLE = False

try:
    from astrbot.api.event import filter, AstrMessageEvent, EventMessageType
    from astrbot.api.star import Context, Star, register
    from astrbot.api import logger
    from astrbot.api.event import MessageChain
    import astrbot.api.message_components as Comp
    ASTRBOT_AVAILABLE = True
except ImportError:
    ASTRBOT_AVAILABLE = False

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.drawing.image import Image as ExcelImage
    from openpyxl.utils import get_column_letter
    EXCEL_AVAILABLE = True
except ImportError:
    EXCEL_AVAILABLE = False

try:
    from PIL import Image as PILImage
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# 如果在非AstrBot环境中运行，创建模拟类
if not ASTRBOT_AVAILABLE:
    class MockLogger:
        def info(self, msg): print(f"INFO: {msg}")
        def error(self, msg): print(f"ERROR: {msg}")
        def warning(self, msg): print(f"WARNING: {msg}")
    
    logger = MockLogger()
    
    def register(*args):
        def decorator(cls):
            return cls
        return decorator

# 导入本地模块
try:
    from .monitor_core import XianyuMonitorCore
    from .utils import MonitorUtils
except ImportError:
    # 如果相对导入失败，尝试绝对导入
    try:
        from monitor_core import XianyuMonitorCore
        from utils import MonitorUtils
    except ImportError:
        logger.warning("无法导入监控核心模块，某些功能可能不可用")
        XianyuMonitorCore = None
        MonitorUtils = None


@register(
    "xianyu_monitor", 
    "苏世奇", 
    "闲鱼智能监控系统 - 支持多关键词独立价格配置，实时推送符合条件的商品", 
    "1.0.0", 
    "https://github.com/your-repo/astrbot_plugin_xianyu_monitor"
)
class XianyuMonitorPlugin:
    """闲鱼智能监控系统插件"""
    
    def __init__(self, context=None):
        # 常量配置
        self.API_URL = "https://h5api.m.goofish.com/h5/mtop.taobao.idlemtopsearch.pc.search/1.0/"
        self.APP_KEY = "34839810"
        self.USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36 Edg/134.0.0.0"
        
        # 数据存储目录
        if context:
            self.data_dir = os.path.join(context.data_dir, "xianyu_monitor")
            self.context = context
        else:
            self.data_dir = os.path.join(os.getcwd(), "xianyu_monitor_data")
            self.context = None
        
        if not os.path.exists(self.data_dir):
            os.makedirs(self.data_dir)
        
        # 图片存储目录
        self.image_dir = os.path.join(self.data_dir, "images")
        if not os.path.exists(self.image_dir):
            os.makedirs(self.image_dir)
        
        # 用户数据管理
        self.user_configs: Dict[str, Dict] = {}
        self.config_states: Dict[str, Dict] = {}
        self.user_sessions: Dict[str, Dict] = {}
        self.monitor_tasks: Dict[str, asyncio.Task] = {}
        self.found_items: Dict[str, Dict[str, Set]] = {}
        
        # 初始化监控核心
        if XianyuMonitorCore:
            self.monitor_core = XianyuMonitorCore()
        else:
            self.monitor_core = None
            logger.warning("监控核心模块未安装，部分功能不可用")
        
        # 文件路径
        self.config_file = os.path.join(self.data_dir, "user_configs.json")
        self.found_items_file = os.path.join(self.data_dir, "found_items.json")
        
        # 加载数据
        self._load_user_data()
        
        logger.info("闲鱼监控插件初始化完成")
    
    async def terminate(self):
        """插件停止时的清理工作"""
        for user_id, task in self.monitor_tasks.items():
            if not task.done():
                task.cancel()
                logger.info(f"已停止用户 {user_id} 的监控任务")
        
        self._save_user_data()
        logger.info("闲鱼监控插件已停止")
    
    def _load_user_data(self):
        """加载用户数据"""
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    self.user_configs = json.load(f)
                logger.info(f"已加载 {len(self.user_configs)} 个用户配置")
            
            if os.path.exists(self.found_items_file):
                with open(self.found_items_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for user_id, keywords in data.items():
                        self.found_items[user_id] = {}
                        for keyword, item_list in keywords.items():
                            self.found_items[user_id][keyword] = set(item_list)
                logger.info(f"已加载 {len(self.found_items)} 个用户的历史记录")
        
        except Exception as e:
            logger.error(f"加载用户数据失败: {e}")
    
    def _save_user_data(self):
        """保存用户数据"""
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(self.user_configs, f, ensure_ascii=False, indent=2)
            
            found_items_serializable = {}
            for user_id, keywords in self.found_items.items():
                found_items_serializable[user_id] = {}
                for keyword, item_set in keywords.items():
                    found_items_serializable[user_id][keyword] = list(item_set)
            
            with open(self.found_items_file, 'w', encoding='utf-8') as f:
                json.dump(found_items_serializable, f, ensure_ascii=False, indent=2)
            
        except Exception as e:
            logger.error(f"保存用户数据失败: {e}")
    
    # 如果在AstrBot环境中，使用装饰器
    if ASTRBOT_AVAILABLE:
        @filter.command("xianyu")
        async def start_config(self, event: AstrMessageEvent):
            """开始配置闲鱼监控"""
            user_id = event.get_sender_id()
            
            if user_id in self.monitor_tasks and not self.monitor_tasks[user_id].done():
                return event.plain_result(
                    "🔍 您的监控任务正在运行中\n\n"
                    "📊 发送'状态'查看监控状态\n"
                    "⏸️ 发送'停止'停止监控\n"
                    "🔄 发送'重新配置'重新设置"
                )
            
            # 初始化配置状态
            self.config_states[user_id] = {
                'step': 'welcome',
                'config': {
                    'keywords': {},
                    'global_settings': {
                        'pages': 3,
                        'interval': 300
                    }
                },
                'session_origin': event.unified_msg_origin,
                'current_keyword': None
            }
            
            welcome_msg = (
                "👋 欢迎使用闲鱼智能监控系统！\n\n"
                "📋 配置向导将引导您完成以下设置：\n"
                "🔍 第1步：添加监控关键词（最多5个）\n"
                "💰 第2步：为每个关键词设置价格区间\n"
                "🚨 第3步：为每个关键词设置低价预警\n"
                "📄 第4步：设置监控页数\n"
                "⏰ 第5步：设置监控间隔\n\n"
                "💡 每个关键词都可以设置独立的价格配置\n"
                "适合不同商品类别的价格差异\n\n"
                "准备好了吗？发送'开始配置'继续"
            )
            
            return event.plain_result(welcome_msg)
        
        @filter.event_message_type(EventMessageType.ALL)
        async def handle_all_messages(self, event: AstrMessageEvent):
            """处理所有消息"""
            user_id = event.get_sender_id()
            message_text = event.message_str.strip()
            
            # 更新用户会话时间
            if user_id in self.user_sessions:
                self.user_sessions[user_id]['last_interaction'] = datetime.now()
            
            # 处理配置流程
            if user_id in self.config_states:
                return await self._handle_config_flow(event, user_id, message_text)
            
            # 处理其他指令
            return await self._handle_general_commands(event, user_id, message_text)
    
    async def _handle_config_flow(self, event, user_id: str, message: str):
        """处理配置流程"""
        config_state = self.config_states[user_id]
        step = config_state['step']
        
        if step == 'welcome' and message == '开始配置':
            return await self._start_keyword_config(event, user_id)
        elif step == 'adding_keywords':
            if message.startswith('添加 '):
                return await self._handle_add_keyword(event, user_id, message)
            elif message == '完成':
                return await self._finish_keyword_config(event, user_id)
            else:
                return await self._show_keyword_help(event)
        elif step == 'keyword_price':
            return await self._handle_keyword_price_config(event, user_id, message)
        elif step == 'keyword_alert':
            return await self._handle_keyword_alert_config(event, user_id, message)
        elif step == 'pages':
            return await self._handle_pages_config(event, user_id, message)
        elif step == 'interval':
            return await self._handle_interval_config(event, user_id, message)
        elif step == 'confirm':
            return await self._handle_final_confirmation(event, user_id, message)
    
    async def _handle_general_commands(self, event, user_id: str, message: str):
        """处理一般指令"""
        if message in ['状态', 'status']:
            return await self._show_monitor_status(event, user_id)
        elif message in ['停止', 'stop']:
            return await self._stop_monitor(event, user_id)
        elif message in ['重新配置', 'reconfig']:
            return await self._restart_config(event, user_id)
        elif message in ['帮助', 'help']:
            return await self._show_help(event)
        elif message in ['继续', '保持连接', 'keep']:
            return await self._handle_keepalive(event, user_id)
    
    # 其他方法保持不变，但移除async generator语法...
    
    async def _start_keyword_config(self, event, user_id: str):
        """开始关键词配置"""
        self.config_states[user_id]['step'] = 'adding_keywords'
        
        response = (
            "📝 第1步：添加监控关键词\n\n"
            "🔍 请逐个添加要监控的关键词（最多5个）\n"
            "每个关键词将独立配置价格区间和预警\n\n"
            "发送格式：添加 [关键词]\n"
            "例如：添加 iPhone14\n\n"
            "💡 建议使用具体的产品名称，便于精确匹配\n"
            "📱 常见示例：iPhone14、小米13、华为P60、iPad Pro"
        )
        
        if ASTRBOT_AVAILABLE:
            return event.plain_result(response)
        else:
            print(response)
    
    async def _show_help(self, event):
        """显示帮助信息"""
        try:
            if MonitorUtils:
                help_msg = MonitorUtils.get_help_message()
            else:
                # 简化版本帮助
                help_msg = (
                    "💡 闲鱼智能监控系统帮助\n\n"
                    "🚀 快速开始：\n"
                    "• 发送 /xianyu 开始配置\n\n"
                    "📞 常用指令：\n"
                    "• 发送'状态' - 查看监控状态\n"
                    "• 发送'停止' - 停止监控\n"
                    "• 发送'重新配置' - 重新设置\n"
                    "• 发送'继续' - 保持48小时连接"
                )
            
            if ASTRBOT_AVAILABLE:
                return event.plain_result(help_msg)
            else:
                print(help_msg)
                
        except Exception as e:
            logger.error(f"显示帮助信息失败: {e}")
            error_msg = "❌ 获取帮助信息失败，请联系管理员"
            if ASTRBOT_AVAILABLE:
                return event.plain_result(error_msg)
            else:
                print(error_msg)
    
    # 简化其他方法实现，避免语法错误
    async def _handle_add_keyword(self, event, user_id: str, message: str):
        """处理添加关键词"""
        keyword = message[3:].strip()
        
        if not keyword:
            response = "❌ 关键词不能为空"
        else:
            config_state = self.config_states[user_id]
            keywords = config_state['config']['keywords']
            
            if len(keywords) >= 5:
                response = "❌ 最多只能添加5个关键词"
            elif keyword in keywords:
                response = f"❌ 关键词'{keyword}'已存在"
            else:
                # 添加关键词
                priority = len(keywords) + 1
                keywords[keyword] = {'priority': priority, 'enabled': True}
                config_state['current_keyword'] = keyword
                config_state['step'] = 'keyword_price'
                
                response = (
                    f"✅ 已添加关键词：{keyword}\n\n"
                    f"💰 为'{keyword}'设置价格区间\n\n"
                    "发送格式：价格 [最低价] [最高价]\n"
                    "例如：价格 3500 6000"
                )
        
        if ASTRBOT_AVAILABLE:
            return event.plain_result(response)
        else:
            print(response)
    
    async def _show_monitor_status(self, event, user_id: str):
        """显示监控状态"""
        if user_id not in self.user_configs:
            response = (
                "❌ 您还没有配置监控系统\n"
                "发送 /xianyu 开始配置"
            )
        else:
            # 简化状态显示
            is_running = user_id in self.monitor_tasks and not self.monitor_tasks[user_id].done()
            if is_running:
                response = "🔍 监控状态：运行中\n\n发送'停止'可以停止监控"
            else:
                response = "⏸️ 监控状态：已停止\n\n发送 /xianyu 重新配置"
        
        if ASTRBOT_AVAILABLE:
            return event.plain_result(response)
        else:
            print(response)
    
    async def _stop_monitor(self, event, user_id: str):
        """停止监控"""
        try:
            if user_id in self.monitor_tasks:
                task = self.monitor_tasks[user_id]
                if not task.done():
                    task.cancel()
                del self.monitor_tasks[user_id]
                
                # 获取统计信息
                if user_id in self.user_sessions:
                    session_info = self.user_sessions[user_id]
                    duration = datetime.now() - session_info['start_time']
                    hours = int(duration.total_seconds() // 3600)
                    minutes = int((duration.total_seconds() % 3600) // 60)
                    total_items = session_info['items_sent_count']
                    total_alerts = session_info['alert_items_count']
                    
                    # 清理会话数据
                    del self.user_sessions[user_id]
                    
                    response = (
                        "⏹️ 监控已停止\n\n"
                        "📊 本次监控统计：\n"
                        f"⏰ 运行时长：{hours}小时{minutes}分钟\n"
                        f"📦 推送商品：{total_items}个\n"
                        f"🚨 低价预警：{total_alerts}个\n\n"
                        "🔄 重新启动：发送 /xianyu"
                    )
                else:
                    response = "⏹️ 监控已停止"
                
                logger.info(f"用户 {user_id} 手动停止监控")
            else:
                response = "❌ 没有运行中的监控任务"
            
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
                
        except Exception as e:
            logger.error(f"停止监控失败: {e}")
            error_msg = "❌ 停止监控失败，请稍后再试"
            if ASTRBOT_AVAILABLE:
                return event.plain_result(error_msg)
            else:
                print(error_msg)
    
    def _load_default_cookie(self) -> str:
        """加载默认Cookie（从配置文件中读取）"""
        # 尝试多个可能的Cookie文件位置
        cookie_files = [
            os.path.join(os.path.dirname(self.data_dir), "xianyu_cookie.json"),
            os.path.join(self.data_dir, "cookie_config.json"),
            os.path.join(os.getcwd(), "xianyu_cookie.json"),
            os.path.join(os.getcwd(), "cookie_config.json")
        ]
        
        for cookie_file in cookie_files:
            try:
                if os.path.exists(cookie_file):
                    with open(cookie_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        cookie = data.get('cookie', '')
                        if cookie:
                            logger.info(f"已加载 Cookie 配置: {os.path.basename(cookie_file)}")
                            return cookie
            except Exception as e:
                logger.warning(f"加载 Cookie 文件 {cookie_file} 失败: {e}")
        
        logger.error("未找到有效的 Cookie 配置文件！")
        return ""
    async def _handle_keyword_price_config(self, event, user_id: str, message: str):
        """处理关键词价格配置"""
        if not message.startswith('价格 '):
            response = (
                "❌ 格式错误，请使用：价格 [最低价] [最高价]\n"
                "例如：价格 3500 6000"
            )
        else:
            try:
                parts = message[3:].split()
                if len(parts) != 2:
                    raise ValueError()
                min_price, max_price = int(parts[0]), int(parts[1])
                if min_price >= max_price:
                    raise ValueError()
                
                config_state = self.config_states[user_id]
                current_keyword = config_state['current_keyword']
                
                # 保存价格区间
                config_state['config']['keywords'][current_keyword]['price_range'] = (min_price, max_price)
                config_state['step'] = 'keyword_alert'
                
                # 计算建议预警价格
                suggested_alert = int(min_price * 1.2)
                
                response = (
                    f"✅ {current_keyword} 价格区间：{min_price}-{max_price}元\n\n"
                    f"🚨 为\"{current_keyword}\"设置低价预警（可选）\n\n"
                    f"💡 建议设置{suggested_alert}元以下作为低价预警\n"
                    "发送格式：预警 [价格] 或 跳过\n"
                    f"例如：预警 {suggested_alert}"
                )
            except:
                response = "❌ 价格格式错误，请输入有效的数字"
        
        if ASTRBOT_AVAILABLE:
            return event.plain_result(response)
        else:
            print(response)
    
    async def _handle_keyword_alert_config(self, event, user_id: str, message: str):
        """处理关键词预警配置"""
        config_state = self.config_states[user_id]
        current_keyword = config_state['current_keyword']
        
        if message == '跳过':
            # 不设置预警
            response = f"✅ {current_keyword} 低价预警：未设置"
        elif message.startswith('预警 '):
            try:
                alert_price = int(message[3:].strip())
                config_state['config']['keywords'][current_keyword]['alert_price'] = alert_price
                response = f"✅ {current_keyword} 低价预警：低于{alert_price}元"
            except:
                response = "❌ 预警价格格式错误，请输入有效数字"
                if ASTRBOT_AVAILABLE:
                    return event.plain_result(response)
                else:
                    print(response)
                    return
        else:
            response = (
                "❌ 格式错误，请使用：预警 [价格] 或 跳过\n"
                "例如：预警 2500"
            )
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
                return
        
        # 显示当前关键词配置完成
        keyword_config = config_state['config']['keywords'][current_keyword]
        price_range = keyword_config['price_range']
        alert_text = f"低于{keyword_config.get('alert_price', '未设置')}元" if 'alert_price' in keyword_config else "未设置"
        
        # 返回添加关键词模式
        config_state['step'] = 'adding_keywords'
        config_state['current_keyword'] = None
        
        # 获取所有关键词摘要
        keywords_summary = self._get_keywords_summary(config_state['config']['keywords'])
        
        full_response = (
            f"{response}\n\n"
            f"📝 {current_keyword} 配置完成：\n"
            f"💰 价格区间：{price_range[0]}-{price_range[1]}元\n"
            f"🚨 低价预警：{alert_text}\n\n"
            f"{keywords_summary}\n\n"
            "🔍 继续添加关键词或完成配置：\n"
            "• 添加关键词：添加 [关键词]\n"
            "• 完成配置：完成"
        )
        
        if ASTRBOT_AVAILABLE:
            return event.plain_result(full_response)
        else:
            print(full_response)
    
    def _get_keywords_summary(self, keywords: Dict) -> str:
        """获取关键词配置摘要"""
        if not keywords:
            return "📝 当前配置：未设置关键词"
        
        summary = "📝 当前配置：\n"
        sorted_keywords = sorted(keywords.items(), key=lambda x: x[1]['priority'])
        
        for i, (keyword, config) in enumerate(sorted_keywords, 1):
            price_range = config.get('price_range')
            alert_price = config.get('alert_price')
            
            if price_range:
                price_text = f"{price_range[0]}-{price_range[1]}元"
                alert_text = f", 预警{alert_price}元" if alert_price else ""
                summary += f"{i}️⃣ {keyword}: {price_text}{alert_text}\n"
            else:
                summary += f"{i}️⃣ {keyword}: 未完成配置\n"
        
        return summary
    
    async def _finish_keyword_config(self, event, user_id: str):
        """结束关键词配置，开始页数配置"""
        config_state = self.config_states[user_id]
        keywords = config_state['config']['keywords']
        
        if not keywords:
            response = "❌ 请至少添加一个关键词"
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
                return
        
        # 检查是否有未完成配置的关键词
        incomplete_keywords = [k for k, v in keywords.items() if 'price_range' not in v]
        if incomplete_keywords:
            response = (
                f"❌ 以下关键词配置不完整：{', '.join(incomplete_keywords)}\n"
                "请先完成配置或重新开始"
            )
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
                return
        
        config_state['step'] = 'pages'
        
        keywords_count = len(keywords)
        keywords_summary = self._get_keywords_summary(keywords)
        
        response = (
            "✅ 关键词配置完成！\n\n"
            f"📝 已配置 {keywords_count} 个关键词：\n"
            f"{keywords_summary}\n\n"
            "📝 第4步：设置监控页数\n\n"
            "📄 每页包含30个商品，页数越多覆盖越全面\n"
            "此设置对所有关键词生效\n\n"
            "📊 页数说明：\n"
            "• 1页 = 30个商品（最新发布）\n"
            "• 3页 = 90个商品（推荐）\n"
            "• 5页 = 150个商品（全面覆盖）\n"
            "• 10页 = 300个商品（最大值）\n\n"
            "发送格式：页数 [数量]\n"
            "例如：页数 3"
        )
        
        if ASTRBOT_AVAILABLE:
            return event.plain_result(response)
        else:
            print(response)
    
    async def _handle_pages_config(self, event, user_id: str, message: str):
        """处理监控页数配置"""
        if not message.startswith('页数 '):
            response = (
                "❌ 格式错误，请使用：页数 [数量]\n"
                "例如：页数 3\n\n"
                "📊 页数说明：\n"
                "• 1页 = 30个商品\n"
                "• 3页 = 90个商品（推荐）\n"
                "• 5页 = 150个商品\n"
                "• 10页 = 300个商品（最大值）"
            )
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
                return
        
        try:
            pages = int(message[3:].strip())
            if pages < 1 or pages > 10:
                raise ValueError()
        except:
            response = (
                "❌ 页数必须是1-10之间的数字\n\n"
                "💡 建议：\n"
                "• 新手用户：1-3页\n"
                "• 深度监控：5-10页"
            )
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
                return
        
        config_state = self.config_states[user_id]
        config_state['config']['global_settings']['pages'] = pages
        config_state['step'] = 'interval'
        
        keywords_count = len(config_state['config']['keywords'])
        total_items = pages * 30 * keywords_count
        
        # 预估搜索时间
        estimated_time = self._estimate_search_time(keywords_count, pages)
        
        response = (
            f"✅ 已设置监控页数：{pages}页（每个关键词监控{pages * 30}个商品）\n\n"
            f"📊 预计每轮搜索：\n"
        )
        
        # 显示每个关键词的搜索量
        keywords = config_state['config']['keywords']
        for keyword in sorted(keywords.keys()):
            response += f"🔍 {keyword}: {pages * 30}个商品\n"
        
        response += (
            f"📈 总计：{total_items}个商品/轮\n"
            f"⏳ 预计耗时：约{estimated_time}秒\n\n"
            "📝 第5步：设置监控间隔\n\n"
            "⏰ 每隔多长时间执行一次监控\n"
            "格式：间隔 [秒数]\n\n"
            "⏱️ 间隔建议：\n"
            "• 60秒 = 1分钟（频繁监控）\n"
            "• 300秒 = 5分钟（平衡模式，推荐）\n"
            "• 600秒 = 10分钟（省资源）\n"
            "• 1800秒 = 30分钟（轻度监控）\n\n"
            "💡 提示：间隔越短越及时，但消耗更多资源\n\n"
            "例如：间隔 300"
        )
        
        if ASTRBOT_AVAILABLE:
            return event.plain_result(response)
        else:
            print(response)
    
    def _estimate_search_time(self, keywords_count: int, pages: int) -> int:
        """预估搜索时间"""
        # 基础计算：每页约3秒，关键词间1秒延迟，页面间0.5秒延迟
        base_time = keywords_count * pages * 3  # 每页3秒
        keyword_delay = keywords_count * 1      # 关键词间延迟
        page_delay = keywords_count * (pages - 1) * 0.5  # 页面间延迟
        
        total_time = base_time + keyword_delay + page_delay
        return int(total_time)
    
    async def _handle_interval_config(self, event, user_id: str, message: str):
        """处理监控间隔配置"""
        if not message.startswith('间隔 '):
            response = (
                "❌ 格式错误，请使用：间隔 [秒数]\n"
                "例如：间隔 300（5分钟）"
            )
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
                return
        
        try:
            interval = int(message[3:].strip())
            if interval < 30:
                raise ValueError("间隔过短")
        except:
            response = (
                "❌ 间隔必须是大于30的数字（秒）\n\n"
                "💡 建议设置：\n"
                "• 频繁监控：60-300秒\n"
                "• 正常监控：300-600秒\n"
                "• 轻度监控：600-1800秒"
            )
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
                return
        
        config_state = self.config_states[user_id]
        config_state['config']['global_settings']['interval'] = interval
        config_state['step'] = 'confirm'
        
        # 显示最终配置确认
        await self._show_final_confirmation(event, user_id)
    
    async def _show_final_confirmation(self, event, user_id: str):
        """显示最终配置确认"""
        config = self.config_states[user_id]['config']
        
        keywords = config['keywords']
        pages = config['global_settings']['pages']
        interval = config['global_settings']['interval']
        
        keywords_count = len(keywords)
        total_items_per_round = pages * 30 * keywords_count
        rounds_per_hour = 3600 // interval
        rounds_per_day = 24 * rounds_per_hour
        estimated_time = self._estimate_search_time(keywords_count, pages)
        
        # 构建关键词配置显示
        keywords_display = ""
        sorted_keywords = sorted(keywords.items(), key=lambda x: x[1]['priority'])
        
        for i, (keyword, keyword_config) in enumerate(sorted_keywords, 1):
            price_range = keyword_config['price_range']
            alert_price = keyword_config.get('alert_price')
            
            alert_text = f"🚨 低价预警：低于{alert_price}元" if alert_price else "🚨 低价预警：未设置"
            
            keywords_display += (
                f"{i}️⃣ {keyword}\n"
                f"   💰 价格区间：{price_range[0]}-{price_range[1]}元\n"
                f"   {alert_text}\n\n"
            )
        
        confirmation_msg = (
            "✅ 配置完成！请确认您的设置：\n\n"
            "📝 监控配置摘要：\n"
            f"🔍 关键词配置：\n\n"
            f"{keywords_display}"
            "⚙️ 通用设置：\n"
            f"📄 监控页数：{pages}页/关键词（{pages * 30}个商品）\n"
            f"⏰ 监控间隔：{interval}秒（{interval // 60}分钟）\n\n"
            f"📊 预计工作量：\n"
            f"• 每轮搜索：{total_items_per_round}个商品\n"
            f"• 每小时搜索：{rounds_per_hour}轮\n"
            f"• 每天搜索：{rounds_per_day}轮\n\n"
            f"⏳ 预计每轮耗时：约{estimated_time}秒\n\n"
            "✅ 确认无误请发送：开始监控\n"
            "🔄 需要修改请发送：重新配置"
        )
        
        if ASTRBOT_AVAILABLE:
            return event.plain_result(confirmation_msg)
        else:
            print(confirmation_msg)
    
    async def _handle_final_confirmation(self, event, user_id: str, message: str):
        """处理最终确认"""
        if message == '开始监控':
            await self._start_monitoring(event, user_id)
        elif message == '重新配置':
            await self._restart_config(event, user_id)
        else:
            response = (
                "请选择：\n"
                "• 开始监控：开始监控\n"
                "• 修改配置：重新配置"
            )
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
    
    async def _start_monitoring(self, event, user_id: str):
        """开始监控"""
        # 保存用户配置
        config_state = self.config_states[user_id]
        self.user_configs[user_id] = config_state['config']
        
        # 初始化用户会话信息
        self.user_sessions[user_id] = {
            'session_origin': config_state['session_origin'],
            'last_interaction': datetime.now(),
            'items_sent_count': 0,
            'start_time': datetime.now(),
            'alert_items_count': 0,
            'keepalive_sent': False
        }
        
        # 初始化已发现商品记录
        if user_id not in self.found_items:
            self.found_items[user_id] = {}
        
        for keyword in self.user_configs[user_id]['keywords'].keys():
            if keyword not in self.found_items[user_id]:
                self.found_items[user_id][keyword] = set()
        
        # 设置监控核心的Cookie
        if self.monitor_core:
            cookie = self._load_default_cookie()
            if cookie:
                self.monitor_core.set_cookie(cookie)
            else:
                response = (
                    "⚠️ 警告：未找到有效的Cookie配置！\n\n"
                    "请确保在以下位置之一创建 cookie 配置文件：\n"
                    "• xianyu_cookie.json\n"
                    "• cookie_config.json\n\n"
                    "监控功能可能无法正常工作。"
                )
                if ASTRBOT_AVAILABLE:
                    return event.plain_result(response)
                else:
                    print(response)
                    return
        
        # 启动监控任务
        if self.monitor_core:
            task = asyncio.create_task(self._monitor_loop_for_user(user_id))
            self.monitor_tasks[user_id] = task
        
        # 清除配置状态
        del self.config_states[user_id]
        
        # 保存数据
        self._save_user_data()
        
        # 发送启动成功消息
        keywords_list = list(self.user_configs[user_id]['keywords'].keys())
        interval = self.user_configs[user_id]['global_settings']['interval']
        pages = self.user_configs[user_id]['global_settings']['pages']
        
        start_msg = (
            "🚀 监控系统已启动！\n\n"
            "✅ 系统状态：\n"
            "📡 监控状态：运行中\n"
            f"🎯 目标关键词：{len(keywords_list)}个\n"
            f"📊 预计覆盖：{len(keywords_list) * pages * 30}个商品/轮\n"
            f"⏰ 监控间隔：{interval // 60}分钟\n"
            "📱 推送模式：实时推送\n\n"
            "💡 使用提示：\n"
            "• 我会实时推送符合条件的商品\n"
            "• 低价预警商品会立即推送\n"
            "• 为保持48小时连接，请定期互动\n\n"
            "📞 管理指令：\n"
            "• 发送“状态”查看监控状态\n"
            "• 发送“停止”停止监控\n"
            "• 发送“重新配置”重新设置"
        )
        
        if ASTRBOT_AVAILABLE:
            return event.plain_result(start_msg)
        else:
            print(start_msg)
        
        logger.info(f"用户 {user_id} 开始监控，关键词: {keywords_list}")
    
    async def _restart_config(self, event, user_id: str):
        """重新配置"""
        try:
            # 停止当前监控任务
            if user_id in self.monitor_tasks:
                task = self.monitor_tasks[user_id]
                if not task.done():
                    task.cancel()
                del self.monitor_tasks[user_id]
            
            # 清理会话数据
            if user_id in self.user_sessions:
                del self.user_sessions[user_id]
            
            # 重新初始化配置状态
            self.config_states[user_id] = {
                'step': 'welcome',
                'config': {
                    'keywords': {},
                    'global_settings': {
                        'pages': 3,
                        'interval': 300
                    }
                },
                'session_origin': event.unified_msg_origin,
                'current_keyword': None
            }
            
            response = (
                "🔄 已重置配置，重新开始配置向导\n\n"
                "📋 配置向导将引导您完成以下设置：\n"
                "🔍 第1步：添加监控关键词（最多5个）\n"
                "💰 第2步：为每个关键词设置价格区间\n"
                "🚨 第3步：为每个关键词设置低价预警\n"
                "📄 第4步：设置监控页数\n"
                "⏰ 第5步：设置监控间隔\n\n"
                "💡 每个关键词都可以设置独立的价格配置\n"
                "适合不同商品类别的价格差异\n\n"
                "准备好了吗？发送“开始配置”继续"
            )
            
            if ASTRBOT_AVAILABLE:
                return event.plain_result(response)
            else:
                print(response)
            
            logger.info(f"用户 {user_id} 重新开始配置")
            
        except Exception as e:
            logger.error(f"重新配置失败: {e}")
            error_msg = "❌ 重新配置失败，请稍后再试"
            if ASTRBOT_AVAILABLE:
                return event.plain_result(error_msg)
            else:
                print(error_msg)
    
    async def _handle_keepalive(self, event, user_id: str):
        """处理保活"""
        # 重置keepalive标记
        if user_id in self.user_sessions:
            self.user_sessions[user_id]['keepalive_sent'] = False
            self.user_sessions[user_id]['last_interaction'] = datetime.now()
        
        response = "✅ 对话窗口已重新激活！48小时推送窗口已延长。"
        if ASTRBOT_AVAILABLE:
            return event.plain_result(response)
        else:
            print(response)
    
    async def _show_keyword_help(self, event):
        """显示关键词帮助"""
        response = (
            "🔍 关键词设置帮助：\n\n"
            "• 关键词用于搜索商品\n"
            "• 最多设置5个关键词\n"
            "• 按优先级排序（第一个优先级最高）\n"
            "• 建议使用具体的产品名称\n\n"
            "格式：添加 [关键词]\n"
            "例如：添加 iPhone14\n\n"
            "完成所有关键词后发送：完成"
        )
        if ASTRBOT_AVAILABLE:
            return event.plain_result(response)
        else:
            print(response)
    
    async def _monitor_loop_for_user(self, user_id: str):
        """用户监控循环主函数"""
        if not self.monitor_core:
            logger.error(f"用户 {user_id} 监控失败：监控核心模块不可用")
            return
        
        user_config = self.user_configs[user_id]
        keywords = user_config['keywords']
        pages = user_config['global_settings']['pages']
        interval = user_config['global_settings']['interval']
        
        logger.info(f"开始监控用户 {user_id}，关键词: {list(keywords.keys())}")
        
        try:
            while True:
                # 检查用户会话是否有效
                if user_id not in self.user_sessions:
                    logger.info(f"用户 {user_id} 会话已结束，停止监控")
                    break
                
                session_info = self.user_sessions[user_id]
                
                # 检查是否需要发送保活提醒（46小时后）
                time_since_interaction = datetime.now() - session_info['last_interaction']
                if (time_since_interaction > timedelta(hours=46) and 
                    not session_info.get('keepalive_sent', False)):
                    await self._send_keepalive_reminder(user_id)
                    session_info['keepalive_sent'] = True
                
                # 检查是否超过48小时无交互
                if time_since_interaction > timedelta(hours=48):
                    logger.info(f"用户 {user_id} 48小时无交互，停止监控")
                    await self._send_session_expired_notice(user_id)
                    break
                
                # 执行一轮监控
                await self._execute_monitoring_round(user_id, keywords, pages)
                
                # 等待下次监控
                await asyncio.sleep(interval)
                
        except asyncio.CancelledError:
            logger.info(f"用户 {user_id} 监控任务被取消")
        except Exception as e:
            logger.error(f"用户 {user_id} 监控异常: {e}")
        finally:
            # 清理用户会话
            if user_id in self.monitor_tasks:
                del self.monitor_tasks[user_id]
            logger.info(f"用户 {user_id} 监控任务结束")
    
    async def _execute_monitoring_round(self, user_id: str, keywords: Dict, pages: int):
        """执行一轮监控"""
        round_start_time = datetime.now()
        round_items_count = 0
        round_new_items = 0
        round_alert_items = 0
        
        # 按优先级顺序处理关键词
        sorted_keywords = sorted(keywords.items(), key=lambda x: x[1]['priority'])
        
        for keyword, keyword_config in sorted_keywords:
            try:
                # 获取该关键词的商品
                items = await self.monitor_core.fetch_items_for_keyword(keyword, keyword_config, pages)
                round_items_count += len(items)
                
                # 处理新发现的商品
                for item in items:
                    item_id = item['item_id']
                    
                    # 检查是否是新商品
                    if item_id not in self.found_items[user_id][keyword]:
                        # 记录新商品
                        self.found_items[user_id][keyword].add(item_id)
                        round_new_items += 1
                        
                        # 检查是否是低价预警
                        is_alert = item.get('is_alert', False)
                        if is_alert:
                            round_alert_items += 1
                            self.user_sessions[user_id]['alert_items_count'] += 1
                        
                        # 发送商品推送
                        await self._send_item_notification(user_id, keyword, item, is_alert)
                        
                        # 更新用户统计
                        self.user_sessions[user_id]['items_sent_count'] += 1
                        
                        # 短暂延迟避免频繁推送
                        await asyncio.sleep(1)
                
                # 关键词间延迟
                await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"处理关键词 {keyword} 失败: {e}")
        
        # 保存数据
        self._save_user_data()
        
        # 记录本轮监控信息
        round_duration = (datetime.now() - round_start_time).total_seconds()
        logger.info(
            f"用户 {user_id} 监控轮次完成: "
            f"搜索{round_items_count}个商品, 新发现{round_new_items}个, "
            f"预警{round_alert_items}个, 耗时{round_duration:.1f}秒"
        )
        
        # 如果有新商品，发送轮次摘要（可选）
        if round_new_items > 0:
            await self._send_round_summary(user_id, round_new_items, round_alert_items, round_duration)
    
    async def _send_item_notification(self, user_id: str, keyword: str, item: Dict, is_alert: bool = False):
        """发送商品通知"""
        try:
            session_info = self.user_sessions[user_id]
            session_origin = session_info['session_origin']
            
            # 构建消息
            message_components = []
            
            # 预警标识
            if is_alert:
                message_components.append(Comp.Plain("🚨 低价预警！\n\n"))
            else:
                message_components.append(Comp.Plain("🔍 发现新商品\n\n"))
            
            # 基本信息
            title = item['title'][:50] + "..." if len(item['title']) > 50 else item['title']
            price = item['price']
            area = item['area']
            url = item['url']
            
            message_components.extend([
                Comp.Plain(f"🏷️ {title}\n"),
                Comp.Plain(f"💰 价格：{price}\n"),
                Comp.Plain(f"📍 地区：{area}\n"),
                Comp.Plain(f"🔍 关键词：{keyword}\n"),
                Comp.Plain(f"🔗 链接：{url}\n\n")
            ])
            
            # 下载并添加图片
            pic_url = item.get('pic_url')
            if pic_url and pic_url != "无图片链接":
                try:
                    # 下载主图片
                    local_image_path = await self.monitor_core.download_image(
                        pic_url, item['item_id'], self.image_dir, 0
                    )
                    
                    if local_image_path and os.path.exists(local_image_path):
                        # 添加图片到消息
                        message_components.append(Comp.Image(path=local_image_path))
                    else:
                        # 图片下载失败，添加图片链接
                        message_components.append(Comp.Plain(f"🖼️ 图片：{pic_url}\n"))
                        
                except Exception as e:
                    logger.error(f"处理图片失败: {e}")
                    message_components.append(Comp.Plain(f"🖼️ 图片：{pic_url}\n"))
            
            # 时间戳
            found_time = item['found_time'].strftime("%H:%M:%S")
            message_components.append(Comp.Plain(f"⏰ 发现时间：{found_time}"))
            
            # 发送消息
            message_chain = MessageChain(message_components)
            
            if self.context:
                await self.context.send_message(session_origin, message_chain)
            
            logger.info(f"已推送商品给用户 {user_id}: {title[:30]}...")
            
        except Exception as e:
            logger.error(f"发送商品通知失败: {e}")
    
    async def _send_round_summary(self, user_id: str, new_items: int, alert_items: int, duration: float):
        """发送轮次摘要（仅在有新商品时）"""
        try:
            # 只有当新商品数量较多时才发送摘要
            if new_items < 3:
                return
            
            session_info = self.user_sessions[user_id]
            session_origin = session_info['session_origin']
            
            # 计算总统计
            total_items = session_info['items_sent_count']
            total_alerts = session_info['alert_items_count']
            
            # 运行时长
            running_time = datetime.now() - session_info['start_time']
            hours = int(running_time.total_seconds() // 3600)
            minutes = int((running_time.total_seconds() % 3600) // 60)
            
            summary_msg = MessageChain([
                Comp.Plain("📊 本轮监控摘要\n\n"),
                Comp.Plain(f"🆕 新发现商品：{new_items}个\n"),
                Comp.Plain(f"🚨 低价预警：{alert_items}个\n"),
                Comp.Plain(f"⏳ 搜索耗时：{duration:.1f}秒\n\n"),
                Comp.Plain("📈 累计统计：\n"),
                Comp.Plain(f"📦 总推送商品：{total_items}个\n"),
                Comp.Plain(f"🚨 累计预警：{total_alerts}个\n"),
                Comp.Plain(f"⏰ 运行时长：{hours}小时{minutes}分钟")
            ])
            
            if self.context:
                await self.context.send_message(session_origin, summary_msg)
            
        except Exception as e:
            logger.error(f"发送轮次摘要失败: {e}")
    
    async def _send_keepalive_reminder(self, user_id: str):
        """发送保活提醒"""
        try:
            session_info = self.user_sessions[user_id]
            session_origin = session_info['session_origin']
            
            # 计算运行统计
            duration = datetime.now() - session_info['start_time']
            hours = int(duration.total_seconds() // 3600)
            minutes = int((duration.total_seconds() % 3600) // 60)
            total_items = session_info['items_sent_count']
            total_alerts = session_info['alert_items_count']
            
            reminder_msg = MessageChain([
                Comp.Plain("⏰ 提醒：对话窗口即将过期！\n\n"),
                Comp.Plain("为了继续接收监控推送，请回复任意内容保持连接。\n"),
                Comp.Plain("例如：发送 '继续' 或 '状态' 即可重新激活48小时窗口。\n\n"),
                Comp.Plain("📊 本次监控统计：\n"),
                Comp.Plain(f"⏰ 运行时长：{hours}小时{minutes}分钟\n"),
                Comp.Plain(f"📦 推送商品：{total_items}个\n"),
                Comp.Plain(f"🚨 低价预警：{total_alerts}个")
            ])
            
            if self.context:
                await self.context.send_message(session_origin, reminder_msg)
            
            logger.info(f"已向用户 {user_id} 发送保活提醒")
            
        except Exception as e:
            logger.error(f"发送保活提醒失败: {e}")
    
    async def _send_session_expired_notice(self, user_id: str):
        """发送会话过期通知"""
        try:
            session_info = self.user_sessions[user_id]
            session_origin = session_info['session_origin']
            
            # 计算最终统计
            duration = datetime.now() - session_info['start_time']
            hours = int(duration.total_seconds() // 3600)
            minutes = int((duration.total_seconds() % 3600) // 60)
            total_items = session_info['items_sent_count']
            total_alerts = session_info['alert_items_count']
            
            expired_msg = MessageChain([
                Comp.Plain("⏰ 监控会话已过期\n\n"),
                Comp.Plain("由于48小时内无交互，监控已自动停止。\n\n"),
                Comp.Plain("📊 本次监控总结：\n"),
                Comp.Plain(f"⏰ 运行时长：{hours}小时{minutes}分钟\n"),
                Comp.Plain(f"📦 推送商品：{total_items}个\n"),
                Comp.Plain(f"🚨 低价预警：{total_alerts}个\n\n"),
                Comp.Plain("🔄 重新启动监控：\n"),
                Comp.Plain("发送 /xianyu 重新配置")
            ])
            
            if self.context:
                await self.context.send_message(session_origin, expired_msg)
            
            # 清理会话数据
            if user_id in self.user_sessions:
                del self.user_sessions[user_id]
            
            logger.info(f"用户 {user_id} 会话已过期并清理")
            
        except Exception as e:
            logger.error(f"发送会话过期通知失败: {e}")


# 如果需要单独测试
if __name__ == "__main__":
    plugin = XianyuMonitorPlugin()
    print("闲鱼监控插件测试版本已启动")