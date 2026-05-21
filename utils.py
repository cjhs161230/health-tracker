"""工具函数（日期处理、数据校验、格式化）"""

from datetime import datetime, timedelta
from typing import Any


# ==================== 日期处理 ====================

def validate_date(date_str: str) -> bool:
    """验证日期格式是否为 YYYY-MM-DD。"""
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except (ValueError, TypeError):
        return False


def get_today_str() -> str:
    """返回今天的日期字符串。"""
    return datetime.now().strftime("%Y-%m-%d")


def get_date_range(days_back: int) -> tuple[str, str]:
    """返回从 N 天前到今天的日期范围。"""
    end = datetime.now()
    start = end - timedelta(days=days_back)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


# ==================== 睡眠计算 ====================

def calc_sleep_hours(sleep_start: str, sleep_end: str) -> float:
    """计算睡眠时长（小时），处理跨日情况（如 23:00~07:00 → 8h）。"""
    try:
        fmt = "%H:%M"
        start = datetime.strptime(sleep_start, fmt)
        end = datetime.strptime(sleep_end, fmt)
        if end <= start:
            # 跨日
            end += timedelta(days=1)
        diff = (end - start).total_seconds() / 3600
        return round(diff, 1)
    except (ValueError, TypeError):
        return 0.0


# ==================== 数据验证 ====================

def validate_weight(weight: float) -> tuple[bool, str]:
    """验证体重在合理范围内（30-200kg）。"""
    if weight is None:
        return False, "请输入体重"
    if weight < 30 or weight > 200:
        return False, "体重应在 30-200 kg 之间"
    return True, ""


def validate_time(time_str: str) -> tuple[bool, str]:
    """验证时间格式 HH:MM 且在合理范围。"""
    if not time_str:
        return True, ""  # 允许为空
    try:
        datetime.strptime(time_str, "%H:%M")
        return True, ""
    except (ValueError, TypeError):
        return False, "时间格式应为 HH:MM（如 07:30）"


# ==================== 安全取值 ====================

def safe_get(d: dict, key: str, default: Any = None) -> Any:
    """安全获取字典值，不存在返回默认值。"""
    return d.get(key, default)


# ==================== UI 辅助 ====================

def format_weight_change(change: float) -> str:
    """格式化体重变化：+0.5kg / -0.3kg / 持平"""
    if abs(change) < 0.05:
        return "持平"
    return f"{'+' if change > 0 else ''}{change:.1f}kg"


def emoji_for_trend(values: list[float]) -> str:
    """根据趋势返回 emoji。"""
    if len(values) < 2:
        return "➡️"
    if values[-1] > values[0]:
        return "📈"
    elif values[-1] < values[0]:
        return "📉"
    return "➡️"
