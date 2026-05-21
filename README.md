# 🏥 健康追踪助手

> 基于 Streamlit 的个人健康数据追踪与 AI 分析工具。记录每日体重、饮食、运动、睡眠，AI 自动解析营养并生成日报周报。

## 功能特性

- **📝 数据录入**：体重、睡眠、运动、心情、饮食一站式记录
- **🤖 AI 营养解析**：用自然语言描述饮食（如"一碗米饭、红烧肉"），DeepSeek 自动估算热量和营养
- **📊 可视化仪表盘**：体重趋势、热量柱状图、营养比例饼图、运动睡眠双轴图
- **🧠 AI 健康顾问**：基于你的真实数据，多轮对话提供个性化建议
- **📋 AI 日报/周报**：一键生成 Markdown 格式的健康报告
- **📤 多格式导出**：支持 Markdown / CSV / JSON / AI 分析 Prompt 四种格式

## 本地部署

### 环境要求

| 项目 | 最低版本 |
|------|----------|
| Python | 3.10+ |
| 操作系统 | Windows / macOS / Linux |

### 第一步：克隆项目

```bash
git clone https://github.com/cjhs161230/health-tracker.git
cd health-tracker
```

### 第二步：创建虚拟环境

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 第三步：安装依赖

```bash
pip install -r requirements.txt
```

依赖清单：

```
streamlit>=1.28.0      # Web 界面框架
openai>=1.10.0         # DeepSeek API 调用
plotly>=5.17.0         # 交互式图表
pandas>=2.0.0          # 数据处理
python-dotenv>=1.0.0   # 环境变量管理
```

### 第四步：配置 API Key

在 [DeepSeek 官网](https://platform.deepseek.com) 注册并获取 API Key。

**方式一**：复制 `.env.example` 为 `.env`，填入 Key：

```bash
cp .env.example .env
# 编辑 .env 文件，替换为你的 Key
```

```
# .env
DEEPSEEK_API_KEY=sk-你的密钥
```

**方式二**：启动后在侧边栏直接输入 API Key。

> 不配置 API Key 也可以使用基础数据录入和导出功能，但 AI 营养解析、日报生成、AI 顾问不可用。

### 第五步：启动

```bash
streamlit run app.py
```

浏览器自动打开 `http://localhost:8501`。

## 使用指南

### 标签页 1：📝 数据录入

1. 选择日期（默认今天）
2. 填写体重、睡眠时间、心情
3. 记录运动类型、时长、强度
4. 在"添加餐食"区域输入饮食描述（如"一碗米饭，红烧肉，炒青菜"）
5. 点击「🤖 AI 自动解析营养」→ DeepSeek 估算热量/蛋白质/碳水/脂肪
6. 点击「💾 保存今日记录」

### 标签页 2：📊 仪表盘

- 选择时间范围（7天/30天/自定义）
- 查看四项概览卡片（平均体重、日均热量、运动、睡眠）
- 四个图表：体重折线图、热量柱状图、营养饼图、运动睡眠双轴图
- AI 生成日报/周报

### 标签页 3：🤖 AI 顾问

- 多轮对话，AI 引用你最近 7 天的真实数据
- 快捷问题：体重趋势、晚餐推荐、睡眠分析、运动规划

### 标签页 4：📤 数据导出

- 选择时间范围和导出字段
- 四种导出格式：
  - **Markdown**：适合人类阅读
  - **CSV**：用 Excel 打开做数据分析
  - **JSON**：结构化数据，喂给程序
  - **AI 分析 Prompt**：一键粘贴给 ChatGPT/Claude 分析

## 技术栈

| 层级 | 技术 | 用途 |
|------|------|------|
| 前端框架 | Streamlit | 纯 Python Web UI |
| AI 服务 | DeepSeek (OpenAI SDK) | 营养解析、日报、周报、对话 |
| 数据库 | SQLite (WAL 模式) | 本地数据存储 |
| 可视化 | Plotly | 交互式图表 |
| 数据处理 | Pandas | CSV 导出、数据转换 |

## 项目结构

```
health-tracker/
├── app.py              # Streamlit 主入口（4 个标签页）
├── config.py           # 全局配置常量
├── database.py         # SQLite CRUD 操作（3 张表）
├── ai_service.py       # DeepSeek API 封装（单例 + 重试）
├── prompts.py          # AI 提示词模板（5 个 Prompt）
├── export_service.py   # 数据导出（4 种格式）
├── utils.py            # 工具函数（日期/校验/格式化）
├── requirements.txt    # Python 依赖
├── .env.example        # 环境变量模板
├── data/               # 运行时生成
│   └── health.db       # SQLite 数据库
└── docs/
    └── LEARNING_GUIDE.md
```

## 已知限制

| 限制 | 说明 |
|------|------|
| 单人使用 | 无多用户/登录系统，适合个人使用 |
| 本地运行 | 数据库为本地 SQLite，无云同步 |
| AI 依赖 | 营养解析和报告生成需要 DeepSeek API Key |
| AI 准确度 | AI 估算的营养数值为近似值，非精确计算 |

## 许可证

MIT License
