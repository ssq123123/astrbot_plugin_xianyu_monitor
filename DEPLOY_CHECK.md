# 部署前检查清单

## ⚠️ 重要：部署前必须完成以下步骤

### 1. 📋 插件完整性检查
- [ ] 确认所有核心文件存在
- [ ] 检查依赖模块导入
- [ ] 验证语法正确性
- [ ] 测试基础功能

### 2. 🔧 环境配置
- [ ] AstrBot >= 4.0.0 已安装
- [ ] Python >= 3.8 环境
- [ ] 安装插件依赖包
- [ ] 微信公众号适配器已配置

### 3. 🍪 Cookie 配置
**这是最关键的步骤！**
- [ ] 从现有闲鱼监控系统获取有效 Cookie
- [ ] 创建 `cookie_config.json` 文件
- [ ] 验证 Cookie 有效性

### 4. 📁 文件结构验证
```
astrbot_plugin_xianyu_monitor/
├── main.py              ✅ 主插件文件
├── monitor_core.py      ✅ 监控核心
├── utils.py             ✅ 工具模块  
├── metadata.yaml        ✅ 插件元数据
├── requirements.txt     ✅ 依赖管理
├── README.md           ✅ 说明文档
├── INSTALL.md          ✅ 安装指南
└── DEPLOY_CHECK.md     ✅ 部署检查（本文件）
```

### 5. 🚨 已知限制和问题
1. **Cookie 依赖**：必须有有效的闲鱼 Cookie
2. **请求限制**：需要合理设置监控间隔
3. **微信限制**：仅支持48小时内主动推送
4. **功能简化**：当前版本为基础版本，部分高级功能待完善

### 6. 🔄 当前版本状态
- ✅ 基础框架完成
- ✅ 配置流程设计
- ⚠️ 监控核心需要完善
- ⚠️ 消息推送功能需要测试
- ⚠️ Cookie 管理需要优化

## 📝 部署建议

### 立即可用的功能
- 插件注册和加载
- 基础指令响应
- 配置流程启动
- 帮助信息显示

### 需要完善的功能
- 完整的商品监控
- 实时消息推送  
- 图片下载处理
- 数据持久化

## 🚀 快速部署步骤

1. **复制插件到AstrBot**
```bash
cp -r astrbot_plugin_xianyu_monitor /path/to/AstrBot/data/plugins/
```

2. **安装依赖**
```bash
cd /path/to/AstrBot/data/plugins/astrbot_plugin_xianyu_monitor
pip install -r requirements.txt
```

3. **配置Cookie**（创建配置文件）
```bash
# 在AstrBot根目录创建
echo '{"cookie": "your_xianyu_cookie_here"}' > xianyu_cookie.json
```

4. **重启AstrBot**
```bash
# 在AstrBot WebUI中重新加载插件
```

5. **测试基础功能**
```
在微信公众号中发送: /xianyu
```

## ⚡ 快速测试

部署后立即测试以下功能：
1. 发送 `/xianyu` - 应显示配置欢迎信息
2. 发送 `帮助` - 应显示帮助信息  
3. 发送 `状态` - 应显示当前状态

如果以上测试通过，说明基础功能正常！