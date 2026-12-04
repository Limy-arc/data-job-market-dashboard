USE job;
SET SQL_SAFE_UPDATES = 0;

-- 查看表结构
DESCRIBE job.jobs;

-- 总记录数
SELECT COUNT(*) AS 总记录数 FROM job.jobs;

-- 各字段缺失统计
SELECT
    SUM(CASE WHEN 职位名称 IS NULL OR 职位名称 = '' THEN 1 ELSE 0 END) AS 职位名称缺失,
    SUM(CASE WHEN 公司名称 IS NULL OR 公司名称 = '' THEN 1 ELSE 0 END) AS 公司名称缺失,
    SUM(CASE WHEN 平均薪资 IS NULL THEN 1 ELSE 0 END) AS 薪资缺失,
    SUM(CASE WHEN 任职要求 IS NULL OR 任职要求 = '' THEN 1 ELSE 0 END) AS 任职要求缺失
FROM job.jobs;


-- 查看未解析出薪资的记录（以"千"为单位的文本）
SELECT 薪资, 最低薪资, 最高薪资, 平均薪资
FROM job.jobs
WHERE 平均薪资 IS NULL;

-- 修复"千"单位的薪资
-- 注意：这些薪资文本混杂了"千"和"万"，需要先统一转成"万"
UPDATE job.jobs
SET
    最低薪资 = CASE
        -- "8千-1.2万" → 8000, 12000
        WHEN 薪资 REGEXP '^[0-9.]+千[-~][0-9.]+万' THEN
            CAST(REGEXP_REPLACE(薪资, '^([0-9.]+)千.*$', '$1') AS DECIMAL(10,2)) * 1000
        -- "7千-1万" → 7000, 10000
        WHEN 薪资 REGEXP '^[0-9.]+千[-~][0-9.]+万?$' THEN
            CAST(REGEXP_REPLACE(薪资, '^([0-9.]+)千.*$', '$1') AS DECIMAL(10,2)) * 1000
        -- "8千-1.2万14薪" → 8000, 12000（忽略14薪）
        WHEN 薪资 REGEXP '^[0-9.]+千' THEN
            CAST(REGEXP_REPLACE(薪资, '^([0.9]+)千.*$', '$1') AS DECIMAL(10,2)) * 1000
        ELSE 最低薪资
    END,
    最高薪资 = CASE
        WHEN 薪资 REGEXP '[0-9.]+万' THEN
            CAST(REGEXP_REPLACE(薪资, '^.*[-~]([0-9.]+)万.*$', '$1') AS DECIMAL(10,2)) * 10000
        WHEN 薪资 REGEXP '[0-9.]+千' THEN
            CAST(REGEXP_REPLACE(薪资, '^.*[-~]([0-9.]+)千.*$', '$1') AS DECIMAL(10,2)) * 1000
        ELSE 最高薪资
    END
WHERE 平均薪资 IS NULL;

-- 重新计算平均薪资
UPDATE job.jobs
SET 平均薪资 = (最低薪资 + 最高薪资) / 2
WHERE 平均薪资 IS NULL AND 最低薪资 IS NOT NULL AND 最高薪资 IS NOT NULL;

-- 检查还剩多少薪资缺失
SELECT COUNT(*) AS 仍缺失薪资 FROM job.jobs WHERE 平均薪资 IS NULL;

-- 用中位数填充剩余缺失的薪资
SELECT 平均薪资 INTO @median_salary
FROM (
    SELECT 平均薪资,
           ROW_NUMBER() OVER (ORDER BY 平均薪资) AS row_num,
           COUNT(*) OVER () AS total_cnt
    FROM job.jobs
    WHERE 平均薪资 IS NOT NULL
) t
WHERE row_num = FLOOR((total_cnt + 1) / 2);

UPDATE job.jobs SET 平均薪资 = @median_salary WHERE 平均薪资 IS NULL;
SELECT @median_salary AS 中位数薪资;

-- 处理薪资异常值
-- 将 >80000 的薪资替换为 99 分位值
SELECT 平均薪资 INTO @p99_salary
FROM (
    SELECT 平均薪资,
           ROW_NUMBER() OVER (ORDER BY 平均薪资) AS row_num,
           COUNT(*) OVER () AS total_cnt
    FROM job.jobs
    WHERE 平均薪资 IS NOT NULL
) t
WHERE row_num = FLOOR(total_cnt * 0.99);

UPDATE job.jobs SET 平均薪资 = @p99_salary WHERE 平均薪资 > 80000;

-- 查看城市原始值
SELECT DISTINCT 城市 FROM job.jobs ORDER BY 城市;

-- 从 "北京-朝阳区"、"深圳-南山区" 格式提取纯城市名
UPDATE job.jobs
SET 城市 = TRIM(REGEXP_REPLACE(城市, '[-–—][^-–—]+$', ''))
WHERE 城市 LIKE '%-%';

-- 验证清洗结果
SELECT 城市, COUNT(*) AS 数量
FROM job.jobs
GROUP BY 城市
ORDER BY COUNT(*) DESC;

-- 查看重复记录
SELECT 职位名称, 公司名称, 薪资, COUNT(*) AS 重复次数
FROM job.jobs
GROUP BY 职位名称, 公司名称, 薪资
HAVING COUNT(*) > 1
ORDER BY COUNT(*) DESC;

-- 删除重复记录
DELETE t1 FROM job.jobs t1
INNER JOIN job.jobs t2
WHERE
    t1.id > t2.id
    AND t1.职位名称 = t2.职位名称
    AND t1.公司名称 = t2.公司名称
    AND t1.薪资 = t2.薪资;

-- 验证是否还有重复
SELECT COUNT(*) AS 去重后记录数 FROM job.jobs;

-- 统一学历文本
UPDATE job.jobs
SET 学历要求 = CASE
    WHEN 学历要求 LIKE '%研究生%' OR 学历要求 LIKE '%硕士%' OR 学历要求 LIKE '%博士%' THEN '研究生及以上'
    WHEN 学历要求 LIKE '%本科%' AND 学历要求 LIKE '%及以上%' THEN '本科及以上'
    WHEN 学历要求 LIKE '%本科%' THEN '本科'
    WHEN 学历要求 LIKE '%大专%' AND 学历要求 LIKE '%及以上%' THEN '大专及以上'
    WHEN 学历要求 LIKE '%大专%' THEN '大专'
    WHEN 学历要求 = '不限' OR 学历要求 = '' OR 学历要求 IS NULL THEN '不限'
    ELSE 学历要求
END;

-- 更新学历编号
UPDATE job.jobs
SET 学历编号 = CASE 学历要求
    WHEN '研究生及以上' THEN 2
    WHEN '本科及以上' THEN 1
    WHEN '本科' THEN 1
    WHEN '大专及以上' THEN 0
    WHEN '大专' THEN 0
    WHEN '不限' THEN 3
    ELSE 3
END;

-- 查看无技能标签的岗位
SELECT COUNT(*) AS 无技能岗位 FROM job.jobs WHERE 总技能数 = 0;

-- 查看各个技能的出现次数
SELECT
    SUM(Python) AS Python, SUM(`SQL`) AS SQL_cnt, SUM(Java) AS Java,
    SUM(R) AS R, SUM(Scala) AS Scala, SUM(`C++`) AS Cpp, SUM(Go) AS Go,
    SUM(Hadoop) AS Hadoop, SUM(Spark) AS Spark, SUM(Flink) AS Flink,
    SUM(Hive) AS Hive, SUM(Kafka) AS Kafka, SUM(HBase) AS HBase,
    SUM(ClickHouse) AS ClickHouse, SUM(Doris) AS Doris,
    SUM(Tableau) AS Tableau, SUM(`Power BI`) AS PowerBI, SUM(FineBI) AS FineBI,
    SUM(数据可视化) AS 数据可视化,
    SUM(机器学习) AS 机器学习, SUM(深度学习) AS 深度学习, SUM(大模型) AS 大模型,
    SUM(Prompt) AS Prompt, SUM(RAG) AS RAG, SUM(Agent) AS Agent, SUM(LangChain) AS LangChain,
    SUM(数据采集) AS 数据采集, SUM(数据分析) AS 数据分析,
    SUM(元数据管理) AS 元数据管理, SUM(数据治理) AS 数据治理,
    SUM(DAMA) AS DAMA, SUM(DCMM) AS DCMM, SUM(CDMP) AS CDMP
FROM job.jobs;

-- 重新计算总技能数
UPDATE job.jobs
SET 总技能数 = Python + `SQL` + Java + R + Scala + COALESCE(`C++`,0) + Go
    + Hadoop + Spark + Flink + Hive + Kafka + HBase + ClickHouse + Doris
    + Tableau + COALESCE(`Power BI`,0) + FineBI + 数据可视化
    + 机器学习 + 深度学习 + 大模型 + Prompt + RAG + Agent + LangChain
    + 数据采集 + 数据分析 + 元数据管理 + 数据治理 + DAMA + DCMM + CDMP;

-- 导出到新表保存
CREATE TABLE job.jobs_cleaned AS SELECT * FROM job.jobs;

-- 验证清洗结果
SELECT '清洗完成' AS 状态, COUNT(*) AS 记录数 FROM job.jobs_cleaned
UNION ALL
SELECT '薪资缺失', COUNT(*) FROM job.jobs_cleaned WHERE 平均薪资 IS NULL
UNION ALL
SELECT '重复数', COUNT(*) - COUNT(DISTINCT 职位名称, 公司名称, 薪资) FROM job.jobs_cleaned;
