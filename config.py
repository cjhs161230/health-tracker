"""全局配置常量"""

import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# 应用信息
APP_NAME = "健康追踪助手"
APP_ICON = "🏥"

# DeepSeek 配置
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_CHAT_MODEL = "deepseek-chat"          # 日常对话 + 解析
DEEPSEEK_REASONER_MODEL = "deepseek-reasoner"  # 日报/周报生成

# 数据库
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "health.db")

# UI 常量
WEIGHT_RANGE = (30.0, 200.0)
SLEEP_QUALITY_OPTIONS = [1, 2, 3, 4, 5]
MOOD_OPTIONS = [1, 2, 3, 4, 5]
EXERCISE_INTENSITY_OPTIONS = ["低", "中", "高"]
MEAL_TYPE_OPTIONS = ["早餐", "午餐", "晚餐", "加餐"]
EXERCISE_TYPE_OPTIONS = ["跑步", "步行", "游泳", "骑行", "力量训练", "瑜伽", "其他"]

# 导出格式
EXPORT_FORMATS = ["Markdown", "CSV", "JSON", "AI分析Prompt"]

# AI 请求超时（秒）
AI_REQUEST_TIMEOUT = 30
AI_MAX_RETRIES = 2
