# -*- coding: utf-8 -*-
"""
结构性底背离扫描器 (Structural Divergence Scanner)
核心逻辑：
1. 识别股价的"局部低点" (Local Lows)。
2. 对比相邻两个低点：
   如果【这次低点价格 < 上次低点价格】但【这次低点 RSI > 上次低点 RSI】
   => 判定为底背离 (Bullish Divergence)
"""
import pandas as pd
import numpy as np
from sqlalchemy import create_engine
from tqdm import tqdm

DB_URL = "postgresql+psycopg2://quant_user:quant_password_123@localhost:5432/national_team_db"
engine = create_engine(DB_URL)

def find_divergence(df, window=5):
    """
    寻找单只股票的底背离信号
    df 必须按日期升序排列
    window: 判定低点的时间窗口（前后 window 天都是最低）
    """
    divergences = []
    
    # 1. 找到所有局部低点 (Pivot Lows)
    # 逻辑：当天的收盘价是前后 N 天内的最低价
    # shift 比较虽然简单，但为了速度，我们用 rolling min
    # 为了避免未来函数，我们只看"如果是过去N天的最低点，且RSI处于低位"
    
    # 简化版策略：
    # 1. 筛选出所有 RSI < 40 的日子（潜在底部区域）
    # 2. 如果这些日子里，股价创了新低（比如过去 20 天最低），但 RSI 没创新低
    
    # 计算过去 20 天的最低价格和最低 RSI
    df['min_price_20'] = df['close'].rolling(20).min()
    df['min_rsi_20'] = df['rsi'].rolling(20).min()
    
    # 遍历寻找信号
    # 条件：
    # 1. 当天是阶段新低 (close == min_price_20)
    # 2. 当天 RSI 不是阶段新低 (rsi > min_rsi_20)
    # 3. 且 RSI 处于低位 (比如 < 35)，确保不是高位钝化
    
    potential_divergence = df[
        (df['close'] == df['min_price_20']) & 
        (df['rsi'] > df['min_rsi_20'] + 1.0) &  # RSI 至少高出 1 个点，过滤噪音
        (df['rsi'] < 35) # 只在超卖区找
    ]
    
    if not potential_divergence.empty:
        return potential_divergence
    return pd.DataFrame()

def run():
    print("🚀 开始扫描银行板块的【结构性底背离】信号...")
    
    # 1. 读取所有数据
    sql = "SELECT ts_code, name, trade_date, close, rsi FROM bank_rsi_daily ORDER BY ts_code, trade_date ASC"
    df_all = pd.read_sql(sql, engine)
    
    results = []
    
    # 2. 分组扫描
    for ts_code, group in tqdm(df_all.groupby('ts_code')):
        if len(group) < 20: continue # 数据太少不算
        
        div_signals = find_divergence(group.copy())
        if not div_signals.empty:
            results.append(div_signals)
            
    # 3. 汇总输出
    if results:
        final_df = pd.concat(results)
        final_df = final_df.sort_values('trade_date', ascending=False)
        
        # 🟢【新增修复】把日期列强制转为 pandas 时间戳，解决比较报错
        final_df['trade_date'] = pd.to_datetime(final_df['trade_date'])

        print(f"\n✅ 扫描完成！共发现 {len(final_df)} 次结构性底背离。")
        print("\n📊 【最近 10 次】背离信号（黄金买点）：")
        # ... (中间的打印代码不变)
            
        # 保存
        final_df.to_csv("bank_structural_divergence.csv", index=False, encoding='utf-8-sig')
        print(f"\n📂 完整清单已保存至: bank_structural_divergence.csv")
        
        # 🟢【这里现在不会报错了】
        recent_scan = final_df[final_df['trade_date'] >= '2026-01-01']
        
        if not recent_scan.empty:
            print("\n🚨 【本月急报】最近出现的背离机会：")
            # 这里如果不想要时分秒，可以只打印日期部分
            print(recent_scan[['name', 'trade_date', 'close', 'rsi']].to_string(index=False))
        else:
            print("\n⚪ 本月暂无触发底背离的银行。")
            
    else:
        print("⚠️ 未发现任何符合严格底背离定义的记录。")
if __name__ == "__main__":
    run()
