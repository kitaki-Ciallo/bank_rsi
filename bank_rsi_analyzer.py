# -*- coding: utf-8 -*-
"""
银行股 RSI 专属分析器
功能：
1. 扫描所有带"银行"的股票
2. 基于 nt_market_data 计算 RSI(14)
3. 识别"股价下跌+RSI下降"趋势
4. 结果存入新表 bank_rsi_daily
"""

import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text, inspect
import datetime
from tqdm import tqdm

# ================= 配置区域 =================
DB_URL = "postgresql+psycopg2://quant_user:quant_password_123@localhost:5432/national_team_db"
RSI_WINDOW = 14

class BankRsiAnalyzer:
    def __init__(self):
        self.engine = create_engine(DB_URL)

    def get_bank_list(self):
        """从 stock_basic 获取所有银行股"""
        print("🔍 正在筛选银行板块股票...")
        sql = "SELECT ts_code, name FROM stock_basic WHERE name LIKE '%%银行%%'"
        df = pd.read_sql(sql, self.engine)
        print(f"✅ 找到 {len(df)} 只银行股")
        return df

    def get_market_data(self, ts_code_list):
        """批量获取行情数据"""
        print("📥 正在读取历史行情 (nt_market_data)...")
        # 转换 list 为 SQL 格式
        codes_tuple = tuple(ts_code_list)
        sql = f"""
        SELECT ts_code, trade_date, close, open 
        FROM nt_market_data 
        WHERE ts_code IN {codes_tuple}
        ORDER BY ts_code, trade_date ASC
        """
        return pd.read_sql(sql, self.engine)

    def calculate_rsi(self, series, window=14):
        """标准的 Wilder's RSI 计算公式"""
        delta = series.diff()
        gain = (delta.where(delta > 0, 0)).fillna(0)
        loss = (-delta.where(delta < 0, 0)).fillna(0)

        # 使用指数移动平均 (EWM)
        avg_gain = gain.ewm(com=window-1, min_periods=window).mean()
        avg_loss = loss.ewm(com=window-1, min_periods=window).mean()

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return rsi

    def analyze_trend(self, df_group):
        """
        针对单只股票进行分析
        df_group 必须是按日期排序好的
        """
        # 1. 计算 RSI
        df_group['rsi'] = self.calculate_rsi(df_group['close'], RSI_WINDOW)
        
        # 2. 计算每日变动
        df_group['price_change'] = df_group['close'].diff()
        df_group['rsi_change'] = df_group['rsi'].diff()
        
        # 3. 判断状态
        # 状态逻辑：
        # - Down-Down: 股价跌，RSI 跌 (极弱/顺势下跌)
        # - Down-Up:   股价跌，RSI 涨 (底背离 - 关注!)
        # - Up-Up:     股价涨，RSI 涨 (顺势上涨)
        # - Up-Down:   股价涨，RSI 跌 (顶背离 - 风险)
        
        def get_status(row):
            if pd.isna(row['price_change']) or pd.isna(row['rsi_change']):
                return "Wait"
            
            p_chg = row['price_change']
            r_chg = row['rsi_change']
            
            if p_chg < 0 and r_chg < 0:
                return "↘️ 顺势下跌" # 你的需求：股价下跌rsi下降
            elif p_chg < 0 and r_chg > 0:
                return "✨ 底背离(关注)"
            elif p_chg > 0 and r_chg > 0:
                return "↗️ 顺势上涨"
            elif p_chg > 0 and r_chg < 0:
                return "⚠️ 顶背离"
            else:
                return "震荡"

        df_group['trend_status'] = df_group.apply(get_status, axis=1)
        
        # 4. 只保留最近 60 天的数据入库（节省空间，或者全量也可以）
        # 这里我们全量保留，但在展示时取最新的
        return df_group

    def run(self):
        # 1. 获取名单
        banks = self.get_bank_list()
        if banks.empty:
            print("❌ 未找到银行股，请检查 stock_basic 表是否为空")
            return

        ts_codes = banks['ts_code'].tolist()
        name_map = dict(zip(banks['ts_code'], banks['name']))

        # 2. 获取数据
        df_all = self.get_market_data(ts_codes)
        if df_all.empty:
            print("❌ nt_market_data 表中没有这些银行的数据")
            return

        print("🧮 正在计算 RSI 及趋势状态...")
        
        result_dfs = []
        
        # 按股票分组计算
        for ts_code, group in tqdm(df_all.groupby('ts_code')):
            # 确保按日期排序
            group = group.sort_values('trade_date')
            
            # 执行分析
            processed_group = self.analyze_trend(group.copy())
            
            # 补全名称（方便查看）
            processed_group['name'] = name_map.get(ts_code, '')
            
            result_dfs.append(processed_group)

        # 合并结果
        final_df = pd.concat(result_dfs)
        
        # 剔除 RSI 为空的行（前14天）
        final_df = final_df.dropna(subset=['rsi'])

        # 3. 入库
        print("💾 正在写入数据库表 [bank_rsi_daily] ...")
        try:
            # 替换模式，每次运行重算
            final_df.to_sql('bank_rsi_daily', self.engine, if_exists='replace', index=False)
            
            # 建立索引（加速查询）
            with self.engine.connect() as conn:
                conn.commit() # 确保前面的事务结束
                # conn.execute(text("CREATE INDEX IF NOT EXISTS idx_rsi_code ON bank_rsi_daily (ts_code)"))
                # conn.execute(text("CREATE INDEX IF NOT EXISTS idx_rsi_date ON bank_rsi_daily (trade_date)"))
            
            print(f"✅ 成功入库 {len(final_df)} 条数据！")
            
        except Exception as e:
            print(f"❌ 入库失败: {e}")

        # 4. 针对中国银行 (601988) 的特别展示
        self.show_example_report("601988")

    def show_example_report(self, target_code):
        print(f"\n📊 演示：{target_code} (中国银行) 最近 5 天走势")
        sql = text(f"""
            SELECT trade_date, close, price_change, rsi, trend_status 
            FROM bank_rsi_daily 
            WHERE ts_code = :code 
            ORDER BY trade_date DESC 
            LIMIT 5
        """)
        with self.engine.connect() as conn:
            result = conn.execute(sql, {"code": target_code}).fetchall()
            
            print(f"{'日期':<12} {'收盘':<8} {'涨跌':<8} {'RSI':<8} {'状态'}")
            print("-" * 50)
            for row in result:
                # row 是 tuple
                date_str = str(row[0])
                close = f"{row[1]:.2f}"
                chg = f"{row[2]:.2f}"
                rsi = f"{row[3]:.2f}"
                status = row[4]
                print(f"{date_str:<12} {close:<8} {chg:<8} {rsi:<8} {status}")

if __name__ == "__main__":
    BankRsiAnalyzer().run()
