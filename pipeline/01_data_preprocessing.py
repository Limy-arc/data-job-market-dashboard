import os
import re
import pandas as pd
from pyspark.sql import SparkSession

# ============ 环境配置============
os.environ["JAVA_HOME"] = r"D:\Java\jdk-19_windows-x64_bin\jdk-19.0.2"
os.environ["SPARK_HOME"] = r"D:\Java\spark"
os.environ["HADOOP_HOME"] = r"D:\Java\spark"
os.environ["PYSPARK_PYTHON"] = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\代码\.venv\Scripts\python.exe"
os.environ["PYSPARK_DRIVER_PYTHON"] = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\代码\.venv\Scripts\python.exe"
from pyspark.sql.functions import (
    col, when, udf, regexp_extract, count, avg,lit
)
from pyspark.sql.types import IntegerType, DoubleType, StringType, StructType, StructField
from pyspark.ml.feature import VectorAssembler, StandardScaler


# ============ 1. 初始化 Spark 会话（所有 .config 必须在 .getOrCreate() 之前） ============
spark = SparkSession.builder \
    .appName("BigData_Job_Analysis_Preprocessing") \
    .config("spark.sql.adaptive.enabled", "true") \
    .config("spark.driver.memory", "2g") \
    .config("spark.executor.memory", "2g") \
    .config("spark.python.worker.memory", "2g") \
    .config("spark.sql.shuffle.partitions", "4") \
    .config("spark.sql.execution.pyspark.udf.faulthandler.enabled", "true") \
    .getOrCreate()   # 这里结束

spark.sparkContext.setLogLevel("WARN")
print("Spark 会话初始化完成")

# ============ 2. 从 MySQL 读取数据 ============
MYSQL_CONN = (
    f"mysql+pymysql://{os.environ.get('MYSQL_USER', 'root')}:{os.environ.get('MYSQL_PASSWORD', '')}"
    f"@{os.environ.get('MYSQL_HOST', '127.0.0.1')}:{os.environ.get('MYSQL_PORT', '3306')}"
    f"/{os.environ.get('MYSQL_DATABASE', 'job')}?charset=utf8mb4"
)
# 请确认表名是 'jobs' 还是 'jobs_cleaned'
pdf = pd.read_sql("SELECT * FROM job.jobs_cleaned", MYSQL_CONN)
print(f"Pandas 读取完成，共 {len(pdf)} 条记录，{len(pdf.columns)} 列")

df = spark.createDataFrame(pdf)
df = df.repartition(2)
print(f"Spark DataFrame 创建完成，分区数: {df.rdd.getNumPartitions()}")
df.printSchema()

# ============ 3. 经验提取（使用 Spark SQL 内置函数，避免 Python worker 崩溃） ============
df = df.withColumn(
    "经验年数",
    when(col("任职要求").isNull() | (col("任职要求") == ""), lit(0))
    .when(
        regexp_extract(col("任职要求"), r'(\d+)\s*[-~]\s*(\d+)\s*年', 1) != "",
        (
            regexp_extract(col("任职要求"), r'(\d+)\s*[-~]\s*(\d+)\s*年', 1).cast("int") +
            regexp_extract(col("任职要求"), r'(\d+)\s*[-~]\s*(\d+)\s*年', 2).cast("int")
        ) / 2
    )
    .when(regexp_extract(col("任职要求"), r'(\d+)\s*年\s*以上', 1) != "",
          regexp_extract(col("任职要求"), r'(\d+)\s*年\s*以上', 1).cast("int"))
    .when(regexp_extract(col("任职要求"), r'(\d+)\s*年', 1) != "",
          regexp_extract(col("任职要求"), r'(\d+)\s*年', 1).cast("int"))
    .when(col("任职要求").rlike(r'应届|在校|实习'), lit(0))
    .when(col("任职要求").rlike(r'不限|经验[不]?限'), lit(0))
    .otherwise(lit(0))
)
df = df.withColumn(
    "经验等级",
    when(col("经验年数").isNull(), "不限")
    .when(col("经验年数") == 0, "应届/不限")
    .when(col("经验年数") <= 2, "1-2年")
    .when(col("经验年数") <= 5, "3-5年")
    .when(col("经验年数") <= 10, "5-10年")
    .otherwise("10年以上")
)
print("经验提取完成，统计:")
df.groupBy("经验等级").count().orderBy("经验等级").show()

# ============ 4. 职位归类 ============
@udf(returnType=StringType())
def classify_job(title):
    if not title:
        return "其他大数据岗位"
    t = str(title)
    if re.search(r'数据分析|数据运营|经营分析|业务分析|商业分析|BI', t):
        return "数据分析师"
    if re.search(r'数据开发|ETL|数仓|数据仓库|数据平台', t):
        return "数据开发工程师"
    if re.search(r'大数据[^分]|大数据工程|大数据架构', t):
        return "大数据工程师"
    if re.search(r'算法|推荐|搜索|NLP|自然语言|计算机视觉|CV|图像', t):
        return "算法工程师"
    if re.search(r'数据科学|Data Scientist|datascientist', t, re.IGNORECASE):
        return "数据科学家"
    if re.search(r'数据产品|产品经理|产品', t):
        return "数据产品经理"
    if re.search(r'数据治理|数据管理|数据标准|数据质量|数据安全|数据合规', t):
        return "数据治理工程师"
    if re.search(r'大模型|LLM|AI[^D]|人工智能|AIGC|Prompt|RAG|Agent', t):
        return "大模型/AI应用"
    if re.search(r'运维|平台|DBA|数据库[^A]|数仓', t):
        return "数据运维/平台"
    if re.search(r'标注|采集|爬虫|标记', t):
        return "数据标注/采集"
    if re.search(r'数据挖掘|挖掘', t):
        return "数据挖掘工程师"
    return "其他大数据岗位"

df = df.repartition(2).withColumn("岗位类别", classify_job(col("职位名称")))
print("岗位归类完成，统计:")
df.groupBy("岗位类别").count().orderBy(col("count").desc()).show()

# ============ 5. 技能簇聚合 ============
PROGRAMMING_SKILLS = ['Python', 'SQL', 'Java', 'R', 'Scala', 'C++', 'Go']
BIGDATA_SKILLS = ['Hadoop', 'Spark', 'Flink', 'Hive', 'Kafka', 'HBase', 'ClickHouse', 'Doris']
BI_SKILLS = ['Tableau', 'Power BI', 'FineBI', '数据可视化']
AI_SKILLS = ['机器学习', '深度学习', '大模型', 'Prompt', 'RAG', 'Agent', 'LangChain']
GOVERNANCE_SKILLS = ['数据采集', '数据分析', '元数据管理', '数据治理', 'DAMA', 'DCMM', 'CDMP']

def sum_skills(skill_list):
    return sum(col(s).cast("int") for s in skill_list)

df = df.withColumn("编程技能数", sum_skills(PROGRAMMING_SKILLS)) \
       .withColumn("大数据技能数", sum_skills(BIGDATA_SKILLS)) \
       .withColumn("BI技能数", sum_skills(BI_SKILLS)) \
       .withColumn("AI技能数", sum_skills(AI_SKILLS)) \
       .withColumn("治理技能数", sum_skills(GOVERNANCE_SKILLS)) \
       .withColumn("总技能数",
           col("编程技能数") + col("大数据技能数") + col("BI技能数") +
           col("AI技能数") + col("治理技能数"))

print("技能簇聚合完成")
df.select("编程技能数", "大数据技能数", "BI技能数", "AI技能数", "治理技能数", "总技能数").describe().show()

# ============ 6. 薪资等级 ============
quantiles = df.approxQuantile("平均薪资", [0.333, 0.667], 0.01)
q1, q2 = quantiles[0], quantiles[1]
print(f"薪资三分位点: {q1:.0f}, {q2:.0f}")
df = df.withColumn(
    "薪资等级",
    when(col("平均薪资") <= lit(q1), "低")
    .when(col("平均薪资") <= lit(q2), "中")
    .otherwise("高")
)
df.groupBy("薪资等级").agg(count("*").alias("数量"), avg("平均薪资").alias("平均薪资")).orderBy("薪资等级").show()

# ============ 7. 缺失值填充 ============
median_salary = df.approxQuantile("平均薪资", [0.5], 0.01)[0]
print(f"薪资中位数: {median_salary:.0f}")
df = df.fillna({"平均薪资": median_salary, "最低薪资": median_salary, "最高薪资": median_salary})

# ============ 8. 城市编码 ============
from pyspark.ml.feature import StringIndexer, OneHotEncoder
from pyspark.ml import Pipeline

city_indexer = StringIndexer(inputCol="城市", outputCol="城市索引")
city_encoder = OneHotEncoder(inputCol="城市索引", outputCol="城市向量")
pipeline = Pipeline(stages=[city_indexer, city_encoder])
pipeline_model = pipeline.fit(df)
df = pipeline_model.transform(df)

# ============ 9. 特征向量 ============
feature_cols = [
    "经验年数", "学历编号", "编程技能数", "大数据技能数",
    "AI技能数", "BI技能数", "治理技能数", "总技能数"
] + [c for c in df.columns if "城市向量" in c]

vec_assembler = VectorAssembler(inputCols=feature_cols, outputCol="特征向量", handleInvalid="skip")
df = vec_assembler.transform(df)

scaler = StandardScaler(inputCol="特征向量", outputCol="标准化特征", withStd=True, withMean=True)
scaler_model = scaler.fit(df)
df = scaler_model.transform(df)

print(f"特征工程完成，特征维度: {len(feature_cols)}")
print(f"最终数据列数: {len(df.columns)}")

# ============ 10. 保存 ============
output_path = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\清洗后数据.parquet"
df.write.mode("overwrite").parquet(output_path)
print(f"清洗后数据已保存至: {output_path}")

csv_output = df.select(
    "职位名称", "公司名称", "薪资", "工作地点", "学历要求",
    "平均薪资", "最低薪资", "最高薪资", "学历编号", "城市",
    "经验年数", "经验等级", "岗位类别", "薪资等级",
    "编程技能数", "大数据技能数", "BI技能数", "AI技能数", "治理技能数", "总技能数"
).toPandas()
csv_output.to_csv(
    r"E:\大学校务\大二下课程\大数据技术基础\后期工作\数据\清洗后岗位_完整.csv",
    index=False, encoding='utf-8-sig'
)
print(f"CSV 导出完成，共 {len(csv_output)} 行")

# ============ 11. 质量报告 ============
print("\n" + "=" * 50)
print("数据质量报告")
print("=" * 50)
print(f"总记录数: {df.count()}")
print(f"特征维度: {len(feature_cols)}")
for c in ["职位名称", "平均薪资", "学历要求", "经验年数", "岗位类别"]:
    missing = df.filter(col(c).isNull()).count()
    print(f"  {c} 缺失: {missing} ({missing/df.count()*100:.1f}%)")
df.select("平均薪资").describe().show()

spark.stop()
print("预处理完成！")