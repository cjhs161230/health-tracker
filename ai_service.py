"""DeepSeek API 封装（营养解析/日报/周报/对话）"""

import json
import time
from typing import Optional

from openai import OpenAI

import config
import prompts


_client: Optional[OpenAI] = None


def get_client() -> OpenAI:
    """使用 config 中的 API Key 和 Base URL 初始化 DeepSeek 客户端（单例）。"""
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.DEEPSEEK_BASE_URL,
        )
    return _client


def call_llm(system_prompt: str, user_message: str,
             model: str = None, temperature: float = 0.7,
             response_format: str = None) -> str:
    """
    统一的 LLM 调用封装。
    - 自动拼接 system + user message
    - 支持 response_format: 'json_object' 用于结构化输出
    - 返回 response.choices[0].message.content
    - 包含异常处理和重试逻辑（最多 config.AI_MAX_RETRIES 次）
    """
    if not config.DEEPSEEK_API_KEY:
        raise ValueError("DeepSeek API Key 未配置，请在侧边栏或 .env 文件中设置")

    model = model or config.DEEPSEEK_CHAT_MODEL
    client = get_client()

    kwargs = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "temperature": temperature,
        "timeout": config.AI_REQUEST_TIMEOUT,
    }
    if response_format == "json_object":
        kwargs["response_format"] = {"type": "json_object"}

    last_error = None
    for attempt in range(config.AI_MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(**kwargs)
            return response.choices[0].message.content
        except Exception as e:
            last_error = e
            if attempt < config.AI_MAX_RETRIES:
                time.sleep(1)
            else:
                raise RuntimeError(f"AI 调用失败（已重试 {config.AI_MAX_RETRIES} 次）: {last_error}")

    raise RuntimeError(f"AI 调用失败: {last_error}")


def parse_meal_nutrition(meal_description: str, meal_type: str) -> dict:
    """
    输入：用户文字描述 + 餐次类型
    输出：营养解析 JSON 字典
    """
    system_msg = prompts.NUTRITION_PARSE_PROMPT
    user_msg = f"餐次：{meal_type}\n描述：{meal_description}"

    try:
        raw = call_llm(
            system_prompt=system_msg,
            user_message=user_msg,
            response_format="json_object",
            temperature=0.3,
        )
        result = json.loads(raw)
        result['_raw_response'] = raw
        # 确保所有字段存在
        result.setdefault('food_name', meal_description)
        result.setdefault('amount', '')
        result.setdefault('calories', 0)
        result.setdefault('protein_g', 0)
        result.setdefault('carbs_g', 0)
        result.setdefault('fat_g', 0)
        result.setdefault('confidence', 'low')
        result.setdefault('notes', '')
        return result
    except json.JSONDecodeError:
        # 解析失败，返回原始文本
        return {
            'food_name': meal_description,
            'amount': '',
            'calories': 0,
            'protein_g': 0,
            'carbs_g': 0,
            'fat_g': 0,
            'confidence': 'low',
            'notes': f'AI 返回格式异常，请手动填写。原始返回：{raw}',
            '_raw_response': raw,
        }
    except Exception as e:
        return {
            'food_name': meal_description,
            'amount': '',
            'calories': 0,
            'protein_g': 0,
            'carbs_g': 0,
            'fat_g': 0,
            'confidence': 'low',
            'notes': f'AI 解析失败：{e}',
            '_raw_response': '',
        }


def generate_daily_report(date: str, record_data: dict) -> str:
    """
    输入：日期 + 当天完整数据（含餐食）
    输出：Markdown 格式的日报文本
    """
    import database as db

    # 获取昨天的数据用于对比
    from datetime import datetime, timedelta
    try:
        d = datetime.strptime(date, "%Y-%m-%d")
        yesterday_str = (d - timedelta(days=1)).strftime("%Y-%m-%d")
    except ValueError:
        yesterday_str = ""

    yesterday_data = {}
    if yesterday_str:
        yesterday = db.get_daily_record(yesterday_str)
        if yesterday:
            yesterday_data = yesterday

    system_msg = prompts.DAILY_REPORT_PROMPT.format(
        date=date,
        record_json=json.dumps(record_data, ensure_ascii=False, default=str, indent=2),
        yesterday_record_json=json.dumps(yesterday_data, ensure_ascii=False, default=str, indent=2),
    )

    try:
        return call_llm(
            system_prompt=system_msg,
            user_message=f"请生成 {date} 的健康日报",
            model=config.DEEPSEEK_REASONER_MODEL,
            temperature=0.7,
        )
    except Exception as e:
        return f"❌ 日报生成失败：{e}\n\n请稍后重试或检查 API Key 配置。"


def generate_weekly_report(start_date: str, end_date: str,
                           records: list[dict], stats: dict) -> str:
    """
    输入：时间范围 + 全部记录 + 统计摘要
    输出：Markdown 格式的周报
    """
    # 构造每日摘要
    records_summary_lines = []
    for r in records:
        meals_summary = "、".join([
            f"{m.get('meal_type','')}({m.get('food_name','') or m.get('description','')[:20]})"
            for m in r.get('meals', [])
        ]) or "无饮食记录"
        weight_str = f"{r.get('weight_kg','N/A')}kg" if r.get('weight_kg') else "N/A"
        sleep_str = f"{r.get('sleep_start','?')}-{r.get('sleep_end','?')}" if r.get('sleep_start') else "N/A"
        exercise_str = f"{r.get('exercise_type','')} {r.get('exercise_min','')}min" if r.get('exercise_type') else "无"
        records_summary_lines.append(
            f"- **{r['date']}**: 体重={weight_str}, 睡眠={sleep_str}, 运动={exercise_str}, 餐食=[{meals_summary}]"
        )

    records_summary = "\n".join(records_summary_lines)

    system_msg = prompts.WEEKLY_REPORT_PROMPT.format(
        start_date=start_date,
        end_date=end_date,
        stats_json=json.dumps(stats, ensure_ascii=False, default=str, indent=2),
        records_summary=records_summary,
    )

    try:
        return call_llm(
            system_prompt=system_msg,
            user_message=f"请生成 {start_date} 至 {end_date} 的健康周报",
            model=config.DEEPSEEK_REASONER_MODEL,
            temperature=0.7,
        )
    except Exception as e:
        return f"❌ 周报生成失败：{e}\n\n请稍后重试或检查 API Key 配置。"


def chat_with_advisor(user_message: str,
                      recent_records: list[dict],
                      chat_history: list[dict]) -> str:
    """
    输入：用户消息 + 最近7天数据 + 对话历史
    输出：AI 回复文本
    """
    recent_data_json = json.dumps(recent_records, ensure_ascii=False, default=str, indent=2)

    # 格式化对话历史
    history_lines = []
    for msg in chat_history[-20:]:
        role = "用户" if msg['role'] == 'user' else "AI顾问"
        # 截断过长内容
        content = msg['content'][:200] + "..." if len(msg['content']) > 200 else msg['content']
        history_lines.append(f"[{role}]: {content}")
    history_str = "\n".join(history_lines)

    system_msg = prompts.ADVISOR_CHAT_PROMPT.format(
        recent_data_json=recent_data_json,
        chat_history=history_str or "（暂无对话历史）",
    )

    try:
        return call_llm(
            system_prompt=system_msg,
            user_message=user_message,
            temperature=0.7,
        )
    except Exception as e:
        return f"❌ AI 回复失败：{e}\n\n请稍后重试或检查 API Key 配置。"
