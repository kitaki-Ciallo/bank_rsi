# -*- coding: utf-8 -*-
"""
🏦 银行股 RSI 狙击镜 (RSI Sniper Dashboard) v2.1
更新内容：
1. [优化] 移除详情页顶部的"返回排行榜"按钮，界面更清爽。
2. [新增] 详情页增加跳转"东方财富"行情的超链接。
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from sqlalchemy import create_engine
import datetime

# ================= 配置区域 =================
st.set_page_config(page_title="银行股 RSI 狙击镜", layout="wide", page_icon="🏦")
DB_URL = "postgresql+psycopg2://quant_user:quant_password_123@localhost:5432/national_team_db"

# 初始化 Session State
if 'page' not in st.session_state:
    st.session_state.page = 'ranking'
if 'target_code' not in st.session_state:
    st.session_state.target_code = None

# ================= 数据函数 =================

@st.cache_resource
def get_engine():
    return create_engine(DB_URL)

def get_eastmoney_url(ts_code):
    """生成东方财富个股链接"""
    code = str(ts_code)
    # 简单判断：6开头沪市(sh)，其他深市(sz)，银行股一般没有北交所
    prefix = 'sh' if code.startswith('6') else 'sz'
    return f"https://quote.eastmoney.com/{prefix}{code}.html"

def get_rsi_ranking():
    """获取全市场最新 RSI 排行"""
    engine = get_engine()
    sql = """
    SELECT 
        ts_code, name, close, rsi, trend_status, trade_date
    FROM bank_rsi_daily
    WHERE trade_date = (SELECT MAX(trade_date) FROM bank_rsi_daily)
    ORDER BY rsi ASC
    """
    try:
        return pd.read_sql(sql, engine)
    except:
        return pd.DataFrame()

def load_stock_data(ts_code):
    """读取单只股票的历史数据"""
    engine = get_engine()
    sql = """
    SELECT trade_date, close, price_change, rsi, trend_status 
    FROM bank_rsi_daily 
    WHERE ts_code = %(code)s 
    ORDER BY trade_date ASC
    """
    df = pd.read_sql(sql, engine, params={"code": ts_code})
    df['trade_date'] = pd.to_datetime(df['trade_date'])
    return df

def find_structural_divergence(df):
    """计算结构性底背离"""
    if df.empty: return pd.DataFrame()
    df['min_price_20'] = df['close'].rolling(20).min()
    df['min_rsi_20'] = df['rsi'].rolling(20).min()
    divergence = df[
        (df['close'] == df['min_price_20']) & 
        (df['rsi'] > df['min_rsi_20'] + 1.0) & 
        (df['rsi'] < 40)
    ].copy()
    return divergence

# ================= 页面视图函数 =================

def view_ranking():
    """页面 1: RSI 排行榜"""
    st.title("🏆 银行股 RSI 实时风云榜")
    
    df_rank = get_rsi_ranking()
    
    if df_rank.empty:
        st.error("数据库暂无数据，请先运行数据更新脚本！")
        return

    # 顶部统计
    latest_date = df_rank['trade_date'].iloc[0]
    st.caption(f"📅 数据更新于: {latest_date}")
    
    col1, col2, col3 = st.columns(3)
    oversold_count = len(df_rank[df_rank['rsi'] < 30])
    col1.metric("📉 超卖警戒 (RSI<30)", f"{oversold_count} 家")
    
    avg_rsi = df_rank['rsi'].mean()
    col2.metric("📊 板块平均 RSI", f"{avg_rsi:.2f}")
    
    lowest_stock = df_rank.iloc[0]
    col3.metric("👑 最便宜银行", f"{lowest_stock['name']} ({lowest_stock['rsi']:.1f})")

    st.divider()

    display_df = df_rank[['ts_code', 'name', 'close', 'rsi', 'trend_status']].copy()
    
    st.markdown("### 👇 点击表格行，跳转走势分析")
    
    event = st.dataframe(
        display_df,
        column_config={
            "ts_code": "代码",
            "name": "名称",
            "close": st.column_config.NumberColumn("现价", format="¥%.2f"),
            "rsi": st.column_config.ProgressColumn(
                "RSI 强度", 
                help="RSI越低越超卖 (红色危险/机会)", 
                format="%.2f", 
                min_value=0, 
                max_value=100
            ),
            "trend_status": "趋势形态"
        },
        use_container_width=True,
        hide_index=True,
        on_select="rerun", 
        selection_mode="single-row",
        height=600
    )

    if event.selection.rows:
        selected_index = event.selection.rows[0]
        selected_row = display_df.iloc[selected_index]
        st.session_state.target_code = selected_row['ts_code']
        st.session_state.target_name = selected_row['name']
        st.session_state.page = 'detail'
        st.rerun()

def view_detail():
    """页面 2: 个股趋势狙击镜"""
    ts_code = st.session_state.target_code
    ts_name = getattr(st.session_state, 'target_name', ts_code)

    # 🟢 布局优化：移除返回按钮，直接显示标题和外链
    col_title, col_link = st.columns([3, 1])
    
    with col_title:
        st.header(f"📊 {ts_name} ({ts_code}) RSI 趋势分析")
        
    with col_link:
        # 生成东方财富链接
        em_url = get_eastmoney_url(ts_code)
        st.markdown(f"""
        <div style="text-align: right; padding-top: 10px;">
            <a href="{em_url}" target="_blank" style="
                display: inline-block;
                padding: 0.5em 1em;
                color: white;
                background-color: #ff5722;
                border-radius: 4px;
                text-decoration: none;
                font-weight: bold;">
                🚀 跳转东方财富 F10
            </a>
        </div>
        """, unsafe_allow_html=True)

    df = load_stock_data(ts_code)
    if df.empty:
        st.warning("该股票暂无历史数据。")
        return

    div_points = find_structural_divergence(df)
    latest = df.iloc[-1]
    latest_rsi = latest['rsi']
    rsi_color = "red" if latest_rsi < 35 else "black"

    # 指标栏
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("当前价格", f"¥{latest['close']:.2f}")
    c2.metric("当前 RSI(14)", f"{latest_rsi:.2f}", delta_color="off")
    c3.metric("背离信号数", f"{len(div_points)} 次")
    c4.markdown(f"#### 状态: <span style='color:{rsi_color}'>{'🔥 狙击区' if latest_rsi < 35 else '观望'}</span>", unsafe_allow_html=True)

    # 绘图
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05, 
        row_heights=[0.7, 0.3], subplot_titles=("股价走势 & 黄金狙击线", "RSI(14) 强弱指标")
    )

    # 1. 股价图
    fig.add_trace(go.Scatter(x=df['trade_date'], y=df['close'], mode='lines', name='收盘价', line=dict(color='#2980b9', width=1.5)), row=1, col=1)
    
    # 变色红线
    sniper_df = df.copy()
    sniper_df.loc[sniper_df['rsi'] >= 35, 'close'] = None 
    fig.add_trace(go.Scatter(x=sniper_df['trade_date'], y=sniper_df['close'], mode='lines+markers', name='黄金狙击区 (RSI<35)', line=dict(color='#c0392b', width=3), marker=dict(size=4, color='#c0392b')), row=1, col=1)

    # 2. RSI 图
    fig.add_trace(go.Scatter(x=df['trade_date'], y=df['rsi'], mode='lines', name='RSI', line=dict(color='#8e44ad', width=1.5)), row=2, col=1)

    # 标记背离
    if not div_points.empty:
        # 上图：实心红点
        fig.add_trace(go.Scatter(x=div_points['trade_date'], y=div_points['close'], mode='markers', name='底背离信号', marker=dict(symbol='circle', size=8, color='#e74c3c', line=dict(width=1, color='white')), hovertemplate='日期: %{x}<br>价格: %{y}'), row=1, col=1)
        # 下图：实心绿点
        fig.add_trace(go.Scatter(x=div_points['trade_date'], y=div_points['rsi'], mode='markers', showlegend=False, marker=dict(symbol='circle', size=8, color='#2ecc71', line=dict(width=1, color='white')), hoverinfo='skip'), row=2, col=1)

    # 辅助线
    for y in [30, 70]: fig.add_hline(y=y, line_dash="dot", line_color="gray", opacity=0.5, row=2, col=1)
    fig.add_hline(y=35, line_dash="dash", line_color="#c0392b", line_width=2, annotation_text="黄金线 (35)", annotation_position="top left", row=2, col=1)

    fig.update_layout(height=700, hovermode="x unified", margin=dict(l=20, r=20, t=20, b=20), legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    zoom_start = df['trade_date'].iloc[-250] if len(df) > 250 else df['trade_date'].iloc[0]
    fig.update_xaxes(range=[zoom_start, df['trade_date'].iloc[-1]])

    st.plotly_chart(fig, use_container_width=True)
    
    # 历史记录
    with st.expander("📋 查看历史背离明细"):
        if not div_points.empty:
            show_df = div_points[['trade_date', 'close', 'price_change', 'rsi', 'trend_status']].copy()
            show_df['trade_date'] = show_df['trade_date'].dt.date
            st.dataframe(show_df.sort_values('trade_date', ascending=False), use_container_width=True)
        else:
            st.info("暂无历史背离记录")

# ================= 主控逻辑 =================

# 侧边栏：全局导航
with st.sidebar:
    st.markdown("### 🧭 快速导航")
    if st.button("🏠 回到排行榜"):
        st.session_state.page = 'ranking'
        st.rerun()
    
    st.divider()
    st.markdown("### 💡 使用说明")
    st.info("""
    1. **排行榜**：RSI 越低越值得关注。
    2. **狙击镜**：点击表格行进入。
    3. **外链**：点击右上角按钮跳转东方财富。
    4. **红线**：股价变红 = 极度超卖。
    """)

# 页面路由
if st.session_state.page == 'ranking':
    view_ranking()
elif st.session_state.page == 'detail':
    view_detail()
