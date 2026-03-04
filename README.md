# A股量化交易系统

基于 FastAPI + ECharts 的 A 股量化交易分析平台，数据源为新浪财经实时行情 API。

## 功能

- **📊 市场总览** — 涨幅榜、跌幅榜、成交量排行
- **🔍 选股筛选** — 按板块筛选（沪市主板/深市主板/创业板/科创板）
- **📈 K线图表** — 日K/周K/月K，支持 MA/MACD/KDJ/布林带指标叠加
- **🧪 策略回测** — 双均线交叉、MACD、RSI 超买超卖、布林带突破
- **⭐ 自选股** — 添加/删除自选股，实时行情刷新

## 技术栈

| 组件 | 技术 |
|------|------|
| 后端 | FastAPI + Uvicorn |
| 前端 | 原生 HTML/CSS/JS + ECharts |
| 数据源 | 新浪财经实时行情 API |
| 数据库 | SQLite (aiosqlite) |
| 指标计算 | NumPy + Pandas (无需 ta-lib) |

## 快速开始

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务
python -m uvicorn app:app --host 0.0.0.0 --port 8899

# 或使用启动脚本（自动清除代理环境变量）
bash start.sh
```

浏览器打开 `http://localhost:8899` 即可使用。

## 项目结构

```
quant-app/
├── app.py              # FastAPI 主应用 & API 路由
├── sina_api.py          # 新浪财经数据源封装
├── indicators.py        # 技术指标 (SMA/EMA/MACD/RSI/BBANDS/KDJ)
├── backtest.py          # 策略回测引擎
├── database.py          # SQLite 数据库 (自选股持久化)
├── start.sh             # 启动脚本
├── requirements.txt
└── static/
    └── index.html       # 前端页面 (暗色主题)
```

## API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/stocks` | GET | 全市场行情列表（分页） |
| `/api/kline` | GET | K线数据 |
| `/api/kline_with_indicators` | GET | K线 + 技术指标 |
| `/api/screener` | GET | 选股筛选 |
| `/api/backtest` | POST | 策略回测 |
| `/api/watchlist` | GET | 获取自选股 |
| `/api/watchlist/add` | POST | 添加自选股 |
| `/api/watchlist/remove` | POST | 删除自选股 |
| `/api/realtime` | GET | 指定股票实时行情 |
| `/api/top_gainers` | GET | 涨幅榜 |
| `/api/top_losers` | GET | 跌幅榜 |
| `/api/top_volume` | GET | 成交量排行 |

## 回测策略

- **双均线交叉 (dual_ma)** — 短期均线上穿长期均线买入，下穿卖出
- **MACD策略 (macd)** — MACD线上穿信号线买入，下穿卖出
- **RSI超买超卖 (rsi)** — RSI < 30 买入，RSI > 70 卖出
- **布林带突破 (bbands)** — 价格触及下轨买入，触及上轨卖出

## 注意事项

- 数据来源为新浪财经免费 API，仅供学习研究使用
- 回测结果不代表实际交易收益，请勿用于实盘交易决策
- K线数据最多返回最近 1000 根

## License

MIT
