# 数据类岗位市场行情分析：从采集到交互看板

本项目整理了一条完整的数据分析链路：岗位数据导入 MySQL → SQL 清洗校验 → PySpark 预处理 → EDA 可视化 → 机器学习建模 → Spark 高级分析 → 岗位重分类 → 单文件交互式看板。

- 在线看板：https://37ngyf39ggz7bi1mmww.traesite.cn
- 看板构建产物：`dashboard/岗位看板.html`（离线可用，ECharts 已内嵌）
- 数据样本：780 条岗位记录，覆盖深圳、北京、上海、大连

> 本项目为课程/研究用途的样本分析，不代表全国或全行业水平。

## 目录结构

```
.
├── data/
│   └── 清洗后岗位.xlsx              # 780 行 × 7 列清洗后岗位数据
├── pipeline/
│   ├── 00_import_to_mysql.py        # Excel → MySQL，薪资解析与技能关键词标注
│   ├── 01_data_preprocessing.py     # PySpark 清洗、特征工程、Parquet/CSV 输出
│   ├── 02_eda.py                    # 描述统计与 EDA 图表
│   ├── 03_ml_modeling.py            # 薪资回归 / 分类模型对比
│   ├── 04_spark_advanced.py         # Spark SQL、聚类、FP-Growth、随机森林
│   └── 05_reclassify_for_xiaohongshu.py  # 重分类为 6 大类，供小红书评论采集
├── sql/
│   └── 清洗SQL.sql                  # MySQL 数据校验、清洗与统计 SQL
├── dashboard/
│   ├── build_dashboard.py           # 看板构建入口：校验/清洗/指标/HTML/自检
│   ├── 清洗后岗位.xlsx              # 看板输入数据（与 data/ 同一份）
│   ├── 岗位看板.html                # 构建产物：单文件离线交互看板
│   ├── selftest.json                # 构建与浏览器自检报告
│   ├── requirements.txt             # 看板依赖
│   └── vendor/                      # 固定版本 ECharts / echarts-wordcloud
├── requirements.txt                 # 全流程 Python 依赖
└── README.md
```

## 数据处理流程

1. **数据导入（00）**：读取 `清洗后岗位.xlsx`，解析 `薪资` 文本为最低/最高/平均月薪，写入 MySQL `job.jobs`；按 33 个技能关键词生成技能标记。
2. **SQL 校验（sql/清洗SQL.sql）**：检查字段缺失、薪资解析异常、重复记录、城市与学历分布等。
3. **Spark 预处理（01）**：使用 PySpark 完成清洗、类型转换、特征工程，输出 Parquet 与完整 CSV。
4. **EDA（02）**：薪资分布、城市/学历/经验/技能维度统计与图表。
5. **机器学习（03）**：薪资回归与岗位分类模型训练、交叉验证与指标对比。
6. **Spark 高级分析（04）**：Spark SQL、KMeans 聚类、FP-Growth 关联规则、随机森林。
7. **重分类（05）**：将岗位映射为数据分析师、AI 数据标注、大数据开发、运维、数据治理、其他 6 类，供小红书评论采集使用。
8. **看板构建（dashboard）**：校验 780 行 × 7 列输入，派生城市/学历/经验/岗位大类/技能/重复/大厂等字段，生成 6 个 KPI + 11 个 ECharts 图表，并输出自检报告。

## 看板功能

- 固定顶部筛选栏：城市、学历、岗位大类多选，薪资范围双滑块；全选/清空/重置。
- KPI：岗位总数（含重复旁注）、招聘企业数、薪资中位数、薪资均值、本科及以上占比、提及 Python 占比。
- 图表：薪资区间分布、城市岗位与薪资、岗位大类树图、学历 × 薪资、技能覆盖率 Top15、技能价值四象限、经验 × 薪资、职位名称词云 + Top20、Top8 企业 + 大厂占比。
- 单文件、完全离线：ECharts 5.6.0 与 echarts-wordcloud 2.1.0 已内嵌，无外部请求。
- 1920×1080 画布等比缩放，适配不同窗口尺寸。

## 快速开始

### 1. 安装依赖

```bash
python -m pip install -r requirements.txt
```

运行 Spark 脚本还需要本机安装 JDK 8/11/17 与 Spark，并设置 `JAVA_HOME`、`SPARK_HOME`。

### 2. 数据库配置

`pipeline/00_import_to_mysql.py` 通过环境变量读取连接信息，不再包含明文密码：

```bash
# Windows PowerShell 示例
$env:MYSQL_HOST="127.0.0.1"
$env:MYSQL_USER="root"
$env:MYSQL_PASSWORD="your-password"
$env:MYSQL_PORT="3306"
$env:MYSQL_DATABASE="job"
```

### 3. 运行分析流程

```bash
python pipeline/00_import_to_mysql.py
python pipeline/01_data_preprocessing.py
python pipeline/02_eda.py
python pipeline/03_ml_modeling.py
python pipeline/04_spark_advanced.py
python pipeline/05_reclassify_for_xiaohongshu.py
```

### 4. 构建看板

```bash
cd dashboard
python -m pip install -r requirements.txt
python -m playwright install chromium   # 可选：浏览器自检需要
python build_dashboard.py
```

构建完成后打开 `dashboard/岗位看板.html` 即可。脚本会同时更新 `selftest.json`。

## 自检说明

`dashboard/selftest.json` 包含输入校验、数据质量、薪资解析单元测试、技能正则测试、KPI 参考值对比和 Playwright 浏览器测试。

已知差异：Prompt 参考值要求「非空薪资解析失败 2 条 + 有效薪资 778 条」，但实际数据中 2 条薪资为空单元格（按规则记为缺失，不计入解析失败），因此非空解析失败为 0、有效薪资仍为 778。自检如实标记该差异，未修改数据或硬编码凑数。

## 环境与路径说明

- 原始流水线脚本保留了作者本地环境的部分绝对路径（如 JDK/Spark 安装目录、图表输出目录）。在其他机器运行时，请按实际环境修改，或改用环境变量。
- 看板构建脚本使用相对路径，`dashboard/` 目录可独立运行。
- 数据文件为课程样本，发布前已移除数据库明文密码。

## 数据字段

| 字段 | 说明 |
|---|---|
| 职位名称 | 原始岗位名称 |
| 公司名称 | 招聘企业名称 |
| 薪资 | 原始薪资文本（如 `1-1.5万·13薪`） |
| 工作地点 | 城市·区域 |
| 详情链接 | 原始岗位链接 |
| 学历要求 | 原始学历要求 |
| 任职要求 | 岗位职责与技能要求文本 |

## 致谢

图表使用 [Apache ECharts](https://echarts.apache.org/) 5.6.0 与 [echarts-wordcloud](https://github.com/ecomfe/echarts-wordcloud) 2.1.0。
