#!/bin/bash

# ==========================================
# 银行股 RSI 指标每日计算脚本
# ==========================================

# 1. 设置环境
PYTHON_EXEC="/root/miniconda3/bin/python"
WORK_DIR="/root/bank_rsi"

echo "------------------------------------------------"
echo ">> [RSI任务] 开始执行: $(date)"

# 2. 进入目录
cd $WORK_DIR

# 3. 执行分析器 (只负责计算 RSI，不抓原始数据)
# 这一步会从数据库读取 nt_project 抓好的数据，算出 RSI 后存回去
$PYTHON_EXEC bank_rsi_analyzer.py

echo ">> [RSI任务] 计算完成: $(date)"
echo "------------------------------------------------"
