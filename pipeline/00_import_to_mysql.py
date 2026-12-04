import os
import pandas as pd
import pymysql
import re

# ============ MySQL 配置（通过环境变量提供，避免明文密码进入仓库） ============
MYSQL_CONFIG = {
    'host': os.environ.get('MYSQL_HOST', '127.0.0.1'),
    'user': os.environ.get('MYSQL_USER', 'root'),
    'password': os.environ.get('MYSQL_PASSWORD', ''),
    'port': int(os.environ.get('MYSQL_PORT', '3306')),
    'database': os.environ.get('MYSQL_DATABASE', 'job'),
    'charset': 'utf8mb4'
}

# ============ 技能关键词定义（33个技能） ============
SKILL_KEYWORDS = {
    'Python':    [r'\bPython\b', r'python'],
    'SQL':       [r'\bSQL\b', r'sql'],
    'Java':      [r'\bJava\b', r'java'],
    'R':         [r'\bR\b(?!\w)', r'\br\b'],
    'Scala':     [r'\bScala\b', r'scala'],
    'C++':       [r'\bC\+\+\b', r'c\+\+', r'C/C\+\+', r'c/c\+\+'],
    'Go':        [r'\bGo\b', r'\bGolang\b', r'golang'],
    'Hadoop':    [r'\bHadoop\b', r'hadoop'],
    'Spark':     [r'\bSpark\b', r'spark'],
    'Flink':     [r'\bFlink\b', r'flink'],
    'Hive':      [r'\bHive\b', r'hive'],
    'Kafka':     [r'\bKafka\b', r'kafka'],
    'HBase':     [r'\bHBase\b', r'Hbase', r'hbase'],
    'ClickHouse': [r'\bClickHouse\b', r'Clickhouse', r'clickhouse'],
    'Doris':     [r'\bDoris\b', r'doris'],
    'Tableau':   [r'\bTableau\b', r'tableau'],
    'Power BI':  [r'Power\s*BI', r'power\s*bi', r'PowerBI'],
    'FineBI':    [r'FineBI', r'finebi'],
    '数据可视化':  [r'数据可视化', r'可视化'],
    '机器学习':   [r'机器学习', r'Machine\s*Learning', r'ml'],
    '深度学习':   [r'深度学习', r'Deep\s*Learning', r'dl'],
    '大模型':     [r'大模型', r'LLM', r'llm', r'大型语言模型', r'大语言模型'],
    'Prompt':    [r'Prompt', r'prompt'],
    'RAG':       [r'\bRAG\b', r'rag'],
    'Agent':     [r'Agent', r'agent', r'智能体'],
    'LangChain': [r'LangChain', r'langchain', r'Langchain'],
    '数据采集':   [r'数据采集', r'爬虫', r'网络爬虫', r'Scrapy', r'scrapy'],
    '数据分析':   [r'数据分析', r'Data\s*Analysis', r'data\s*analysis'],
    '元数据管理':  [r'元数据', r'metadata', r'Metadata'],
    '数据治理':   [r'数据治理', r'Data\s*Governance', r'data\s*governance'],
    'DAMA':      [r'\bDAMA\b', r'dama'],
    'DCMM':      [r'\bDCMM\b', r'dcmm'],
    'CDMP':      [r'\bCDMP\b', r'cdmp'],
}


def parse_salary(salary_str):
    """解析薪资文本，返回(最低薪资, 最高薪资, 平均薪资)"""
    if not isinstance(salary_str, str) or not salary_str.strip():
        return None, None, None

    salary_str = salary_str.strip()

    # 模式：如 "2-4万"、"1.8-2.5万"、"30-50万/年"
    match = re.match(r'([\d.]+)\s*[-~]\s*([\d.]+)\s*万', salary_str)
    if match:
        min_s = float(match.group(1)) * 10000
        max_s = float(match.group(2)) * 10000
        # 判断是月薪还是年薪
        if '年' in salary_str:
            min_s /= 12
            max_s /= 12
        return min_s, max_s, (min_s + max_s) / 2

    # 模式：如 "20000-30000元/月"
    match = re.match(r'([\d.]+)\s*[-~]\s*([\d.]+)\s*元', salary_str)
    if match:
        min_s = float(match.group(1))
        max_s = float(match.group(2))
        return min_s, max_s, (min_s + max_s) / 2

    # 模式：如 "2万" 单值
    match = re.match(r'([\d.]+)\s*万', salary_str)
    if match:
        val = float(match.group(1)) * 10000
        if '年' in salary_str:
            val /= 12
        return val, val, val

    return None, None, None


def parse_education(edu_str):
    """学历要求编码: 0-大专, 1-本科, 2-研究生, 3-不限"""
    if not isinstance(edu_str, str):
        return 3, edu_str
    edu_str = edu_str.strip()
    if '研究生' in edu_str or '硕士' in edu_str or '博士' in edu_str:
        return 2, edu_str
    elif '本科' in edu_str and '及以上' in edu_str:
        return 1, edu_str
    elif '本科' in edu_str:
        return 1, edu_str
    elif '大专' in edu_str:
        return 0, edu_str
    else:
        return 3, edu_str  # 不限


def extract_city(location_str):
    """从工作地点提取城市名"""
    if not isinstance(location_str, str):
        return ''
    location_str = location_str.strip()
    # 取第一个逗号/空格前的部分作为城市
    city = re.split(r'[,，、\s]', location_str)[0]
    return city


def detect_skills(text):
    """从文本中检测技能关键词，返回技能字典"""
    skills = {name: 0 for name in SKILL_KEYWORDS}
    if not isinstance(text, str):
        return skills

    for skill_name, patterns in SKILL_KEYWORDS.items():
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                skills[skill_name] = 1
                break

    return skills


def import_xlsx_to_mysql(xlsx_path):
    """从清洗后的 xlsx 文件导入MySQL"""
    print(f'读取文件: {xlsx_path}')
    df = pd.read_excel(xlsx_path)
    print(f'共 {len(df)} 条记录，{len(df.columns)} 列')

    all_records = []

    # 列名映射（xlsx 文件中的列）
    col_names = list(df.columns)
    print(f'列名: {col_names}')

    for _, row in df.iterrows():
        raw_job_name = str(row.iloc[0]) if pd.notna(row.iloc[0]) else ''
        raw_company = str(row.iloc[1]) if pd.notna(row.iloc[1]) else ''
        raw_salary = str(row.iloc[2]) if pd.notna(row.iloc[2]) else ''
        raw_location = str(row.iloc[3]) if pd.notna(row.iloc[3]) else ''
        raw_url = str(row.iloc[4]) if pd.notna(row.iloc[4]) else ''
        raw_edu = str(row.iloc[5]) if pd.notna(row.iloc[5]) else ''
        raw_req = str(row.iloc[6]) if pd.notna(row.iloc[6]) else ''

        # 解析薪资
        min_sal, max_sal, avg_sal = parse_salary(raw_salary)

        # 解析学历
        edu_code, edu_label = parse_education(raw_edu)

        # 提取城市
        city = extract_city(raw_location)

        # 技能检测（从任职要求和职位名称中检测关键词）
        combined_text = raw_job_name + ' ' + raw_req + ' ' + raw_company
        skills = detect_skills(combined_text)
        total_skills = sum(skills.values())

        record = {
            '职位名称': raw_job_name,
            '公司名称': raw_company,
            '薪资': raw_salary,
            '工作地点': raw_location,
            '链接': raw_url,
            '学历要求': raw_edu,
            '任职要求': raw_req,
            '最低薪资': min_sal,
            '最高薪资': max_sal,
            '平均薪资': avg_sal,
            '学历编号': edu_code,
            '城市': city,
            **skills,
            '总技能数': total_skills,
        }
        all_records.append(record)

    print(f'共解析 {len(all_records)} 条记录')

    # 写入MySQL
    conn = pymysql.connect(**MYSQL_CONFIG)
    cursor = conn.cursor()

    # 建表
    columns_def = [
        'id INT AUTO_INCREMENT PRIMARY KEY',
        '职位名称 VARCHAR(255)',
        '公司名称 VARCHAR(255)',
        '薪资 VARCHAR(100)',
        '工作地点 VARCHAR(100)',
        '链接 TEXT',
        '学历要求 VARCHAR(50)',
        '任职要求 TEXT',
        '最低薪资 DOUBLE',
        '最高薪资 DOUBLE',
        '平均薪资 DOUBLE',
        '学历编号 BIGINT',
        '城市 TEXT',
    ]

    skill_names = list(SKILL_KEYWORDS.keys())
    for sk in skill_names:
        columns_def.append(f'`{sk}` BIGINT DEFAULT 0')
    columns_def.append('总技能数 DOUBLE')

    create_sql = f'CREATE TABLE IF NOT EXISTS jobs ({", ".join(columns_def)}) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'
    cursor.execute('DROP TABLE IF EXISTS jobs')
    cursor.execute(create_sql)

    # 插入数据
    placeholders = ', '.join(['%s'] * len(all_records[0]))
    cols = ', '.join([f'`{k}`' for k in all_records[0].keys()])
    insert_sql = f'INSERT INTO jobs ({cols}) VALUES ({placeholders})'

    batch = []
    for rec in all_records:
        batch.append(tuple(rec.values()))
        if len(batch) >= 100:
            cursor.executemany(insert_sql, batch)
            conn.commit()
            batch = []

    if batch:
        cursor.executemany(insert_sql, batch)
        conn.commit()

    cursor.execute('SELECT COUNT(*) FROM jobs')
    count = cursor.fetchone()[0]
    print(f'MySQL 导入完成，共 {count} 条记录')

    cursor.close()
    conn.close()


if __name__ == '__main__':
    # 清洗后的 xlsx 文件路径
    xlsx_path = r'E:\大学校务\大二下课程\大数据技术基础\后期工作\数据\清洗后岗位.xlsx'

    import_xlsx_to_mysql(xlsx_path)
    print('导入完成！')
