import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import warnings
warnings.filterwarnings('ignore')

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'PingFang SC']
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['figure.dpi'] = 150

# ============ 环境配置 ============
os.environ["JAVA_HOME"] = r"D:\Java\jdk-19_windows-x64_bin\jdk-19.0.2"
os.environ["SPARK_HOME"] = r"D:\Java\spark"
os.environ["PYSPARK_PYTHON"] = r"E:\Test_Bigdata\venv\Scripts\python.exe"
os.environ["PYSPARK_DRIVER_PYTHON"] = r"E:\Test_Bigdata\venv\Scripts\python.exe"

from pyspark.sql import SparkSession
from pyspark.sql.functions import (col)


OUTPUT_DIR = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\报告图表"
TEMP_DIR = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\tmp"

# ============ 1. 初始化 Spark ============
print("初始化 Spark 会话...")
spark = SparkSession.builder \
    .appName("BigData_Advanced_Analysis") \
    .config("spark.sql.adaptive.enabled", "true") \
    .config("spark.driver.memory", "2g") \
    .config("spark.executor.memory", "2g") \
    .config("spark.driver.host", "127.0.0.1") \
    .config("spark.driver.bindAddress", "127.0.0.1") \
    .config("spark.local.dir", TEMP_DIR) \
    .config("spark.sql.execution.arrow.pyspark.enabled", "false") \
    .config("spark.network.timeout", "300s") \
    .config("spark.executor.heartbeatInterval", "60s") \
    .config("spark.sql.broadcastTimeout", "300") \
    .config("spark.sql.debug.maxToStringFields", "100") \
    .config("spark.sql.execution.pyspark.udf.faulthandler.enabled", "true") \
    .config("spark.python.worker.reuse", "false") \
    .config("spark.python.worker.memory", "1g") \
    .config("spark.cores.max", "4") \
    .getOrCreate()

spark.sparkContext.setLogLevel("WARN")
print("Spark 会话初始化完成")


# ============ 2. 读取数据（Pandas → Spark 方式，避免 JDBC jar 依赖） ============
MYSQL_CONN = (
    f"mysql+pymysql://{os.environ.get('MYSQL_USER', 'root')}:{os.environ.get('MYSQL_PASSWORD', '')}"
    f"@{os.environ.get('MYSQL_HOST', '127.0.0.1')}:{os.environ.get('MYSQL_PORT', '3306')}"
    f"/{os.environ.get('MYSQL_DATABASE', 'job')}?charset=utf8mb4"
)
pdf = pd.read_sql("SELECT * FROM job.jobs_cleaned", MYSQL_CONN)
print(f"Pandas 读取完成，共 {len(pdf)} 条记录，{len(pdf.columns)} 列")

df = spark.createDataFrame(pdf)
print(f"Spark DataFrame 创建完成")

# 技能列
SKILL_COLS = ['Python', 'SQL', 'Java', 'R', 'Scala', 'C++', 'Go',
              'Hadoop', 'Spark', 'Flink', 'Hive', 'Kafka', 'HBase',
              'ClickHouse', 'Doris', 'Tableau', 'Power BI', 'FineBI',
              '数据可视化', '机器学习', '深度学习', '大模型',
              'Prompt', 'RAG', 'Agent', 'LangChain',
              '数据采集', '数据分析', '元数据管理', '数据治理',
              'DAMA', 'DCMM', 'CDMP']


# ============ 3. Spark SQL 高级分析 ============
print("\n" + "=" * 60)
print("3. Spark SQL 高级分析")
print("=" * 60)

# 注册临时视图
df.createOrReplaceTempView("jobs_view")

# ---- 3.1 窗口函数：各城市内部岗位薪资排名 ----
print("\n--- 3.1 各城市内部岗位薪资排名 ---")
city_rank_sql = """
SELECT
    `城市`,
    `职位名称`,
    `平均薪资`,
    RANK() OVER (PARTITION BY `城市` ORDER BY `平均薪资` DESC) AS `薪资排名`
FROM jobs_view
WHERE `平均薪资` IS NOT NULL AND `城市` IS NOT NULL AND `城市` != ''
"""
city_rank_df = spark.sql(city_rank_sql)
city_rank_df.show(20, truncate=False)

# 各城市 Top 3 高薪岗位
top3_per_city = spark.sql("""
SELECT `城市`, `职位名称`, `平均薪资`, `薪资排名`
FROM (
    SELECT *,
           RANK() OVER (PARTITION BY `城市` ORDER BY `平均薪资` DESC) AS `薪资排名`
    FROM jobs_view
    WHERE `平均薪资` IS NOT NULL AND `城市` IS NOT NULL AND `城市` != ''
)
WHERE `薪资排名` <= 3
ORDER BY `城市`, `薪资排名`
""")
print("\n各城市 Top 3 高薪岗位:")
top3_per_city.show(30, truncate=False)

# ---- 3.2 岗位类别聚合统计 ----
print("\n--- 3.2 岗位类别聚合统计 ---")
# 用 Spark SQL CASE WHEN 替代 UDF，避免 Python worker 崩溃
df.createOrReplaceTempView("jobs_view_tmp")
spark.sql("""
SELECT *,
    CASE
        WHEN `职位名称` LIKE '%数据开发%' THEN '数据开发工程师'
        WHEN `职位名称` LIKE '%数据分析%' THEN '数据分析师'
        WHEN `职位名称` LIKE '%大数据%' THEN '大数据工程师'
        WHEN `职位名称` LIKE '%算法%' THEN '算法工程师'
        WHEN `职位名称` LIKE '%数据科学%' THEN '数据科学家'
        WHEN `职位名称` LIKE '%产品%' THEN '数据产品经理'
        WHEN `职位名称` LIKE '%数据治理%' THEN '数据治理工程师'
        WHEN `职位名称` LIKE '%大模型%' OR `职位名称` LIKE '%LLM%' THEN '大模型/AI应用'
        ELSE '其他大数据岗位'
    END AS `岗位类别`
FROM jobs_view_tmp
""").createOrReplaceTempView("jobs_categorized")

agg_stats = spark.sql("""
SELECT
    `岗位类别`,
    COUNT(*) AS `岗位数`,
    ROUND(AVG(`平均薪资`), 0) AS `平均薪资`,
    ROUND(AVG(`学历编号`), 2) AS `平均学历等级`
FROM jobs_categorized
WHERE `平均薪资` IS NOT NULL
GROUP BY `岗位类别`
ORDER BY `岗位数` DESC
""")
print("岗位类别聚合统计:")
agg_stats.show(20, truncate=False)

# ---- 3.3 技能组合分析 (Spark + Hadoop) ----
print("\n--- 3.3 技能组合分析 ---")
combo_stats = spark.sql("""
SELECT
    CASE
        WHEN Spark = 1 AND Hadoop = 1 THEN 'Spark+Hadoop'
        WHEN Spark = 1 AND Hadoop = 0 THEN '仅Spark'
        WHEN Spark = 0 AND Hadoop = 1 THEN '仅Hadoop'
        ELSE '两者皆无'
    END AS `技能组合`,
    COUNT(*) AS `岗位数`,
    ROUND(AVG(`平均薪资`), 0) AS `平均薪资`
FROM jobs_view
WHERE `平均薪资` IS NOT NULL
GROUP BY `技能组合`
ORDER BY `平均薪资` DESC
""")
print("Spark+Hadoop 技能组合分析:")
combo_stats.show()


# ============ 4. KMeans 无监督聚类 ============
print("\n" + "=" * 60)
print("4. KMeans 无监督聚类 — 岗位技能画像")
print("=" * 60)

# 用 sklearn 替代 Spark ML（628 条数据 sklearn 更快，且避免 Python worker 崩溃）
from sklearn.cluster import KMeans as SklearnKMeans
from sklearn.preprocessing import StandardScaler as SklearnScaler
from sklearn.decomposition import PCA as SklearnPCA

# 从原始 pandas DataFrame 中提取技能列
skill_data = pdf[SKILL_COLS].fillna(0).values

# 标准化
scaler_4 = SklearnScaler()
skill_scaled = scaler_4.fit_transform(skill_data)

# KMeans 聚类 (K=3)
kmeans_4 = SklearnKMeans(n_clusters=3, random_state=42, n_init="auto")
labels_4 = kmeans_4.fit_predict(skill_scaled)

# 聚类结果统计
from collections import Counter
cluster_counts_4 = Counter(labels_4)
print("\n聚类规模:")
for cid, cnt in sorted(cluster_counts_4.items()):
    print(f"  Cluster {cid}: {cnt} 条")

# 各簇的技能重心
cluster_centers_4 = kmeans_4.cluster_centers_
for i, center in enumerate(cluster_centers_4):
    sorted_indices = np.argsort(center)[::-1][:5]
    top_skills = [SKILL_COLS[idx] for idx in sorted_indices]
    print(f"\nCluster {i} 核心技能: {', '.join(top_skills)}")

# 用 PCA 降维到 2D 用于可视化
pca_4 = SklearnPCA(n_components=2, random_state=42)
pca_result_4 = pca_4.fit_transform(skill_scaled)

fig, ax = plt.subplots(figsize=(10, 8))
colors_kmeans = ['#2563eb', '#d97706', '#059669']
for cluster_id in sorted(set(labels_4)):
    mask = labels_4 == cluster_id
    ax.scatter(pca_result_4[mask, 0], pca_result_4[mask, 1],
               c=colors_kmeans[cluster_id % len(colors_kmeans)],
               label=f'Cluster {cluster_id} (n={mask.sum()})',
               alpha=0.6, s=15, edgecolors='w', linewidth=0.5)

ax.set_xlabel('PCA 第一主成分')
ax.set_ylabel('PCA 第二主成分')
ax.set_title('KMeans 聚类结果 PCA 可视化 (K=3)')
ax.legend()

os.makedirs(OUTPUT_DIR, exist_ok=True)
fig.savefig(os.path.join(OUTPUT_DIR, 'kmeans_clustering.svg'), bbox_inches='tight')
print(f"\n聚类可视化已保存")
plt.close(fig)

# 轮廓系数
from sklearn.metrics import silhouette_score
silhouette_avg = silhouette_score(skill_scaled, labels_4)
print(f"\n轮廓系数 (Silhouette Score): {silhouette_avg:.4f}")


# ============ 4. KMeans 无监督聚类 ============
print("\n" + "=" * 60)
print("4. KMeans 无监督聚类 — 岗位技能画像")
print("=" * 60)

# 用 sklearn 替代 Spark ML（628 条数据 sklearn 更快）
from sklearn.cluster import KMeans as SklearnKMeans
from sklearn.preprocessing import StandardScaler as SklearnScaler
from sklearn.decomposition import PCA as SklearnPCA

# 提取技能矩阵并标准化
skill_data = pdf[SKILL_COLS].fillna(0).values
scaler_4 = SklearnScaler()
skill_scaled = scaler_4.fit_transform(skill_data)

# KMeans 聚类 (K=3)
kmeans_4 = SklearnKMeans(n_clusters=3, random_state=42, n_init="auto")
labels_4 = kmeans_4.fit_predict(skill_scaled)

# 输出各簇核心技能（重心最高的 5 个）
for i, center in enumerate(kmeans_4.cluster_centers_):
    sorted_indices = np.argsort(center)[::-1][:5]
    top_skills = [SKILL_COLS[idx] for idx in sorted_indices]
    print(f"\nCluster {i} 核心技能: {', '.join(top_skills)}")

# PCA 降维可视化
pca_4 = SklearnPCA(n_components=2, random_state=42)
pca_result_4 = pca_4.fit_transform(skill_scaled)
# ... 绘制散点图并保存为 kmeans_clustering.svg

# 轮廓系数评估
from sklearn.metrics import silhouette_score
silhouette_avg = silhouette_score(skill_scaled, labels_4)
print(f"\n轮廓系数 (Silhouette Score): {silhouette_avg:.4f}")


# ============ 5. FP-Growth 关联规则挖掘 ============
print("\n" + "=" * 60)
print("5. FP-Growth 关联规则挖掘")
print("=" * 60)

# 用 mlxtend 替代 Spark FPGrowth（避免 Python worker 崩溃）
from mlxtend.frequent_patterns import fpgrowth, association_rules as fp_rules

# 构建 one-hot 事务矩阵（从 pandas DataFrame 取技能列）
transactions = pdf[SKILL_COLS].fillna(0).astype(bool)
print(f"事务矩阵: {transactions.shape}")

# 挖掘频繁项集
freq_items = fpgrowth(transactions, min_support=0.05, use_colnames=True)
print(f"\n频繁项集数: {len(freq_items)}")
if not freq_items.empty:
    print("\nTop 15 频繁项集:")
    for _, row in freq_items.head(15).iterrows():
        print(f"  {set(row['itemsets'])}: support={row['support']:.3f}")

    # 关联规则
    rules = fp_rules(freq_items, metric="confidence", min_threshold=0.3)
    print(f"\n关联规则数: {len(rules)}")
    if not rules.empty:
        print("\nTop 15 关联规则 (按置信度排序):")
        rules_sorted = rules.sort_values("confidence", ascending=False)
        for _, row in rules_sorted.head(15).iterrows():
            antecedents = ', '.join(row['antecedents'])
            consequents = ', '.join(row['consequents'])
            print(f"  [{antecedents}] → [{consequents}]  "
                  f"conf={row['confidence']:.3f}  lift={row['lift']:.3f}")

        # 保存结果
        rules_csv = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\数据\关联规则结果.csv"
        rules_sorted.to_csv(rules_csv, index=False, encoding='utf-8-sig')
        print(f"\n关联规则已保存，共 {len(rules_sorted)} 条")


# ============ 6. 特征重要性 & 维度归因 ============
print("\n" + "=" * 60)
print("6. Spark ML 特征重要性 & 维度归因")
print("=" * 60)

# 构建特征
feature_names = SKILL_COLS + ['学历编号', '总技能数']
feature_cols_list = [col(c).cast("double") for c in SKILL_COLS] + \
                     [col("学历编号").cast("double"), col("总技能数").cast("double")]

# 用 sklearn 替代 Spark ML（避免 Python worker 崩溃）
feature_names = SKILL_COLS + ['学历编号', '总技能数']
X_6 = pdf[feature_names].fillna(0).values
y_6 = pdf['平均薪资'].values

# 薪资离散化 3 个等级
percentiles = np.percentile(y_6[~np.isnan(y_6)], [33.3, 66.7])
y_cls_6 = np.digitize(y_6, [percentiles[0], percentiles[1]])

# 标准化 + 随机森林
from sklearn.ensemble import RandomForestClassifier as SklearnRF
scaler_6 = SklearnScaler()
X_6_scaled = scaler_6.fit_transform(X_6)

rf_6 = SklearnRF(n_estimators=100, max_depth=10, random_state=42, n_jobs=-1)
rf_6.fit(X_6_scaled, y_cls_6)

importances_6 = rf_6.feature_importances_

# 按维度分组
dimension_map = {
    '技能需求': SKILL_COLS,
    '技能广度': ['总技能数'],
    '学历背景': ['学历编号'],
}
# 剩下的技能列都归入技能需求

dim_weights = {}
for dim, cols_in_dim in dimension_map.items():
    weight = 0
    for name in cols_in_dim:
        if name in feature_names:
            idx = feature_names.index(name)
            weight += importances_6[idx]
    dim_weights[dim] = weight

print("\n维度归因:")
for dim, weight in sorted(dim_weights.items(), key=lambda x: x[1], reverse=True):
    print(f"  {dim}: {weight*100:.1f}%")

# 维度归因饼图
fig, ax = plt.subplots(figsize=(8, 8))
labels = list(dim_weights.keys())
sizes = [w * 100 for w in dim_weights.values()]
colors_pie = ['#2563eb', '#d97706', '#059669', '#dc2626', '#8b5cf6']
explode = [0.03] * len(labels)

ax.pie(sizes, labels=labels, autopct='%1.1f%%', startangle=90,
       colors=colors_pie[:len(labels)], explode=explode, shadow=False)
ax.set_title('薪资影响维度归因分析', fontsize=14)
fig.savefig(os.path.join(OUTPUT_DIR, 'feature_importance_advanced.svg'), bbox_inches='tight')
print("维度归因图已保存")
plt.close(fig)


# ============ 7. 统计检验 — 置信区间 ============
print("\n" + "=" * 60)
print("7. 统计检验 — 薪资差异显著性（置信区间）")
print("=" * 60)

ci_stats = spark.sql("""
SELECT
    `学历要求`,
    COUNT(*) AS `样本量`,
    ROUND(AVG(`平均薪资`), 0) AS `平均薪资`,
    ROUND(STDDEV(`平均薪资`), 0) AS `标准差`,
    ROUND(AVG(`平均薪资`) - 2 * STDDEV(`平均薪资`) / SQRT(COUNT(*)), 0) AS `置信下限`,
    ROUND(AVG(`平均薪资`) + 2 * STDDEV(`平均薪资`) / SQRT(COUNT(*)), 0) AS `置信上限`
FROM jobs_view
WHERE `平均薪资` IS NOT NULL AND `学历要求` IS NOT NULL
GROUP BY `学历要求`
ORDER BY `平均薪资` DESC
""")
print("\n各学历层次薪资置信区间 (95%):")
ci_stats.show(truncate=False)


# ============ 8. 清理 ============
spark.stop()
print("\n" + "=" * 60)
print("高级分析完成！")
print("=" * 60)
print(f"""
生成内容:
  - KMeans 聚类 (K=3, 轮廓系数={silhouette_avg:.4f})
  - FP-Growth 关联规则 ({len(rules_sorted)}条)
  - 维度归因分析
  - 薪资置信区间

分析图表已保存至: {OUTPUT_DIR}
""")



