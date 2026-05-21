"""数据库初始化与全部 CRUD 操作"""

import sqlite3
import os
from contextlib import contextmanager
from typing import Optional

import config


@contextmanager
def _get_conn():
    """获取数据库连接的上下文管理器，自动提交和关闭。"""
    os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """创建数据库文件、所有表和索引。首次运行时自动调用。"""
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS daily_records (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                date            TEXT NOT NULL UNIQUE,
                weight_kg       REAL,
                sleep_start     TEXT,
                sleep_end       TEXT,
                sleep_quality   INTEGER CHECK(sleep_quality BETWEEN 1 AND 5),
                exercise_type   TEXT,
                exercise_min    INTEGER,
                exercise_intensity TEXT CHECK(exercise_intensity IN ('低','中','高')),
                mood            INTEGER CHECK(mood BETWEEN 1 AND 5),
                notes           TEXT,
                created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                updated_at      TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );

            CREATE TABLE IF NOT EXISTS meal_records (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                daily_record_id   INTEGER NOT NULL,
                meal_type         TEXT NOT NULL CHECK(meal_type IN ('早餐','午餐','晚餐','加餐')),
                description       TEXT NOT NULL,
                food_name         TEXT,
                amount            TEXT,
                calories          REAL,
                protein_g         REAL,
                carbs_g           REAL,
                fat_g             REAL,
                ai_confidence     TEXT CHECK(ai_confidence IN ('high','medium','low')),
                ai_raw_response   TEXT,
                created_at        TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (daily_record_id) REFERENCES daily_records(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS chat_history (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                role        TEXT NOT NULL CHECK(role IN ('user','assistant','system')),
                content     TEXT NOT NULL,
                created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );

            CREATE INDEX IF NOT EXISTS idx_daily_date ON daily_records(date);
            CREATE INDEX IF NOT EXISTS idx_meal_record_id ON meal_records(daily_record_id);
            CREATE INDEX IF NOT EXISTS idx_chat_created ON chat_history(created_at);
        """)


# ==================== 每日记录 CRUD ====================

def upsert_daily_record(date: str, **fields) -> int:
    """插入或更新某天的汇总数据。返回记录的 id。"""
    # 先检查是否已存在
    existing = get_daily_record(date)
    if existing:
        set_parts = []
        values = []
        for key, val in fields.items():
            if key in ('id', 'date', 'created_at', 'updated_at', 'meals'):
                continue
            set_parts.append(f"{key} = ?")
            values.append(val)
        if set_parts:
            set_parts.append("updated_at = datetime('now','localtime')")
            values.append(date)
            with _get_conn() as conn:
                conn.execute(
                    f"UPDATE daily_records SET {', '.join(set_parts)} WHERE date = ?",
                    values
                )
        return existing['id']
    else:
        # 过滤出合法的列
        valid_fields = {}
        for key in ('weight_kg', 'sleep_start', 'sleep_end', 'sleep_quality',
                     'exercise_type', 'exercise_min', 'exercise_intensity',
                     'mood', 'notes'):
            if key in fields and fields[key] is not None:
                valid_fields[key] = fields[key]
        columns = ['date'] + list(valid_fields.keys())
        placeholders = ', '.join(['?'] * len(columns))
        col_names = ', '.join(columns)
        values = [date] + list(valid_fields.values())
        with _get_conn() as conn:
            cur = conn.execute(
                f"INSERT INTO daily_records ({col_names}) VALUES ({placeholders})",
                values
            )
            return cur.lastrowid


def get_daily_record(date: str) -> Optional[dict]:
    """获取某天的汇总数据，包含该天的所有餐食。"""
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM daily_records WHERE date = ?", (date,)
        ).fetchone()
        if row is None:
            return None
        record = dict(row)
        meals = conn.execute(
            "SELECT * FROM meal_records WHERE daily_record_id = ? ORDER BY created_at",
            (record['id'],)
        ).fetchall()
        record['meals'] = [dict(m) for m in meals]
        return record


def get_records_range(start_date: str, end_date: str) -> list[dict]:
    """获取日期范围内的所有记录，每条记录包含其餐食列表。按日期升序。"""
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM daily_records WHERE date >= ? AND date <= ? ORDER BY date ASC",
            (start_date, end_date)
        ).fetchall()
        results = []
        for row in rows:
            record = dict(row)
            meals = conn.execute(
                "SELECT * FROM meal_records WHERE daily_record_id = ? ORDER BY created_at",
                (record['id'],)
            ).fetchall()
            record['meals'] = [dict(m) for m in meals]
            results.append(record)
        return results


def get_all_dates() -> list[str]:
    """返回所有有记录的日期列表。"""
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT date FROM daily_records ORDER BY date ASC"
        ).fetchall()
        return [r['date'] for r in rows]


# ==================== 饮食记录 CRUD ====================

def add_meal(daily_record_id: int, meal_type: str, description: str,
             ai_result: dict = None) -> int:
    """添加一条餐食记录。ai_result 为 AI 解析后的营养数据。"""
    if ai_result:
        with _get_conn() as conn:
            cur = conn.execute("""
                INSERT INTO meal_records
                    (daily_record_id, meal_type, description, food_name, amount,
                     calories, protein_g, carbs_g, fat_g, ai_confidence, ai_raw_response)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                daily_record_id, meal_type, description,
                ai_result.get('food_name'),
                ai_result.get('amount'),
                ai_result.get('calories'),
                ai_result.get('protein_g'),
                ai_result.get('carbs_g'),
                ai_result.get('fat_g'),
                ai_result.get('confidence'),
                ai_result.get('_raw_response')
            ))
            return cur.lastrowid
    else:
        with _get_conn() as conn:
            cur = conn.execute("""
                INSERT INTO meal_records (daily_record_id, meal_type, description)
                VALUES (?, ?, ?)
            """, (daily_record_id, meal_type, description))
            return cur.lastrowid


def update_meal_nutrition(meal_id: int, nutrition_data: dict) -> None:
    """用 AI 解析结果更新餐食的营养字段。"""
    with _get_conn() as conn:
        conn.execute("""
            UPDATE meal_records SET
                food_name = ?,
                amount = ?,
                calories = ?,
                protein_g = ?,
                carbs_g = ?,
                fat_g = ?,
                ai_confidence = ?,
                ai_raw_response = ?
            WHERE id = ?
        """, (
            nutrition_data.get('food_name'),
            nutrition_data.get('amount'),
            nutrition_data.get('calories'),
            nutrition_data.get('protein_g'),
            nutrition_data.get('carbs_g'),
            nutrition_data.get('fat_g'),
            nutrition_data.get('confidence'),
            nutrition_data.get('_raw_response'),
            meal_id
        ))


def get_meals_by_record(daily_record_id: int) -> list[dict]:
    """获取某天所有餐食记录。"""
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM meal_records WHERE daily_record_id = ? ORDER BY created_at",
            (daily_record_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def delete_meal(meal_id: int) -> None:
    """删除一条餐食记录。"""
    with _get_conn() as conn:
        conn.execute("DELETE FROM meal_records WHERE id = ?", (meal_id,))


# ==================== 聊天历史 ====================

def add_chat_message(role: str, content: str) -> int:
    """添加一条聊天消息。"""
    with _get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO chat_history (role, content) VALUES (?, ?)",
            (role, content)
        )
        return cur.lastrowid


def get_chat_history(limit: int = 50) -> list[dict]:
    """获取最近的 N 条聊天记录，按时间升序。"""
    with _get_conn() as conn:
        rows = conn.execute("""
            SELECT * FROM chat_history
            ORDER BY created_at ASC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]


def clear_chat_history() -> None:
    """清空聊天历史。"""
    with _get_conn() as conn:
        conn.execute("DELETE FROM chat_history")


# ==================== 统计数据 ====================

def get_stats_summary(start_date: str, end_date: str) -> dict:
    """
    返回统计摘要：
    {
        "avg_weight": float,
        "weight_change": float,
        "avg_sleep_hours": float,
        "total_exercise_min": int,
        "avg_daily_calories": float,
        "avg_protein_g": float,
        "avg_carbs_g": float,
        "avg_fat_g": float,
        "record_count": int,
        "trend_weight": [...],
        "trend_calories": [...],
        "trend_exercise": [...],
        "trend_sleep": [...],
    }
    """
    from utils import calc_sleep_hours

    records = get_records_range(start_date, end_date)

    weights = []
    calories = []
    exercise_mins = []
    sleep_hours = []

    weight_prev = None

    for r in records:
        # 体重
        if r.get('weight_kg') is not None:
            weights.append({'date': r['date'], 'value': r['weight_kg']})
            weight_prev = r['weight_kg']

        # 饮食 - 汇总该天的所有餐食
        daily_cal = sum(m.get('calories') or 0 for m in r.get('meals', []))
        if daily_cal > 0:
            calories.append({'date': r['date'], 'value': round(daily_cal, 1)})

        # 运动
        if r.get('exercise_min') is not None:
            exercise_mins.append({'date': r['date'], 'value': r['exercise_min']})

        # 睡眠
        if r.get('sleep_start') and r.get('sleep_end'):
            hours = calc_sleep_hours(r['sleep_start'], r['sleep_end'])
            sleep_hours.append({'date': r['date'], 'value': round(hours, 1)})

    # 计算平均值
    weight_values = [w['value'] for w in weights]
    cal_values = [c['value'] for c in calories]
    ex_values = [e['value'] for e in exercise_mins]
    sleep_values = [s['value'] for s in sleep_hours]

    # 蛋白质/碳水/脂肪平均值
    protein_vals = []
    carbs_vals = []
    fat_vals = []
    for r in records:
        for m in r.get('meals', []):
            if m.get('protein_g'):
                protein_vals.append(m['protein_g'])
            if m.get('carbs_g'):
                carbs_vals.append(m['carbs_g'])
            if m.get('fat_g'):
                fat_vals.append(m['fat_g'])

    avg_weight = round(sum(weight_values) / len(weight_values), 1) if weight_values else 0
    weight_change = round(weight_values[-1] - weight_values[0], 1) if len(weight_values) >= 2 else 0
    avg_sleep = round(sum(sleep_values) / len(sleep_values), 1) if sleep_values else 0
    total_ex = sum(ex_values) if ex_values else 0
    avg_cal = round(sum(cal_values) / len(cal_values), 1) if cal_values else 0

    return {
        "avg_weight": avg_weight,
        "weight_change": weight_change,
        "avg_sleep_hours": avg_sleep,
        "total_exercise_min": total_ex,
        "avg_daily_calories": avg_cal,
        "avg_protein_g": round(sum(protein_vals) / len(protein_vals), 1) if protein_vals else 0,
        "avg_carbs_g": round(sum(carbs_vals) / len(carbs_vals), 1) if carbs_vals else 0,
        "avg_fat_g": round(sum(fat_vals) / len(fat_vals), 1) if fat_vals else 0,
        "record_count": len(records),
        "trend_weight": weights,
        "trend_calories": calories,
        "trend_exercise": exercise_mins,
        "trend_sleep": sleep_hours,
    }
