# Kalman 动态对冲统计套利（CTA）

基于 **MetaTrader 5 + Python** 的 Kalman Filter 配对均值回归研究 / Demo 实盘栈：筛选 → 现实化回测 → Autotune → Top-N Demo Live → 研究仪表盘。

> 完整 H1 Top3 回测报告（含诊断图 PDF）：[`reports/H1_Kalman_Top3_回测报告/`](reports/H1_Kalman_Top3_回测报告/)

---

## 快速开始

```bash
py -3.12 -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

在 `.env` 中填写 MT5 **Demo** 凭证（`MT5_LOGIN` / `MT5_PASSWORD` / `MT5_SERVER`，可选 `MT5_PATH`）。勿将 `.env` 提交到 Git。

| 命令 | 说明 |
|------|------|
| `python scripts/run_backtest.py` | 正式 MT5 H1 回测 + ranking |
| `python scripts/run_backtest.py --synthetic` | 离线冒烟（仅 `outputs/synthetic/`） |
| `python scripts/run_autotune.py` | Train/test 网格寻参并重写 ranking |
| `python scripts/run_live.py` | Demo Live（Top-3，仅模拟账户） |
| `python scripts/run_api.py` | 研究 API `:8000` |
| `cd dashboard && npm i && npm run dev` | 前端 `:5173` |

```bash
pytest -q
```

主要目录：`cta/` 核心库 · `configs/` 配置 · `scripts/` 入口 · `api/` + `dashboard/` 控制台 · `reports/` 报告与 PDF · `tests/` 单测。

---

# Kalman 动态对冲统计套利策略 — H1 Top3 回测报告

| 项目 | 内容 |
|------|------|
| 策略名称 | Kalman Filter 动态 Beta 配对均值回归 |
| 研究周期 / 主时间框架 | H1（约 2025-09 ~ 2026-07，按品种对齐后有效样本约 4k–5k 根） |
| 初始资金 | 100,000 USD |
| 报告对象 | Ranking 按 Sharpe 排序的前三配对 |
| 回测引擎 | MT5 现实化引擎（次根 open + bar.spread 买卖价、tick 价值盈亏） |
| 参数来源 | Autotune 全局最优参数（70% train / 30% test）后全样本重跑 |

---

## 1. 策略设计

### 1.1 设计目标

在外汇与贵金属相关品种上，利用**协整/高相关配对**的短期价差偏离，做**均值回归**；对冲系数不固定，而由 **Kalman Filter** 实时估计，以适应结构漂移。

### 1.2 配对宇宙与筛选

- **品种池**：主要外汇交叉盘 + XAUUSD / XAGUSD 等（不可用品种如部分能源 CFD 自动跳过）。
- **筛选流程**：
  1. 滚动相关（窗口 500）：\(|\rho| \ge 0.55\)
  2. Engle–Granger 协整检验：\(p \le 0.10\)
  3. 按协整 p 值排序，最多保留 50 组候选
- 正式 H1 筛选后得到 **23** 组候选；本报告仅展开 Sharpe 最高的三组。

### 1.3 信号与仓位规则

观测方程：

\[
y_t = \beta_t x_t + \alpha_t + e_t
\]

- 状态 \((\beta_t, \alpha_t)\) 按随机游走演化，过程噪声由 `kalman.delta` 控制。
- 残差价差 \(e_t\) 在窗口 `z_window` 内标准化为 z-score。
- **开仓**：\(|z| \ge\) `entry_z`（做空/做多价差）
- **平仓**：\(|z| \le\) `exit_z`，或触及 `stop_z`，或超过 `max_hold_bars`
- **执行**：信号在 bar \(t\) 确认，成交于 bar \(t+1\) 开盘价，并按该 bar 的 `spread` 构造 ask/bid。

### 1.4 风险与定仓

- 单笔风险预算：`equity × risk_per_trade`（本回测 `risk_per_trade = 1%`，单配对回测时不再按 top_n 拆分）。
- **美元波动归一化**：按各腿近期价格波动 × `(tick_value / tick_size)` 估算每手美元波动，使高波动品种（如黄金）手数显著小于低波动外汇腿。
- 单腿上限：`max_lots_per_leg = 5.0`。

### 1.5 本报告使用的最优参数（Autotune）

| 参数 | 取值 |
|------|------|
| `entry_z` | 2.0 |
| `exit_z` | 0.25 |
| `z_window` | 90 |
| `stop_z` | 3.5 |
| `kalman_delta` | \(1\times10^{-4}\) |

Autotune 约束：训练段交易次数 \(\ge 30\)、最大回撤 \(\ge -35\%\)；网格规模 243；候选 23 对上的 mean train Sharpe ≈ **0.87**，mean test Sharpe ≈ **0.23**。

---

## 2. 策略原理

### 2.1 为何用配对而非单边趋势

相关货币对（或货币对与贵金属）常受共同宏观因子驱动。单独做多/做空某一腿会暴露方向风险；配对交易做的是**相对价值**，在对冲后主要暴露于价差回归。

### 2.2 为何用 Kalman 估计 Beta

静态 OLS 对冲在制度切换、波动结构变化时会失效。Kalman 将 \(\beta,\alpha\) 视为时变状态，用新价格逐步更新，使价差序列更接近“局部平稳”残差，从而 z-score 入场更稳定。

### 2.3 交易逻辑直觉

1. 价差大幅偏离历史均值（\(|z|\) 大）→ 认为短期错价；
2. 按当前 \(\beta\) 同时交易 Y 与 X，方向相反；
3. 价差向 0 收敛时平仓兑现；若继续发散触达止损 z 则认错离场。

### 2.4 成本与现实化假设

回测计入 **MT5 bar 点差** 对成交价的影响（佣金本配置为 0）。因此排名中的收益已扣除买卖价差摩擦，比“中价无成本”的研究回测更接近实盘。

---

## 3. 回测结果总览（H1 Top3）

初始权益均为 **100,000 USD**。指标来自 `outputs/H1/ranking.csv`（Autotune 后全样本重跑）。

| 排名 | 配对 | Sharpe | 总收益 | 年化波动 | 最大回撤 | 交易次数 | 胜率 | 期末权益 |
|:----:|------|-------:|-------:|---------:|---------:|---------:|-----:|---------:|
| 1 | EURJPY / AUDJPY | **2.33** | +20.59% | 9.9% | -5.4% | 202 | 57.9% | 120,593 |
| 2 | EURGBP / GBPJPY | **1.74** | +20.64% | 16.7% | -7.6% | 169 | 57.4% | 120,641 |
| 3 | NZDUSD / XAUUSD | **1.46** | +9.66% | 9.4% | -5.1% | 163 | 56.4% | 109,659 |

**要点**

- 三组均呈现正期望、胜率略高于 50%、回撤控制在约 5%–8%。
- 第 1、2 名收益接近（~+20%），但 EURJPY/AUDJPY 波动与回撤更小，故 Sharpe 明显更高。
- NZDUSD/XAUUSD 为跨资产（外汇–黄金）组合：黄金腿手数被波动定仓压得很小（见下），收益曲线更平缓。

---

## 4. 分配对详述与诊断图

诊断图自上而下依次为：**Kalman 价差 → z-score → \(\beta/\alpha\) 状态 → 权益曲线**。

### 4.1 EURJPY / AUDJPY（Sharpe 第 1）

| 指标 | 数值 |
|------|------|
| 样本区间（对齐后） | 2025-10-03 → 2026-07-24（约 4999 根 H1） |
| 净盈亏合计 | ≈ +20,593 USD |
| 单笔平均净盈亏 | ≈ +102 USD |
| 持仓中位长度 | 4 根 H1 |
| Y 手数（均值 / 区间） | 4.71 / [2.14, 5.00] |
| X 手数（均值 / 区间） | 4.97 / [3.88, 5.00] |

两腿均为日元交叉盘，相关性与协整结构稳定；权益曲线上升较平滑，最大回撤仅约 5.4%。

![EURJPY/AUDJPY 诊断图](reports/H1_Kalman_Top3_回测报告/figures/EURJPY_AUDJPY_diagnostics.png)

### 4.2 EURGBP / GBPJPY（Sharpe 第 2）

| 指标 | 数值 |
|------|------|
| 样本区间（对齐后） | 2025-10-03 → 2026-06-03（约 4093 根 H1） |
| 净盈亏合计 | ≈ +20,641 USD |
| 单笔平均净盈亏 | ≈ +122 USD |
| 持仓中位长度 | 4 根 H1 |
| Y 手数 | 基本打满上限 5.0 |
| X 手数（均值 / 区间） | 2.11 / [1.00, 4.14] |

收益与第 1 名接近，但年化波动更高（~16.7%），回撤约 7.6%，风险调整后排名第二。对冲腿 GBPJPY 手数明显小于 EURGBP，符合美元波动定仓逻辑。

![EURGBP/GBPJPY 诊断图](reports/H1_Kalman_Top3_回测报告/figures/EURGBP_GBPJPY_diagnostics.png)

### 4.3 NZDUSD / XAUUSD（Sharpe 第 3）

| 指标 | 数值 |
|------|------|
| 样本区间（对齐后） | 2025-09-18 → 2026-06-08（约 4218 根 H1） |
| 净盈亏合计 | ≈ +9,659 USD |
| 单笔平均净盈亏 | ≈ +59 USD |
| 持仓中位长度 | 3 根 H1 |
| Y（NZDUSD）手数 | 基本 5.0 |
| X（XAUUSD）手数（均值 / 区间） | **0.16** / [0.03, 0.32] |

黄金单手美元波动远高于纽元；定仓后 X 腿手数远小于外汇腿，总收益低于前两名，但回撤仍控制在约 5.1%，Sharpe 仍进入前三。实盘中该组合点差往往更宽，Live 侧需额外点差过滤。

![NZDUSD/XAUUSD 诊断图](reports/H1_Kalman_Top3_回测报告/figures/NZDUSD_XAUUSD_diagnostics.png)

---

## 5. 结论与使用建议

1. **策略有效性（研究样本内）**：在 MT5 点差假设下，H1 Top3 均实现正收益与可控回撤；最优交叉盘配对（EURJPY/AUDJPY）风险收益比最佳。
2. **定仓机制必要**：同风险预算下，黄金腿手数可压缩到 0.03–0.32，避免“每腿 1 手”导致的风险不对等。
3. **参数**：报告结果基于 Autotune 最优参数；默认 `strategy.yaml` 中部分信号参数可能不同，复现请以 `outputs/H1/autotune/best_params.yaml` 为准。
4. **局限**：
   - 样本外 test 段平均 Sharpe 低于 train，存在过拟合风险；
   - 佣金/滑点未额外加压；点差取自历史 bar，极端行情可能低估；
   - Top3 为**单配对独立回测**排序，Live Top-N 并行持仓会共享权益与相关性，组合回撤可能高于单配对。
5. **实盘（Demo）建议**：优先交易点差可控的交叉盘前两名；对 NZDUSD/XAUUSD 保持更严格点差上限或降低权重。

---

## 6. 附录：产物路径

| 文件 | 说明 |
|------|------|
| `outputs/H1/ranking.csv` | 全候选正式排名（本地生成，默认不入库） |
| `outputs/H1/autotune/best_params.yaml` | 寻参结果 |
| `outputs/H1/pairs/<Y>_<X>/` | 各配对 trades / equity / signals |
| `reports/H1_Kalman_Top3_回测报告/` | Markdown + PDF + 诊断图 |

*报告生成日期：2026-07-27*
