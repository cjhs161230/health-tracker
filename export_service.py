"""数据导出（CSV/JSON/Markdown/AI-Prompt）"""

import json
import io
from typing import Optional

import pandas as pd

import config
import prompts


def _get_field_value(record: dict, field: str):
    """从记录中按字段名取值。"""
    field_map = {
        'weight': 'weight_kg',
        'exercise': None,  # 特殊处理
        'sleep': None,     # 特殊处理
        'mood': 'mood',
        'notes': 'notes',
        'diet': None,      # 特殊处理（通过餐食）
    }
    return record.get(field_map.get(field, field))


def _collect_rows(records: list[dict], fields: list[str]) -> list[dict]:
    """将记录展开为每餐一行的列表（适用于 CSV/表格输出）。"""
    field_set = set(fields)
    rows = []

    for r in records:
        # 基础字段
        base = {'date': r['date']}

        if 'weight' in field_set and r.get('weight_kg'):
            base['weight_kg'] = r['weight_kg']

        if 'sleep' in field_set and r.get('sleep_start') and r.get('sleep_end'):
            base['sleep_start'] = r['sleep_start']
            base['sleep_end'] = r['sleep_end']
            base['sleep_quality'] = r.get('sleep_quality', '')

        if 'exercise' in field_set and r.get('exercise_type'):
            base['exercise_type'] = r['exercise_type']
            base['exercise_min'] = r.get('exercise_min', '')
            base['exercise_intensity'] = r.get('exercise_intensity', '')

        if 'mood' in field_set and r.get('mood'):
            base['mood'] = r['mood']

        if 'notes' in field_set and r.get('notes'):
            base['notes'] = r['notes']

        if 'diet' in field_set and r.get('meals'):
            for meal in r['meals']:
                row = dict(base)
                row['meal_type'] = meal.get('meal_type', '')
                row['food_name'] = meal.get('food_name', '')
                row['amount'] = meal.get('amount', '')
                row['calories'] = meal.get('calories', '')
                row['protein_g'] = meal.get('protein_g', '')
                row['carbs_g'] = meal.get('carbs_g', '')
                row['fat_g'] = meal.get('fat_g', '')
                rows.append(row)
        elif 'diet' not in field_set:
            # 即使没有饮食字段也要加一行
            if not rows or rows[-1]['date'] != r['date']:
                rows.append(dict(base))

    if not rows:
        for r in records:
            rows.append({'date': r['date']})

    return rows


def _to_markdown(records: list[dict], fields: list[str]) -> str:
    """将记录列表转为 Markdown 格式。"""
    field_set = set(fields)
    lines = []

    for r in records:
        lines.append(f"\n## 📅 {r['date']}")
        items = []

        if 'weight' in field_set and r.get('weight_kg'):
            items.append(f"⚖️ 体重：{r['weight_kg']}kg")

        if 'sleep' in field_set and r.get('sleep_start') and r.get('sleep_end'):
            from utils import calc_sleep_hours
            hours = calc_sleep_hours(r['sleep_start'], r['sleep_end'])
            quality_map = {1: "很差", 2: "较差", 3: "一般", 4: "较好", 5: "很好"}
            qual = quality_map.get(r.get('sleep_quality'), '')
            sleep_str = f"😴 睡眠：{r['sleep_start']}-{r['sleep_end']}（{hours}小时）"
            if qual:
                sleep_str += f"，质量：{qual}"
            items.append(sleep_str)

        if 'exercise' in field_set and r.get('exercise_type'):
            parts = [f"🏃 运动：{r['exercise_type']}"]
            if r.get('exercise_min'):
                parts.append(f"，{r['exercise_min']}分钟")
            if r.get('exercise_intensity'):
                parts.append(f"，强度：{r['exercise_intensity']}")
            items.append("".join(parts))

        if 'mood' in field_set and r.get('mood'):
            mood_map = {1: "很差 😫", 2: "较差 😞", 3: "一般 😐", 4: "较好 😊", 5: "很好 😄"}
            items.append(f"😊 心情：{mood_map.get(r['mood'], r['mood'])}")

        if 'diet' in field_set and r.get('meals'):
            for m in r['meals']:
                cal = f"{m['calories']:.0f}kcal" if m.get('calories') else ""
                protein = f"蛋白{m['protein_g']:.1f}g" if m.get('protein_g') else ""
                carbs = f"碳水{m['carbs_g']:.1f}g" if m.get('carbs_g') else ""
                fat = f"脂肪{m['fat_g']:.1f}g" if m.get('fat_g') else ""
                nutrition_str = f"（{cal} | {protein} | {carbs} | {fat}）" if any([cal, protein, carbs, fat]) else ""
                items.append(
                    f"🍽️ {m['meal_type']}：{m.get('food_name') or m['description']}"
                    f" {nutrition_str}"
                )

        if 'notes' in field_set and r.get('notes'):
            items.append(f"📝 备注：{r['notes']}")

        if items:
            for item in items:
                lines.append(f"- {item}")
        else:
            lines.append("- （无数据）")

    return "\n".join(lines)


def _to_csv(records: list[dict], fields: list[str]) -> str:
    """将记录转为 CSV（每餐一行）。"""
    rows = _collect_rows(records, fields)
    if not rows:
        return ""

    df = pd.DataFrame(rows)
    # 统一列顺序
    col_order = ['date', 'weight_kg', 'sleep_start', 'sleep_end', 'sleep_quality',
                 'exercise_type', 'exercise_min', 'exercise_intensity', 'mood',
                 'meal_type', 'food_name', 'amount', 'calories', 'protein_g', 'carbs_g', 'fat_g']
    actual_cols = [c for c in col_order if c in df.columns]
    df = df[actual_cols]
    return df.to_csv(index=False, encoding='utf-8-sig')


def _to_json(records: list[dict], fields: list[str]) -> str:
    """将记录转为格式化的 JSON 字符串。"""
    # 根据 fields 过滤每条记录的字段
    field_map = {
        'weight': ['weight_kg'],
        'sleep': ['sleep_start', 'sleep_end', 'sleep_quality'],
        'exercise': ['exercise_type', 'exercise_min', 'exercise_intensity'],
        'mood': ['mood'],
        'notes': ['notes'],
        'diet': ['meals'],
    }

    filtered = []
    selected_keys = set()
    for f in fields:
        selected_keys.update(field_map.get(f, [f]))

    for r in records:
        entry = {'date': r['date']}
        if 'weight_kg' in selected_keys and r.get('weight_kg'):
            entry['weight_kg'] = r['weight_kg']
        if 'sleep_start' in selected_keys and r.get('sleep_start'):
            entry['sleep_start'] = r['sleep_start']
            entry['sleep_end'] = r['sleep_end']
            entry['sleep_quality'] = r.get('sleep_quality')
        if 'exercise_type' in selected_keys and r.get('exercise_type'):
            entry['exercise_type'] = r['exercise_type']
            entry['exercise_min'] = r.get('exercise_min')
            entry['exercise_intensity'] = r.get('exercise_intensity')
        if 'mood' in selected_keys and r.get('mood'):
            entry['mood'] = r['mood']
        if 'notes' in selected_keys and r.get('notes'):
            entry['notes'] = r['notes']
        if 'meals' in selected_keys and r.get('meals'):
            entry['meals'] = [
                {k: m[k] for k in ('meal_type', 'food_name', 'amount', 'calories',
                                    'protein_g', 'carbs_g', 'fat_g', 'description')
                 if k in m and m.get(k)}
                for m in r['meals']
            ]
        filtered.append(entry)

    return json.dumps(filtered, ensure_ascii=False, indent=2, default=str)


def _to_ai_prompt(records: list[dict], fields: list[str]) -> str:
    """将 Markdown 数据 + 分析指令模板拼接为完整 Prompt。"""
    # 提取日期范围
    dates = [r['date'] for r in records if r.get('date')]
    start_date = dates[0] if dates else ""
    end_date = dates[-1] if dates else ""

    data_md = _to_markdown(records, fields)

    return prompts.EXPORT_ANALYSIS_PROMPT_TEMPLATE.format(
        data_markdown=data_md,
        start_date=start_date,
        end_date=end_date,
    )


# ==================== 统一导出入口 ====================

def export_data(records: list[dict], start_date: str, end_date: str,
                format_type: str, include_fields: list[str]) -> str:
    """
    统一导出入口。
    format_type: 'csv' | 'json' | 'markdown' | 'prompt'
    include_fields: ['weight','diet','exercise','sleep','mood','notes']
    返回：格式化的字符串
    """
    fmt = format_type.lower()
    if fmt == 'markdown':
        return _to_markdown(records, include_fields)
    elif fmt == 'csv':
        return _to_csv(records, include_fields)
    elif fmt == 'json':
        return _to_json(records, include_fields)
    elif fmt in ('prompt', 'ai分析prompt'):
        return _to_ai_prompt(records, include_fields)
    else:
        return f"不支持的导出格式：{format_type}"


# ==================== 预览与估算 ====================

def get_preview(records: list[dict], fields: list[str], max_items: int = 10) -> str:
    """返回前 N 条数据的 Markdown 预览。"""
    return _to_markdown(records[:max_items], fields)


def estimate_size(records: list[dict], format_type: str) -> str:
    """返回估算的导出大小。"""
    dummy_fields = ['weight', 'diet', 'exercise', 'sleep', 'mood', 'notes']
    content = export_data(records, "", "", format_type, dummy_fields)
    size = len(content.encode('utf-8'))
    if size < 1024:
        return f"约 {size}B"
    elif size < 1024 * 1024:
        return f"约 {size / 1024:.0f}KB"
    else:
        return f"约 {size / 1024 / 1024:.1f}MB"
