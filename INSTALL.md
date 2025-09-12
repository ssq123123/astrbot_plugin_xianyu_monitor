# 闲鱼智能监控系统 AstrBot 插件安装指南

## 📋 安装前准备

### 1. 环境要求
- AstrBot >= 4.0.0
- Python >= 3.8
- 已配置微信公众号适配器

### 2. 依赖检查
确保以下Python包已安装：
```bash
pip install aiohttp>=3.8.0
pip install pillow>=10.0.0
pip install openpyxl>=3.1.0
```

## 🚀 安装步骤

### 方法一：手动安装

1. **下载插件文件**
   将整个 `astrbot_plugin_xianyu_monitor` 文件夹复制到 AstrBot 的插件目录：
   ```
   AstrBot/data/plugins/astrbot_plugin_xianyu_monitor/
   ```

2. **安装依赖**
   ```bash
   cd AstrBot/data/plugins/astrbot_plugin_xianyu_monitor
   pip install -r requirements.txt
   ```

3. **配置 Cookie（重要）**
   - 从现有的闲鱼监控系统复制 `xianyu_cookie.json` 文件
   - 放置到 AstrBot 根目录或插件数据目录

4. **重启 AstrBot**
   在 AstrBot WebUI 中重启或重新加载插件

### 方法二：Git 克隆安装

```bash
cd AstrBot/data/plugins
git clone <your-plugin-repo> astrbot_plugin_xianyu_monitor
cd astrbot_plugin_xianyu_monitor
pip install -r requirements.txt
```

## ⚙️ 配置说明

### 1. Cookie 配置
插件需要有效的闲鱼 Cookie 才能正常工作。请确保：
- Cookie 文件格式正确
- Token 未过期
- 具有搜索商品的权限

### 2. 数据存储
插件会在以下位置创建数据文件：
```
AstrBot/data/xianyu_monitor/
├── user_configs.json      # 用户配置
├── found_items.json       # 历史记录
└── images/                # 商品图片
```

### 3. 微信公众号配置
确保 AstrBot 已正确配置微信公众号适配器：
- 配置了 AppID 和 AppSecret
- 设置了正确的回调 URL
- 已通过微信平台验证

## 📱 使用方法

### 1. 开始配置
在微信公众号中发送：
```
/xianyu
```

### 2. 按提示完成配置
1. 设置监控关键词（最多5个）
2. 为每个关键词设置价格区间
3. 配置低价预警（可选）
4. 设置监控页数和间隔
5. 开始监控

### 3. 常用指令
- `状态` - 查看监控状态
- `停止` - 停止监控
- `重新配置` - 重新设置
- `继续` - 保持48小时连接
- `帮助` - 查看帮助信息

## 🔧 故障排除

### 常见问题

1. **插件无法加载**
   - 检查文件路径是否正确
   - 确认所有依赖已安装
   - 查看 AstrBot 日志输出

2. **Cookie 相关错误**
   - 检查 Cookie 格式
   - 确认 Token 未过期
   - 重新获取 Cookie

3. **无法搜索商品**
   - 检查网络连接
   - 确认闲鱼 API 可访问
   - 验证请求频率限制

4. **消息推送失败**
   - 检查微信适配器配置
   - 确认用户已在48小时窗口内
   - 验证会话状态

### 日志调试
查看 AstrBot 日志获取详细错误信息：
```
tail -f AstrBot/logs/astrbot.log
```

## 🆙 更新插件

### 手动更新
1. 停止 AstrBot
2. 备份用户数据
3. 替换插件文件
4. 重启 AstrBot

### Git 更新
```bash
cd AstrBot/data/plugins/astrbot_plugin_xianyu_monitor
git pull origin main
pip install -r requirements.txt --upgrade
```

## 📞 技术支持

如果遇到问题，请：
1. 查看本安装指南
2. 检查 AstrBot 官方文档
3. 提交 Issue 到插件仓库

## ⚠️ 注意事项

1. **请求频率**：请合理设置监控间隔，避免频繁请求被限制
2. **Cookie 安全**：保护好你的 Cookie 信息，不要泄露给他人
3. **资源消耗**：监控页数越多，消耗的系统资源越大
4. **网络稳定**：确保网络连接稳定，避免监控中断
5. **合法使用**：请遵守闲鱼平台的使用条款和相关法律法规

## 📄 许可证

本插件基于 MIT 许可证开源，请遵守相关条款。