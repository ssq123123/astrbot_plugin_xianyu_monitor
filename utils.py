"""
闲鱼监控系统辅助工具模块
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional
from astrbot.api import logger
from astrbot.api.event import MessageChain
import astrbot.api.message_components as Comp


class MonitorUtils:
    """监控系统辅助工具类"""
    
    @staticmethod
    async def send_keepalive_reminder(context, user_id: str, user_sessions: Dict):
        """发送保活提醒"""
        if user_id not in user_sessions:
            return
        
        session_origin = user_sessions[user_id]['session_origin']
        session_info = user_sessions[user_id]
        
        duration = datetime.now() - session_info['start_time']
        hours = int(duration.total_seconds() // 3600)
        minutes = int((duration.total_seconds() % 3600) // 60)
        
        message_chain = MessageChain([
            Comp.Plain("⏰ 提醒：对话窗口即将过期！\n\n"),
            Comp.Plain("为了继续接收监控推送，请回复任意内容保持连接。\n"),
            Comp.Plain("例如：发送 '继续' 或 '状态' 即可重新激活48小时窗口。\n\n"),
            Comp.Plain("📊 本次监控统计：\n"),
            Comp.Plain(f"⏰ 运行时长：{hours}小时{minutes}分钟\n"),
            Comp.Plain(f"📦 推送商品：{session_info['items_sent_count']}个\n"),
            Comp.Plain(f"🚨 低价预警：{session_info.get('alert_items_count', 0)}个")
        ])
        
        try:
            await context.send_message(session_origin, message_chain)
            logger.info(f"已向用户 {user_id} 发送保活提醒")
        except Exception as e:
            logger.error(f"发送保活提醒失败: {e}")
    
    @staticmethod
    def format_monitor_status(user_id: str, user_configs: Dict, user_sessions: Dict, monitor_tasks: Dict) -> str:
        """格式化监控状态显示"""
        if user_id not in user_configs:
            return (
                "❌ 您还没有配置监控系统\n"
                "发送 /xianyu 开始配置"
            )
        
        config = user_configs[user_id]
        session_info = user_sessions.get(user_id, {})
        
        # 检查监控状态
        is_running = user_id in monitor_tasks and not monitor_tasks[user_id].done()
        
        if is_running:
            # 计算运行时间
            start_time = session_info.get('start_time', datetime.now())
            duration = datetime.now() - start_time
            hours = int(duration.total_seconds() // 3600)
            minutes = int((duration.total_seconds() % 3600) // 60)
            
            # 计算下次检查时间
            interval = config['global_settings']['interval']
            next_check_minutes = interval // 60
            
            # 获取关键词列表
            keywords = list(config['keywords'].keys())
            
            return (
                "🔍 监控状态：运行中\n\n"
                f"⏰ 运行时间：{hours}小时{minutes}分钟\n"
                f"🎯 目标关键词：{len(keywords)}个\n"
                f"📊 每轮覆盖：{len(keywords) * config['global_settings']['pages'] * 30}个商品\n"
                f"⏰ 下次检查：{next_check_minutes}分钟后\n\n"
                f"📊 推送统计：\n"
                f"📦 发现商品：{session_info.get('items_sent_count', 0)}个\n"
                f"🚨 低价预警：{session_info.get('alert_items_count', 0)}个\n\n"
                f"🔍 监控关键词：\n"
                f"{', '.join(keywords)}\n\n"
                "📞 管理指令：\n"
                "• 发送"停止"停止监控\n"
                "• 发送"重新配置"重新设置"
            )
        else:
            return (
                "⏸️ 监控状态：已停止\n\n"
                "🔄 重新启动监控：\n"
                "• 发送 /xianyu 重新配置\n"
                "• 或发送"开始监控"使用现有配置"
            )
    
    @staticmethod
    def format_config_summary(config: Dict) -> str:
        """格式化配置摘要"""
        keywords = config['keywords']
        pages = config['global_settings']['pages']
        interval = config['global_settings']['interval']
        
        keywords_count = len(keywords)
        total_items_per_round = pages * 30 * keywords_count
        rounds_per_hour = 3600 // interval
        rounds_per_day = 24 * rounds_per_hour
        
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
        
        return (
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
            f"⏳ 预计每轮耗时：约{MonitorUtils._estimate_search_time(keywords_count, pages)}秒\n\n"
            "✅ 确认无误请发送：开始监控\n"
            "🔄 需要修改请发送：重新配置"
        )
    
    @staticmethod
    def _estimate_search_time(keywords_count: int, pages: int) -> int:
        """预估搜索时间"""
        # 基础计算：每页约3秒，关键词间1秒延迟，页面间0.5秒延迟
        base_time = keywords_count * pages * 3  # 每页3秒
        keyword_delay = keywords_count * 1      # 关键词间延迟
        page_delay = keywords_count * (pages - 1) * 0.5  # 页面间延迟
        
        total_time = base_time + keyword_delay + page_delay
        return int(total_time)
    
    @staticmethod
    def get_help_message() -> str:
        """获取帮助信息"""
        return (
            "💡 闲鱼智能监控系统帮助\n\n"
            "🚀 快速开始：\n"
            "• 发送 /xianyu 开始配置\n\n"
            "📞 常用指令：\n"
            "• 发送"状态" - 查看监控状态\n"
            "• 发送"停止" - 停止监控\n"
            "• 发送"重新配置" - 重新设置\n"
            "• 发送"继续" - 保持48小时连接\n\n"
            "✨ 主要功能：\n"
            "• 🔍 多关键词监控（最多5个）\n"
            "• 💰 每个关键词独立价格配置\n"
            "• 🚨 低价预警机制\n"
            "• 📱 实时推送符合条件的商品\n"
            "• 📄 多页深度搜索（1-10页）\n"
            "• ⏰ 48小时对话保持\n\n"
            "📝 配置流程：\n"
            "1. 设置监控关键词\n"
            "2. 为每个关键词设置价格区间\n"
            "3. 设置低价预警（可选）\n"
            "4. 配置监控页数和间隔\n"
            "5. 开始监控，实时接收推送"
        )
    
    @staticmethod
    def get_keyword_help() -> str:
        """获取关键词配置帮助"""
        return (
            "🔍 关键词设置帮助：\n\n"
            "• 关键词用于搜索商品\n"
            "• 最多设置5个关键词\n"
            "• 按优先级排序（第一个优先级最高）\n"
            "• 建议使用具体的产品名称\n\n"
            "格式：添加 [关键词]\n"
            "例如：添加 iPhone14\n\n"
            "完成所有关键词后发送：完成"
        )