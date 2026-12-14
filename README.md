# US Stock Pulse / 美股脉搏 V1

中文美股收盘研究仪表盘。独立编写，参考市场复盘产品的功能思路，不复制原项目代码。Python 负责收盘数据采集和计算，纯 HTML/CSS/JavaScript 展示，GitHub Pages 静态托管。

## 1. 功能

- 四大指数：S&P 500、纳斯达克综合、道琼斯、Russell 2000。
- 六因子情绪评分、上涨/下跌/平盘、20/50/200日均线、52周收盘新高/新低。
- 30/60/120交易日情绪与 SPY 双轴图。
- 11大行业ETF热力图（1/5/20日切换）、主题ETF、市场风格及相对SPY收益差。
- 股票扫描：涨跌5%、涨10%/20%占比、20/60/252日收盘突破、放量2倍、连涨3日、昨日强势股延续；支持搜索、筛选、排序和分页。
- VIX、美元指数、黄金/原油ETF、2/10年期美国国债收益率、高收益债利差。
- 深浅主题、手机响应式、无外部前端CDN、无前端API Key。

## 2. 本地运行（推荐 Python 3.12）

解压后打开终端，进入 `us-stock-pulse` 文件夹：

```bash
python -m venv .venv
```

macOS/Linux：`source .venv/bin/activate`；Windows PowerShell：`.venv\Scripts\Activate.ps1`（如遇执行策略限制，可直接用 `.venv\Scripts\python.exe` 替代下列 `python`）。

```bash
python -m pip install -r requirements.txt
python -m pulse.update --mode demo
python -m http.server 8000 --bind 127.0.0.1 --directory site
```

打开 http://127.0.0.1:8000 。项目自带合成演示快照，因此仅预览页面时可跳过安装依赖和更新步骤，直接启动 HTTP 服务。不要直接双击 index.html（浏览器可能阻止本地 JSON 请求）。模拟股票样本为66只，使用真实股票代码但所有数值均为合成，不代表真实行情。

## 3. 真实数据（本地个人研究）

在另一个终端进入同一文件夹并启用同一个虚拟环境：

```bash
python -m pulse.update --mode live
```

- 默认从维基百科当前 S&P 500 成分股表获取股票池（不保证与官方同日一致）。支持自备经核验的成分股 CSV：`python -m pulse.update --mode live --universe-csv my-universe.csv`，表头 `symbol,name,sector`，450–550 个不同证券代码；BRK.B 自动转换 BRK-B。该范围是防止误抓表格的验证规则，并非官方成分数承诺。
- yfinance 分批下载约3年的日线；FRED CSV 获取宏观数据。不要求 API Key，但服务可能限流、阻止云端访问、延迟或改变格式。
- XNYS 交易日历识别节假日、夏令时、提前收盘；只用收盘后满60分钟的交易日，若最新日缺失，则不发布新快照。关键指数/SPY/VIX缺失或最新股票收益覆盖率不足90%时任务失败；已有快照不被覆盖。FRED 可缺失，分数按权重规则处理。
- 页面点击“刷新”只重新读取 JSON，不会触发 Python 数据下载。可用 `--skip-if-current` 避免本地重复采集；如果要更新同日数据修订，请不使用该参数。
- 运行后若需恢复演示：`python -m pulse.update --mode demo`。不要把真实快照提交到公共仓库，除非有适当的授权。

## 4. GitHub Pages 部署（默认安全演示模式）

1. 在 GitHub 新建 `us-stock-pulse` 仓库（免费公开仓库可使用 Pages）。
2. 将解压后的项目内部所有文件上传到仓库根目录（不是再嵌套一层目录）。务必包含隐藏目录 `.github/workflows/pages.yml`；建议 Git 命令上传：

```bash
git init -b main
git add .
git commit -m "Initial US Stock Pulse V1"
git remote add origin https://github.com/YOUR_USERNAME/us-stock-pulse.git
git push -u origin main
```

若已经初始化仓库请不要重复 `git init`；若运行过 live 模式，先恢复 demo 并检查 `git diff --cached`，确保没有真实数据或敏感文件进入提交。

3. 仓库 Settings → Pages → Build and deployment → Source 选择 **GitHub Actions**。
4. Actions → Update and deploy US Stock Pulse → Run workflow。成功后 Pages 会提供 `https://YOUR_USERNAME.github.io/us-stock-pulse/`。
5. 默认每个工作日 22:25 UTC 自动执行（美东冬令17:25/夏令18:25；芝加哥冬令16:25/夏令17:25），手动触发和 main 分支推送也会更新；休市日重新生成最近完成的交易日。GitHub Actions 调度可能延迟，长期无活动的公开仓库可能被停用定时任务。工作流不会向 main 提交行情，只部署静态 site 目录。运行失败保留上一次成功部署的网页。

### 公开真实数据前必须确认分发权利

Yahoo Finance API 数据主要供个人使用，yfinance 开源许可证不等于行情分发许可；FRED 各序列也可能有第三方权利（尤其 ICE BofA 信用利差）。股票池、历史价格、衍生指标也需考虑相关条款。GitHub Pages 默认公开，不要把它当作私有数据存储。若要公开真实行情，建议将 `pulse/sources.py` 换成已授权分发的数据接口，并取得所有必要授权。确认整个发布链路的权利后，在 Settings → Secrets and variables → Actions → Variables 创建 `ALLOW_PUBLIC_DATA`，值为 `true`，才会启用 live 自动采集发布。该开关不是许可证，也不会自动检查授权。去掉变量后下次部署恢复模拟数据。不要将密钥写入 site 目录。

参考：
- https://github.com/ranaroussi/yfinance （数据使用限制）
- https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html
- https://fred.stlouisfed.org/docs/api/terms_of_use.html
- https://fred.stlouisfed.org/series/BAMLH0A0HYM2
- https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages

## 5. 算法和口径

| 因子 | 权重 | 原始值 |
|---|---:|---|
| 上涨占比 | 20% | 今日复权收盘价高于上一交易日的有效股票占比 |
| 站上50日均线 | 20% | 今日复权收盘价高于含当日的50日均线占比 |
| 52周新高减新低占比 | 15% | 突破前252交易日最高/最低复权收盘价的比例差 |
| VIX（反向） | 20% | -VIX |
| SPY动量 | 15% | 20交易日复权收益率 |
| 高收益债信用利差（反向） | 10% | 负的 ICE BofA US High Yield OAS，至少滞后一交易日 |

每个因子使用当前交易日之前252个交易日做分位数：`100 × (历史较小值数量 + 0.5 × 相等值数量) / 有效历史值数量`，要求最少200个有效历史值。情绪分数为可用因子加权平均，可用权重小于80%则为缺失；区间 [0,20)、[20,40)、[40,60)、[60,80)、[80,100] 分别对应极度恐惧、恐惧、中性、贪婪、极度贪婪（展示分数四舍五入至1位小数后归类）。这些是研究性启发式权重与阈值，尚未经过收益预测验证，不是买卖指令。

所有个股与ETF收益使用复权收盘价；展示价格使用未复权收盘价。股票广度使用证券等权（双股权类别各自计数），分母按每项指标的有效股票计算，最低要求股票池的90%覆盖。放量比 = 当日成交量 / 前20交易日成交量均值。相对SPY为收益差（百分点），非相对净值比。缺失值序列不前向填充行情；FRED 信用利差最多填补3个交易日后滞后一日。宏观卡片显示最后可得日期，超过3个交易日标注滞后。FRED 历史数据不是 vintage 数据，发布日期可能晚于该规则。52周指标使用收盘价，不是盘中高低价。当前成分股历史存在幸存者偏差；不支持历史成分调整、退市收益或正式回测。指数报价不含期货或盘前盘后数据。V1 不包含 SEC 财报、新闻、ETF 申赎资金流、实时推送或交易接口。

## 6. 测试与目录

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
node --check site/app.js
```

```
us-stock-pulse/
  .github/workflows/pages.yml  # CI、定时任务和 Pages 部署
  pulse/config.py             # ETF、指数、权重、覆盖率
  pulse/calendar.py           # 交易日与收盘时间
  pulse/sources.py            # Yahoo、FRED、股票池、模拟数据
  pulse/metrics.py            # 情绪、广度、扫描、行业、宏观
  pulse/update.py             # CLI 和原子写入 JSON
  site/index.html             # 页面布局
  site/style.css              # 明暗主题与响应式
  site/app.js                 # SVG 图表、筛选、表格
  site/data/latest.json       # 合成演示快照
  tests/test_metrics.py       # 无网络单元测试
```

当前版本为本地研究软件，不构成投资建议。真实数据源、云端部署、定时任务仍需用户在自己的环境验证。建议定期检查依赖版本与数据许可。
