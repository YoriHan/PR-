# PR 日报机器人

每天定时拉取指定 GitHub 仓库的昨日 PR，用 DeepSeek AI 生成详细中文摘要，自动发送到 Lark 或飞书群。

## 效果预览

```
📊 MY-PROJECT PR 日报 · 2026-04-19
昨天共 5 个 PR｜✅ 已合并 3 · 🟡 审核中 2 · 🔴 已关闭 0
👥 @alice ×3 · @bob ×1 · @charlie ×1

─────────────────────
PR #42 · 🟡 审核中 · @alice · 04/19 14:30
🔗 https://github.com/your-org/your-repo/pull/42
📌 功能（UI）：将桌面端从模拟数据切换为真实后端数据
📊 +705 / -305 行 · 23 个文件

📝 改动摘要：
  本次更新将桌面端应用的界面从使用模拟数据切换为连接真实的后端数据，
  通过新增的数据钩子调用 SDK，驱动共享组件库渲染页面，解决了
  界面与真实业务逻辑脱节的问题。

🔑 核心改动：
• 用共享组件替换本地组件，删除冗余的本地实现
• 新增多个数据钩子（useChannels、useDMs），负责从 SDK 获取真实数据
• 实现页面路由映射，将 URL 参数正确映射到数据查询

💡 产品意义：
  用户在桌面端看到的内容将从静态演示数据变为实时真实数据，
  为后续完整协作功能的实现奠定基础。
```

## 快速开始

### 1. 安装依赖

```bash
pip install requests openai
```

### 2. 获取所需配置

**Lark/飞书 Webhook**
- 打开目标群 → 设置 → 群机器人 → 添加机器人 → 自定义机器人
- 复制生成的 Webhook URL
- Lark 用户：`https://open.larksuite.com/open-apis/bot/v2/hook/...`
- 飞书用户：`https://open.feishu.cn/open-apis/bot/v2/hook/...`

**GitHub Token**
- GitHub → Settings → Developer settings → Personal access tokens
- 权限：勾选 `repo`（私有仓库）或 `public_repo`（公开仓库）
- 如果仓库属于组织，Resource Owner 需选择对应组织

**DeepSeek API Key**
- 注册：[platform.deepseek.com](https://platform.deepseek.com)
- 费用极低，每次日报约 $0.001

### 3. 填写配置

打开 `bot.py`，修改顶部配置区：

```python
LARK_WEBHOOK  = "https://open.larksuite.com/open-apis/bot/v2/hook/YOUR_WEBHOOK_ID"
GITHUB_TOKEN  = "YOUR_GITHUB_TOKEN"
GITHUB_REPO   = "your-org/your-repo"
DEEPSEEK_KEY  = "YOUR_DEEPSEEK_API_KEY"
```

### 4. 手动测试

```bash
python3 bot.py
```

### 5. 设置定时任务（Mac/Linux）

每天早 8 点自动运行：

```bash
# 编辑 crontab
crontab -e

# 添加这一行（修改路径为你的实际路径）
0 8 * * * /usr/bin/python3 /path/to/bot.py >> /path/to/bot.log 2>&1
```

> **注意**：Mac 使用 cron 时，电脑需处于开机且未睡眠状态。如需更稳定的定时，建议部署到服务器。

## 常见问题

**Q：私有仓库返回 404？**
如果仓库属于 GitHub 组织，需在 Token 设置页面将 Resource Owner 改为对应组织，而非个人账号。

**Q：Lark 发消息报权限错误？**
外部群只支持 Webhook 机器人，无需创建 Lark 应用。按上方步骤添加自定义机器人即可。

**Q：Mac 定时任务没触发？**
检查系统偏好设置 → 隐私与安全性 → 完全磁盘访问权限，确保 `cron` 有访问权限。
