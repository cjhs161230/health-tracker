"""健康追踪助手 — Streamlit 主入口"""

import json
import os

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots

import config
import database as db
import ai_service as ai
import utils
import export_service as export_svc

# ==================== 页面初始化 ====================

st.set_page_config(
    page_title=config.APP_NAME,
    page_icon=config.APP_ICON,
    layout="wide",
)

# 首次运行时初始化数据库和会话状态
db.init_db()

if "api_key_configured" not in st.session_state:
    st.session_state.api_key_configured = bool(config.DEEPSEEK_API_KEY)
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []
if "current_date" not in st.session_state:
    st.session_state.current_date = utils.get_today_str()
if "export_preview" not in st.session_state:
    st.session_state.export_preview = ""


# ==================== 侧边栏 ====================

def render_sidebar():
    """渲染侧边栏配置。"""
    with st.sidebar:
        st.markdown(f"## {config.APP_ICON} {config.APP_NAME}")
        st.caption("你的私人健康数据管家")

        st.divider()

        # API Key 配置
        st.markdown("### 🔑 API 配置")
        api_key = st.text_input(
            "DeepSeek API Key",
            type="password",
            value=config.DEEPSEEK_API_KEY,
            help="在 DeepSeek 官网注册获取",
            placeholder="sk-你的密钥",
        )
        if api_key:
            config.DEEPSEEK_API_KEY = api_key
            st.session_state.api_key_configured = True
            # 重置客户端
            ai._client = None
        else:
            st.session_state.api_key_configured = False
            st.warning(
                "⚠️ 未配置 API Key，AI 功能将不可用。\n\n"
                "可在侧边栏输入，或在 `.env` 文件中设置 `DEEPSEEK_API_KEY`。",
                icon="⚠️",
            )

        st.divider()

        # 快捷日期
        st.markdown("### 📅 快捷日期")
        if st.button("📅 跳转到今天", use_container_width=True):
            st.session_state.current_date = utils.get_today_str()
            st.rerun()

        if st.button("◀️ 前一天", use_container_width=True):
            from datetime import datetime, timedelta
            d = datetime.strptime(st.session_state.current_date, "%Y-%m-%d")
            d -= timedelta(days=1)
            st.session_state.current_date = d.strftime("%Y-%m-%d")
            st.rerun()

        if st.button("▶️ 后一天", use_container_width=True):
            from datetime import datetime, timedelta
            d = datetime.strptime(st.session_state.current_date, "%Y-%m-%d")
            d += timedelta(days=1)
            st.session_state.current_date = d.strftime("%Y-%m-%d")
            st.rerun()

        st.divider()
        st.caption(f"v1.0 | 数据存储于 `{config.DB_PATH}`")


# ==================== 标签页1：数据录入 ====================

def render_input_tab():
    """📝 数据录入标签页。"""
    st.markdown("## 📝 数据录入")
    st.caption("记录每日健康数据，AI 自动解析饮食营养")

    current_date = st.session_state.current_date

    # 日期导航
    col1, col2, col3 = st.columns([1, 3, 1])
    with col1:
        if st.button("◀", use_container_width=True):
            from datetime import datetime, timedelta
            d = datetime.strptime(current_date, "%Y-%m-%d")
            d -= timedelta(days=1)
            st.session_state.current_date = d.strftime("%Y-%m-%d")
            st.rerun()
    with col2:
        selected_date = st.date_input(
            "选择日期",
            value=pd.Timestamp(current_date),
            max_value=pd.Timestamp(utils.get_today_str()),
            label_visibility="collapsed",
        )
        st.session_state.current_date = selected_date.strftime("%Y-%m-%d")
    with col3:
        if st.button("▶", use_container_width=True):
            from datetime import datetime, timedelta
            d = datetime.strptime(current_date, "%Y-%m-%d")
            d += timedelta(days=1)
            st.session_state.current_date = d.strftime("%Y-%m-%d")
            st.rerun()

    # 加载已有数据
    date_str = st.session_state.current_date
    existing = db.get_daily_record(date_str)

    st.divider()

    # 两列布局：基础指标 + 运动
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("### ⚖️ 基础指标")

        # 体重
        weight_val = existing.get('weight_kg') if existing else None
        weight = st.number_input(
            "体重 (kg)",
            min_value=config.WEIGHT_RANGE[0],
            max_value=config.WEIGHT_RANGE[1],
            value=float(weight_val) if weight_val else 70.0,
            step=0.1,
            format="%.1f",
            help=f"合理范围 {config.WEIGHT_RANGE[0]}-{config.WEIGHT_RANGE[1]}kg",
        )
        # 体重实时校验
        valid_w, msg_w = utils.validate_weight(weight)
        if not valid_w:
            st.error(f"⚠️ {msg_w}")

        # 睡眠时间
        sleep_start = existing.get('sleep_start') if existing else ""
        sleep_end = existing.get('sleep_end') if existing else ""
        ss_col, se_col = st.columns(2)
        with ss_col:
            sleep_start = st.text_input("入睡时间", value=sleep_start or "23:00", placeholder="例如 23:00",
                                        help="24小时制，格式：小时:分钟")
            valid_ss, _ = utils.validate_time(sleep_start)
            if not valid_ss:
                st.error("⚠️ 格式错误，请输入 小时:分钟（如 23:00）")
        with se_col:
            sleep_end = st.text_input("起床时间", value=sleep_end or "07:00", placeholder="例如 07:00",
                                      help="24小时制，格式：小时:分钟")
            valid_se, _ = utils.validate_time(sleep_end)
            if not valid_se:
                st.error("⚠️ 格式错误，请输入 小时:分钟（如 07:00）")
            if valid_ss and valid_se and sleep_start and sleep_end:
                sleep_h = utils.calc_sleep_hours(sleep_start, sleep_end)
                st.caption(f"💤 预计睡眠时长：**{sleep_h} 小时**")

        # 睡眠质量
        sleep_quality = existing.get('sleep_quality') if existing else 3
        sleep_quality = st.select_slider(
            "睡眠质量",
            options=config.SLEEP_QUALITY_OPTIONS,
            value=sleep_quality,
            format_func=lambda x: {1: "😫 很差", 2: "😞 较差", 3: "😐 一般",
                                   4: "😊 较好", 5: "😄 很好"}[x],
        )

        # 心情评分
        mood = existing.get('mood') if existing else 3
        mood = st.select_slider(
            "今日心情",
            options=config.MOOD_OPTIONS,
            value=mood,
            format_func=lambda x: {1: "😫 很差", 2: "😞 较差", 3: "😐 一般",
                                   4: "😊 较好", 5: "😄 很好"}[x],
        )

    with col_right:
        st.markdown("### 🏃 运动记录")

        exercise_type = existing.get('exercise_type') if existing else ""
        exercise_type = st.selectbox(
            "运动类型",
            options=[""] + config.EXERCISE_TYPE_OPTIONS,
            index=(config.EXERCISE_TYPE_OPTIONS.index(exercise_type) + 1
                   if exercise_type in config.EXERCISE_TYPE_OPTIONS else 0),
        )

        exercise_min = existing.get('exercise_min') if existing else 30
        exercise_min = st.number_input(
            "运动时长（分钟）",
            min_value=0, max_value=480, value=int(exercise_min) if exercise_min else 30, step=5,
        )

        exercise_intensity = existing.get('exercise_intensity') if existing else "中"
        exercise_intensity = st.radio(
            "运动强度",
            options=config.EXERCISE_INTENSITY_OPTIONS,
            index=config.EXERCISE_INTENSITY_OPTIONS.index(exercise_intensity)
            if exercise_intensity in config.EXERCISE_INTENSITY_OPTIONS else 1,
            horizontal=True,
        )

    st.divider()

    # ===== 饮食记录 =====
    st.markdown("### 🍽️ 饮食记录")

    if existing:
        meals = db.get_meals_by_record(existing['id'])
    else:
        meals = []

    # 显示已记录的餐食
    if meals:
        for m in meals:
            meal_icons = {"早餐": "🥣", "午餐": "🥩", "晚餐": "🍜", "加餐": "🍪"}
            icon = meal_icons.get(m['meal_type'], "🍽️")

            # 判断是否有实际营养数据
            has_nutrition = m.get('calories') is not None and m['calories'] > 0

            # 判断是否为 AI 自动解析（有原始响应说明是 AI 算的）
            is_ai_estimated = bool(m.get('ai_raw_response'))

            # 始终显示用户的原始描述，不简化
            display_text = m['description']

            if has_nutrition:
                cal_str = f"{m['calories']:.0f}kcal"
                protein_str = f"蛋白{m['protein_g']:.1f}g" if m.get('protein_g') else ""
                carbs_str = f"碳水{m['carbs_g']:.1f}g" if m.get('carbs_g') else ""
                fat_str = f"脂肪{m['fat_g']:.1f}g" if m.get('fat_g') else ""
                label = "📐 预估: " if is_ai_estimated else ""
                nutrition_str = f" | {label}{cal_str}"
                if protein_str or carbs_str or fat_str:
                    nutrition_str += f" | {protein_str} {carbs_str} {fat_str}"
            else:
                nutrition_str = ""

            with st.container(border=True):
                cols = st.columns([6, 1, 1])
                with cols[0]:
                    st.markdown(f"{icon} **{m['meal_type']}**：{display_text}{nutrition_str}")
                with cols[1]:
                    if st.button("✏️", key=f"edit_{m['id']}", help="编辑营养数据"):
                        st.session_state[f"editing_meal_{m['id']}"] = True
                with cols[2]:
                    if st.button("🗑️", key=f"del_{m['id']}", help="删除"):
                        db.delete_meal(m['id'])
                        st.rerun()

            # 编辑区域（展开）
            if st.session_state.get(f"editing_meal_{m['id']}"):
                with st.expander("✏️ 编辑营养数据", expanded=True):
                    ec1, ec2, ec3, ec4 = st.columns(4)
                    with ec1:
                        new_cal = st.number_input("热量 (kcal)", value=float(m.get('calories') or 0),
                                                  key=f"cal_{m['id']}")
                    with ec2:
                        new_protein = st.number_input("蛋白质 (g)", value=float(m.get('protein_g') or 0),
                                                      key=f"pro_{m['id']}")
                    with ec3:
                        new_carbs = st.number_input("碳水 (g)", value=float(m.get('carbs_g') or 0),
                                                    key=f"car_{m['id']}")
                    with ec4:
                        new_fat = st.number_input("脂肪 (g)", value=float(m.get('fat_g') or 0),
                                                  key=f"fat_{m['id']}")
                    if st.button("💾 保存修改", key=f"save_{m['id']}"):
                        db.update_meal_nutrition(m['id'], {
                            'food_name': m.get('food_name'),
                            'amount': m.get('amount'),
                            'calories': new_cal,
                            'protein_g': new_protein,
                            'carbs_g': new_carbs,
                            'fat_g': new_fat,
                            'confidence': m.get('ai_confidence', 'low'),
                        })
                        st.session_state[f"editing_meal_{m['id']}"] = False
                        st.rerun()
    else:
        st.info("📭 暂无饮食记录，请在下方添加")

    # 添加餐食
    st.markdown("#### ➕ 添加餐食")
    meal_type = st.selectbox("餐次", options=config.MEAL_TYPE_OPTIONS, key="new_meal_type")
    meal_desc = st.text_area(
        "食物描述",
        placeholder="例：一碗米饭，红烧肉，炒青菜，一个苹果",
        key="new_meal_desc",
    )

    col_ai, col_manual = st.columns([1, 1])

    with col_ai:
        ai_btn = st.button("🤖 AI 自动解析营养", use_container_width=True,
                           disabled=not st.session_state.api_key_configured or not meal_desc.strip())

    with col_manual:
        manual_btn = st.button("💾 手动填写营养", use_container_width=True,
                               disabled=not meal_desc.strip())

    # 手动填写区域（展开/折叠）
    show_manual = st.checkbox("✏️ 手动填写模式", key="show_manual_fields")

    manual_data = {}
    if show_manual:
        mc1, mc2, mc3, mc4, mc5 = st.columns(5)
        with mc1:
            manual_data['food_name'] = st.text_input("食物名", placeholder="红烧肉")
        with mc2:
            manual_data['amount'] = st.text_input("分量", placeholder="约100g")
        with mc3:
            manual_data['calories'] = st.number_input("热量 (kcal)", min_value=0.0, value=0.0, step=10.0)
        with mc4:
            manual_data['protein_g'] = st.number_input("蛋白 (g)", min_value=0.0, value=0.0, step=1.0)
        with mc5:
            manual_data['carbs_g'] = st.number_input("碳水 (g)", min_value=0.0, value=0.0, step=1.0)
        mc6, mc7 = st.columns([1, 1])
        with mc6:
            manual_data['fat_g'] = st.number_input("脂肪 (g)", min_value=0.0, value=0.0, step=1.0)

    # 处理 AI 解析
    if ai_btn:
        if not st.session_state.api_key_configured:
            st.error("⚠️ 请先在侧边栏配置 DeepSeek API Key")
        else:
            with st.spinner("🤖 AI 正在分析营养成分..."):
                try:
                    result = ai.parse_meal_nutrition(meal_desc, meal_type)
                    # 先确保有 daily_record
                    record_id = db.upsert_daily_record(date_str)
                    # 添加餐食
                    db.add_meal(record_id, meal_type, meal_desc, ai_result=result)
                    st.success("✅ AI 解析完成并保存！")
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ 解析失败：{e}")

    # 处理手动保存
    if manual_btn and show_manual:
        record_id = db.upsert_daily_record(date_str)
        db.add_meal(record_id, meal_type, meal_desc, ai_result={
            'food_name': manual_data.get('food_name') or meal_desc,
            'amount': manual_data.get('amount', ''),
            'calories': manual_data.get('calories', 0),
            'protein_g': manual_data.get('protein_g', 0),
            'carbs_g': manual_data.get('carbs_g', 0),
            'fat_g': manual_data.get('fat_g', 0),
            'confidence': 'low',
        })
        st.success("✅ 餐食已保存！")
        st.rerun()

    st.divider()

    # 备注
    st.markdown("### 📝 备注")
    notes = st.text_area(
        "今日备注（可选）",
        value=existing.get('notes', '') if existing else '',
        placeholder="今天感觉如何？有什么想记录的？",
        max_chars=500,
    )

    # 保存按钮
    if st.button("💾 保存今日记录", type="primary", use_container_width=True):
        try:
            db.upsert_daily_record(
                date_str,
                weight_kg=weight,
                sleep_start=sleep_start if sleep_start else None,
                sleep_end=sleep_end if sleep_end else None,
                sleep_quality=sleep_quality,
                exercise_type=exercise_type if exercise_type else None,
                exercise_min=exercise_min if exercise_min > 0 else None,
                exercise_intensity=exercise_intensity if exercise_type else None,
                mood=mood,
                notes=notes if notes else None,
            )
            st.success(f"✅ {date_str} 的记录已保存！")
        except Exception as e:
            st.error(f"❌ 保存失败：{e}")


# ==================== 标签页2：仪表盘 ====================

def render_dashboard_tab():
    """📊 仪表盘标签页。"""
    st.markdown("## 📊 健康仪表盘")
    st.caption("可视化你的健康趋势，AI 生成智能报告")

    # 时间范围选择
    col1, col2, col3 = st.columns([2, 2, 3])
    with col1:
        range_option = st.selectbox(
            "时间范围",
            options=["最近 7 天", "最近 30 天", "自定义"],
            index=0,
        )
    with col2:
        if range_option == "自定义":
            date_range = st.date_input(
                "选择日期范围",
                value=(
                    pd.Timestamp(utils.get_today_str()) - pd.Timedelta(days=7),
                    pd.Timestamp(utils.get_today_str()),
                ),
            )
            if len(date_range) == 2:
                start_date = date_range[0].strftime("%Y-%m-%d")
                end_date = date_range[1].strftime("%Y-%m-%d")
            else:
                start_date, end_date = utils.get_date_range(7)
        else:
            days = 7 if "7" in range_option else 30
            start_date, end_date = utils.get_date_range(days)
            st.caption(f"{start_date} ~ {end_date}")
    with col3:
        st.markdown("")  # 占位对齐

    # 获取数据
    records = db.get_records_range(start_date, end_date)
    stats = db.get_stats_summary(start_date, end_date)

    if not records:
        st.warning("📭 所选时间范围内暂无数据，请先到「数据录入」页面添加记录。")
        return

    # 概览卡片
    st.markdown("### 📊 概览")
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        weight_val = stats['avg_weight']
        weight_change = stats['weight_change']
        change_str = utils.format_weight_change(weight_change)
        trend_emoji = "📈" if weight_change > 0 else ("📉" if weight_change < 0 else "➡️")
        if weight_val > 0:
            st.metric(
                label="⚖️ 平均体重",
                value=f"{weight_val} kg",
                delta=f"{change_str}（期内）",
            )
        else:
            st.metric(label="⚖️ 平均体重", value="暂无数据")

    with c2:
        avg_cal = stats['avg_daily_calories']
        if avg_cal > 0:
            st.metric(label="🔥 日均热量", value=f"{avg_cal:.0f} kcal")
        else:
            st.metric(label="🔥 日均热量", value="暂无数据")

    with c3:
        total_ex = stats['total_exercise_min']
        ex_days = sum(1 for r in records if r.get('exercise_min'))
        if total_ex > 0:
            st.metric(
                label="🏃 运动",
                value=f"{total_ex} 分钟",
                delta=f"{ex_days}/{len(records)} 天",
            )
        else:
            st.metric(label="🏃 运动", value="暂无数据")

    with c4:
        avg_sleep = stats['avg_sleep_hours']
        if avg_sleep > 0:
            st.metric(label="😴 平均睡眠", value=f"{avg_sleep} 小时")
        else:
            st.metric(label="😴 平均睡眠", value="暂无数据")

    # 图表
    st.markdown("### 📈 趋势图表")

    # 4 个图表：2x2 网格
    g1, g2 = st.columns(2)
    g3, g4 = st.columns(2)

    with g1:
        _plot_weight_chart(stats['trend_weight'])
    with g2:
        _plot_calories_chart(stats['trend_calories'])
    with g3:
        _plot_nutrition_pie_chart(records)
    with g4:
        _plot_exercise_sleep_chart(stats['trend_exercise'], stats['trend_sleep'])

    st.divider()

    # AI 报告生成
    st.markdown("### 🤖 AI 报告")
    rcol1, rcol2 = st.columns([1, 1])

    with rcol1:
        daily_report_btn = st.button(
            "📋 生成今日日报",
            use_container_width=True,
            disabled=not st.session_state.api_key_configured,
        )
    with rcol2:
        weekly_report_btn = st.button(
            "📊 生成本周周报",
            use_container_width=True,
            disabled=not st.session_state.api_key_configured,
        )

    report_content = st.session_state.get("report_content", "")

    if daily_report_btn:
        today = utils.get_today_str()
        today_data = db.get_daily_record(today)
        if today_data:
            with st.spinner("🤖 AI 正在生成日报..."):
                try:
                    report = ai.generate_daily_report(today, today_data)
                    st.session_state["report_content"] = report
                except Exception as e:
                    st.error(f"❌ 日报生成失败：{e}")
        else:
            st.warning("⚠️ 今天暂无数据，请先录入再生成日报")

    if weekly_report_btn:
        w_start, w_end = utils.get_date_range(7)
        w_records = db.get_records_range(w_start, w_end)
        if w_records:
            w_stats = db.get_stats_summary(w_start, w_end)
            with st.spinner("🤖 AI 正在生成周报..."):
                try:
                    report = ai.generate_weekly_report(w_start, w_end, w_records, w_stats)
                    st.session_state["report_content"] = report
                except Exception as e:
                    st.error(f"❌ 周报生成失败：{e}")
        else:
            st.warning("⚠️ 最近 7 天暂无数据，请先录入再生成周报")

    if st.session_state.get("report_content"):
        report_content = st.session_state["report_content"]
        with st.container(border=True):
            st.markdown(report_content)

        rc1, rc2, rc3 = st.columns([1, 1, 2])
        with rc1:
            # 复制报告（使用 text_area 辅助）
            st.code(report_content, language="markdown", line_numbers=False)
            st.caption("👆 可复制上方 Markdown 内容")
        with rc2:
            if st.button("💬 追问此报告 → 跳转 AI 顾问", use_container_width=True):
                # 将报告内容添加到聊天中作为上下文
                st.session_state.chat_messages = [
                    {"role": "assistant",
                     "content": f"以下是最新生成的报告，你可以基于此追问：\n\n{report_content[:500]}..."}
                ]
                st.session_state["active_tab"] = "AI 顾问"
                st.rerun()
        with rc3:
            st.markdown("")


def _plot_weight_chart(trend_data: list[dict]):
    """绘制体重变化折线图。"""
    if not trend_data:
        st.info("📭 暂无体重数据")
        return
    df = pd.DataFrame(trend_data)
    fig = px.line(
        df, x='date', y='value',
        title="⚖️ 体重变化趋势",
        labels={'date': '日期', 'value': '体重 (kg)'},
        markers=True,
    )
    fig.update_layout(
        height=280,
        margin=dict(l=10, r=10, t=35, b=30),
        xaxis=dict(tickangle=-30, tickfont=dict(size=10)),
        yaxis=dict(tickfont=dict(size=10)),
        title=dict(font=dict(size=14)),
        hoverlabel=dict(font=dict(size=12)),
    )
    fig.update_traces(hovertemplate="日期：%{x}<br>体重：%{y}kg<extra></extra>")
    st.plotly_chart(fig, use_container_width=True, config={'staticPlot': True})


def _plot_calories_chart(trend_data: list[dict]):
    """绘制每日热量柱状图。"""
    if not trend_data:
        st.info("📭 暂无饮食数据")
        return
    df = pd.DataFrame(trend_data)
    fig = px.bar(
        df, x='date', y='value',
        title="🔥 每日热量摄入",
        labels={'date': '日期', 'value': '热量 (kcal)'},
        color='value',
        color_continuous_scale='YlOrRd',
    )
    fig.update_layout(
        height=280,
        margin=dict(l=10, r=10, t=35, b=30),
        xaxis=dict(tickangle=-30, tickfont=dict(size=10)),
        yaxis=dict(tickfont=dict(size=10)),
        title=dict(font=dict(size=14)),
        showlegend=False,
        bargap=0.4,
        hoverlabel=dict(font=dict(size=12)),
    )
    fig.update_traces(hovertemplate="日期：%{x}<br>热量：%{y}kcal<extra></extra>")
    st.plotly_chart(fig, use_container_width=True, config={'staticPlot': True})


def _plot_nutrition_pie_chart(records: list[dict]):
    """绘制营养素比例饼图。"""
    total_protein = 0
    total_carbs = 0
    total_fat = 0
    for r in records:
        for m in r.get('meals', []):
            total_protein += m.get('protein_g') or 0
            total_carbs += m.get('carbs_g') or 0
            total_fat += m.get('fat_g') or 0

    if total_protein == 0 and total_carbs == 0 and total_fat == 0:
        st.info("📭 暂无营养数据")
        return

    fig = px.pie(
        values=[total_protein, total_carbs, total_fat],
        names=["蛋白质", "碳水化合物", "脂肪"],
        title="🍽️ 三大营养素比例",
        color_discrete_sequence=['#FF6B6B', '#4ECDC4', '#FFD93D'],
    )
    fig.update_traces(textinfo='label+percent', textfont_size=12)
    fig.update_layout(
        height=280,
        margin=dict(l=10, r=10, t=35, b=10),
        title=dict(font=dict(size=14)),
        legend=dict(font=dict(size=10)),
    )
    st.plotly_chart(fig, use_container_width=True, config={'staticPlot': True})


def _plot_exercise_sleep_chart(exercise_data: list[dict], sleep_data: list[dict]):
    """绘制运动 & 睡眠双 Y 轴折线图。"""
    if not exercise_data and not sleep_data:
        st.info("📭 暂无运动/睡眠数据")
        return

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    if exercise_data:
        df_ex = pd.DataFrame(exercise_data)
        fig.add_trace(
            go.Bar(x=df_ex['date'], y=df_ex['value'], name="运动 (分钟)",
                   marker_color='#4ECDC4', opacity=0.7,
                   hovertemplate="日期：%{x}<br>运动：%{y} 分钟<extra></extra>"),
            secondary_y=False,
        )

    if sleep_data:
        df_sleep = pd.DataFrame(sleep_data)
        fig.add_trace(
            go.Scatter(x=df_sleep['date'], y=df_sleep['value'], name="睡眠 (小时)",
                       mode='lines+markers', line=dict(color='#FF6B6B', width=3),
                       marker=dict(size=8),
                       hovertemplate="日期：%{x}<br>睡眠：%{y} 小时<extra></extra>"),
            secondary_y=True,
        )

    fig.update_layout(
        title=dict(text="📊 运动 & 睡眠", font=dict(size=14)),
        height=280,
        margin=dict(l=10, r=10, t=35, b=30),
        xaxis=dict(tickangle=-30, tickfont=dict(size=10)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                    font=dict(size=10)),
        bargap=0.4,
    )
    fig.update_xaxes(title_text="", tickfont=dict(size=10))
    fig.update_yaxes(title_text="运动 (分钟)", secondary_y=False, title_font=dict(size=10),
                     tickfont=dict(size=10))
    fig.update_yaxes(title_text="睡眠 (小时)", secondary_y=True, title_font=dict(size=10),
                     tickfont=dict(size=10))
    st.plotly_chart(fig, use_container_width=True, config={'staticPlot': True})


# ==================== 标签页3：AI 顾问 ====================

def render_advisor_tab():
    """🤖 AI 顾问标签页。"""
    st.markdown("## 🤖 AI 健康顾问")
    st.caption("基于你的真实数据，提供个性化的健康建议")

    if not st.session_state.api_key_configured:
        st.warning(
            "⚠️ 请先在侧边栏配置 DeepSeek API Key 后才能使用 AI 顾问功能。",
            icon="⚠️",
        )
        return

    # 加载最近 7 天数据作为上下文
    ctx_start, ctx_end = utils.get_date_range(7)
    context_records = db.get_records_range(ctx_start, ctx_end)

    # 上下文状态提示
    if context_records:
        st.success(f"✅ 已加载最近 {len(context_records)} 天的健康数据作为参考", icon="📊")
    else:
        st.info("💡 暂无近期数据，AI 仍可提供通用建议，但引用具体数据会更准确", icon="ℹ️")

    # 快捷问题
    st.markdown("#### ⚡ 快捷问题")
    qcols = st.columns(4)
    quick_questions = [
        "分析我的体重趋势",
        "推荐今天的晚餐",
        "我的睡眠质量如何",
        "帮我规划下周运动",
    ]
    for idx, q in enumerate(quick_questions):
        with qcols[idx]:
            if st.button(q, use_container_width=True):
                st.session_state[f"_quick_q"] = q

    # 显示对话
    st.markdown("#### 💬 对话")
    chat_container = st.container(height=400, border=True)

    with chat_container:
        for msg in st.session_state.chat_messages:
            if msg['role'] == 'user':
                st.markdown(
                    f"<div style='text-align:right;background:#e8f4fd;padding:10px;"
                    f"border-radius:10px;margin:5px 0;'>"
                    f"<b>😀 你</b><br>{msg['content']}</div>",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f"<div style='text-align:left;background:#f0f0f0;padding:10px;"
                    f"border-radius:10px;margin:5px 0;'>"
                    f"<b>🤖 AI 顾问</b><br>{msg['content']}</div>",
                    unsafe_allow_html=True,
                )

    # 输入区域
    input_col, btn_col = st.columns([5, 1])
    with input_col:
        user_input = st.text_input(
            "输入你的问题...",
            placeholder="例：我最近体重涨了，帮我分析一下原因",
            label_visibility="collapsed",
            key="advisor_input",
        )
    with btn_col:
        send_btn = st.button("发送", type="primary", use_container_width=True)

    # 检查是否有快捷问题待发送
    quick_q = st.session_state.pop("_quick_q", None)
    if quick_q:
        user_input = quick_q
        send_btn = True

    if send_btn and user_input:
        # 保存用户消息
        st.session_state.chat_messages.append({"role": "user", "content": user_input})
        db.add_chat_message("user", user_input)

        # 获取聊天历史（最近 20 条）
        chat_history = db.get_chat_history(limit=20)

        with st.spinner("🤖 AI 正在思考..."):
            try:
                reply = ai.chat_with_advisor(
                    user_message=user_input,
                    recent_records=context_records,
                    chat_history=chat_history,
                )
            except Exception as e:
                reply = f"❌ 抱歉，AI 回复失败：{e}"

        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        db.add_chat_message("assistant", reply)
        st.rerun()

    # 底部操作
    st.divider()
    ac1, ac2 = st.columns([1, 5])
    with ac1:
        if st.button("🗑️ 清空对话", use_container_width=True):
            st.session_state.chat_messages = []
            st.rerun()
    with ac2:
        if st.button("📋 导出对话", use_container_width=True):
            chat_text = "\n\n".join([
                f"{'😀 你' if m['role'] == 'user' else '🤖 AI顾问'}: {m['content']}"
                for m in st.session_state.chat_messages
            ])
            st.code(chat_text, language="text")
            st.caption("👆 可复制上方内容")


# ==================== 标签页4：数据导出 ====================

def render_export_tab():
    """📤 数据导出标签页。"""
    st.markdown("## 📤 数据导出")
    st.caption("将你的健康数据导出为多种格式")

    all_dates = db.get_all_dates()
    today = utils.get_today_str()

    if not all_dates:
        st.warning("📭 暂无数据可导出，请先在「数据录入」页面添加记录。")
        return

    # 步骤1：选择时间范围
    st.markdown("### 步骤1：选择时间范围")
    col1, col2, col3 = st.columns([2, 2, 3])

    with col1:
        start_date = st.date_input(
            "开始日期",
            value=pd.Timestamp(all_dates[0]),
            min_value=pd.Timestamp(all_dates[0]),
            max_value=pd.Timestamp(today),
        ).strftime("%Y-%m-%d")
    with col2:
        end_date = st.date_input(
            "结束日期",
            value=pd.Timestamp(today),
            min_value=pd.Timestamp(all_dates[0]),
            max_value=pd.Timestamp(today),
        ).strftime("%Y-%m-%d")
    with col3:
        st.markdown("##### 快捷选择")
        sc1, sc2, sc3, sc4 = st.columns(4)
        with sc1:
            if st.button("最近 7 天", use_container_width=True):
                s, e = utils.get_date_range(7)
                st.session_state["export_start"] = s
                st.session_state["export_end"] = e
                st.rerun()
        with sc2:
            if st.button("最近 30 天", use_container_width=True):
                s, e = utils.get_date_range(30)
                st.session_state["export_start"] = s
                st.session_state["export_end"] = e
                st.rerun()
        with sc3:
            if st.button("本月", use_container_width=True):
                from datetime import datetime
                now = datetime.now()
                s = now.strftime("%Y-%m-01")
                e = today
                st.session_state["export_start"] = s
                st.session_state["export_end"] = e
                st.rerun()
        with sc4:
            if st.button("全部", use_container_width=True):
                st.session_state["export_start"] = all_dates[0]
                st.session_state["export_end"] = today
                st.rerun()

    # 应用快捷选择
    export_start = st.session_state.get("export_start", start_date)
    export_end = st.session_state.get("export_end", end_date)

    records_for_export = db.get_records_range(export_start, export_end)
    meal_count = sum(len(r.get('meals', [])) for r in records_for_export)
    st.info(f"📊 共 **{len(records_for_export)}** 天记录，**{meal_count}** 餐", icon="📊")

    st.divider()

    # 步骤2：选择导出内容
    st.markdown("### 步骤2：选择导出内容")
    field_options = {
        "weight": "⚖️ 体重",
        "diet": "🍽️ 饮食（含营养）",
        "exercise": "🏃 运动",
        "sleep": "😴 睡眠",
        "mood": "😊 心情",
        "notes": "📝 备注",
    }

    default_fields = list(field_options.keys())
    selected_fields = []
    fcols = st.columns(3)
    for idx, (key, label) in enumerate(field_options.items()):
        with fcols[idx % 3]:
            if st.checkbox(label, value=True, key=f"field_{key}"):
                selected_fields.append(key)

    # 全选/取消全选
    sc1, sc2 = st.columns([1, 10])
    with sc1:
        if st.button("全选", use_container_width=True):
            for key in field_options:
                st.session_state[f"field_{key}"] = True
            st.rerun()
    with sc2:
        if st.button("取消全选", use_container_width=True):
            for key in field_options:
                st.session_state[f"field_{key}"] = False
            st.rerun()

    st.divider()

    # 步骤3：选择导出格式
    st.markdown("### 步骤3：选择导出格式")

    if not records_for_export:
        st.warning("⚠️ 所选范围内无数据")
        return

    # Markdown
    with st.container(border=True):
        mcol1, mcol2, mcol3 = st.columns([3, 1, 1])
        with mcol1:
            st.markdown("**📝 Markdown**")
            st.caption("适合人类阅读，也可直接喂给大模型")
        with mcol2:
            md_content = export_svc.export_data(
                records_for_export, export_start, export_end,
                "markdown", selected_fields,
            )
            st.download_button(
                "📥 下载 .md",
                data=md_content,
                file_name=f"健康数据_{export_start}_{export_end}.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with mcol3:
            if st.button("📋 复制", key="copy_md", use_container_width=True):
                st.session_state["export_preview"] = md_content
                st.info("✅ 已复制到预览区域（下方）")

    # CSV
    with st.container(border=True):
        ccol1, ccol2, ccol3 = st.columns([3, 1, 1])
        with ccol1:
            st.markdown("**📊 CSV**")
            st.caption("用 Excel / Numbers 打开，适合自己做数据分析")
        with ccol2:
            csv_content = export_svc.export_data(
                records_for_export, export_start, export_end,
                "csv", selected_fields,
            )
            st.download_button(
                "📥 下载 .csv",
                data=csv_content,
                file_name=f"健康数据_{export_start}_{export_end}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with ccol3:
            st.markdown("")

    # JSON
    with st.container(border=True):
        jcol1, jcol2, jcol3 = st.columns([3, 1, 1])
        with jcol1:
            st.markdown("**🔧 JSON**")
            st.caption("结构化数据，适合喂给程序或 API")
        with jcol2:
            json_content = export_svc.export_data(
                records_for_export, export_start, export_end,
                "json", selected_fields,
            )
            st.download_button(
                "📥 下载 .json",
                data=json_content,
                file_name=f"健康数据_{export_start}_{export_end}.json",
                mime="application/json",
                use_container_width=True,
            )
        with jcol3:
            if st.button("📋 复制", key="copy_json", use_container_width=True):
                st.session_state["export_preview"] = json_content
                st.info("✅ 已复制到预览区域（下方）")

    # AI 分析 Prompt
    with st.container(border=True):
        pcol1, pcol2, pcol3 = st.columns([3, 1, 1])
        with pcol1:
            st.markdown("**🤖 AI 分析 Prompt ⭐**")
            st.caption("数据 + 专业分析指令，一键粘贴给 ChatGPT/Claude/DeepSeek 等任意大模型")
        with pcol2:
            prompt_content = export_svc.export_data(
                records_for_export, export_start, export_end,
                "prompt", selected_fields,
            )
            st.download_button(
                "📥 下载 .md",
                data=prompt_content,
                file_name=f"AI分析_{export_start}_{export_end}.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with pcol3:
            if st.button("📋 一键复制", key="copy_prompt", type="primary",
                         use_container_width=True):
                st.session_state["export_preview"] = prompt_content
                st.info("✅ Prompt 已复制到下方预览区域！")

    st.divider()

    # 步骤4：预览
    st.markdown("### 步骤4：预览（前 10 条）")
    if st.session_state.get("export_preview"):
        preview_text = st.session_state["export_preview"]
        if len(preview_text) > 2000:
            preview_text = preview_text[:2000] + "\n\n...（内容较长，已截取前 2000 字符）"
        with st.container(border=True, height=300):
            st.markdown(preview_text)
    else:
        preview = export_svc.get_preview(records_for_export, selected_fields, max_items=5)
        with st.container(border=True, height=300):
            st.markdown(preview if preview else "（无数据预览）")
        st.caption("💡 点击上方「复制」或「一键复制」按钮，预览完整内容")


# ==================== 主函数 ====================

def main():
    """应用主入口。"""
    render_sidebar()

    # 4 个标签页
    tab_names = ["📝 数据录入", "📊 仪表盘", "🤖 AI 顾问", "📤 数据导出"]
    tab_functions = [render_input_tab, render_dashboard_tab, render_advisor_tab, render_export_tab]

    tabs = st.tabs(tab_names)

    for idx, tab in enumerate(tabs):
        with tab:
            tab_functions[idx]()


if __name__ == "__main__":
    main()
