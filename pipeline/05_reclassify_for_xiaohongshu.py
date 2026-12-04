"""
05_reclassify_for_xiaohongshu.py
===============================
用途：将模块一（51job）的岗位数据重新划分为6个大类，
     供模块二（小红书）按类针对性爬取评论，实现模块一二的打通。

新分类体系：
  1. 数据分析师
  2. AI数据标注
  3. 大数据开发
  4. 运维
  5. 数据治理
  6. 其他
"""

import os
import re
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'PingFang SC']
plt.rcParams['axes.unicode_minus'] = False

OUTPUT_DIR = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\报告图表"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ============================================================
# 1. 读取数据
# ============================================================
print("=" * 50)
print("1. 读取清洗后数据")
print("=" * 50)

MYSQL_CONN = (
    f"mysql+pymysql://{os.environ.get('MYSQL_USER', 'root')}:{os.environ.get('MYSQL_PASSWORD', '')}"
    f"@{os.environ.get('MYSQL_HOST', '127.0.0.1')}:{os.environ.get('MYSQL_PORT', '3306')}"
    f"/{os.environ.get('MYSQL_DATABASE', 'job')}?charset=utf8mb4"
)
df = pd.read_sql("SELECT * FROM job.jobs_cleaned", MYSQL_CONN)
print(f"读取 {len(df)} 条记录，{len(df.columns)} 列")

# ============================================================
# 2. 新分类映射（基于原始职位名称 + 任职要求）
# ============================================================
print("\n" + "=" * 50)
print("2. 重新划分为6个大类")
print("=" * 50)


def reclassify(row):
    """基于职位名称和任职要求，将岗位归入6大类"""
    title = str(row.get('职位名称', ''))
    requirement = str(row.get('任职要求', ''))

    # ① 数据分析师
    if re.search(r'数据分析|数据运营|经营分析|业务分析|商业分析|BI|数据报表|数据专员', title):
        return '数据分析师'

    # ② AI数据标注
    if re.search(r'标注|数据标注|AI标注|人工智能标注|数据采集|爬虫|数据标记', title):
        return 'AI数据标注'
    if re.search(r'标注|采集|标记', requirement) and re.search(r'AI|人工智能|大模型|数据', title):
        return 'AI数据标注'

    # ③ 大数据开发
    if re.search(r'数据开发|ETL|数仓|数据仓库|数据平台|大数据[^分]|大数据工程|大数据架构|'
                 r'Spark|Flink|Hadoop', title, re.IGNORECASE):
        return '大数据开发'
    if re.search(r'数据挖掘|挖掘', title):
        return '大数据开发'

    # ④ 运维
    if re.search(r'运维|运维开发|DBA|数据库管理|数据库运维|平台运维|SRE|系统运维', title):
        return '运维'
    if re.search(r'运维|DBA', requirement) and re.search(r'数据|数据库|平台', title):
        return '运维'

    # ⑤ 数据治理
    if re.search(r'数据治理|数据管理|数据标准|数据质量|数据安全|数据合规|'
                 r'元数据|数据资产|数据架构', title):
        return '数据治理'
    if re.search(r'DAMA|DCMM|CDMP', requirement):
        return '数据治理'

    # ⑥ 其他（包括算法、科学、产品、大模型/AI应用等）
    return '其他'


df['大类'] = df.apply(reclassify, axis=1)

# 统计
class_counts = df['大类'].value_counts()
print("\n各分类数量:")
for cls_name, cnt in class_counts.items():
    pct = cnt / len(df) * 100
    print(f"  {cls_name:12s}  {cnt:3d} 条 ({pct:.1f}%)")

# ============================================================
# 3. 每个大类的基本统计（用于指导小红书爬取）
# ============================================================
print("\n" + "=" * 50)
print("3. 各大类基本统计")
print("=" * 50)

stats = df.groupby('大类').agg(
    岗位数=('平均薪资', 'count'),
    平均薪资=('平均薪资', 'mean'),
    中位薪资=('平均薪资', 'median'),
    城市分布=('城市', lambda x: x.mode().iloc[0] if not x.mode().empty else ''),
    Top技能=('职位名称', lambda x: x.value_counts().head(3).index.tolist())
).sort_values('岗位数', ascending=False)

for cls_name, row in stats.iterrows():
    print(f"\n{'=' * 40}")
    print(f"【{cls_name}】")
    print(f"  岗位数: {int(row['岗位数'])}")
    print(f"  平均薪资: {row['平均薪资']:.0f} 元/月")
    print(f"  主要城市: {row['城市分布']}")
    print(f"  典型职位: {', '.join(row['Top技能'])}")
    # 提取该类的代表性技能词
    cls_df = df[df['大类'] == cls_name]
    skill_cols = ['Python', 'SQL', 'Java', 'R', 'Scala', 'C++', 'Go',
                  'Hadoop', 'Spark', 'Flink', 'Hive', 'Kafka', 'HBase',
                  'ClickHouse', 'Doris', 'Tableau', 'Power BI', 'FineBI',
                  '数据可视化', '机器学习', '深度学习', '大模型',
                  'Prompt', 'RAG', 'Agent', 'LangChain',
                  '数据采集', '数据分析', '元数据管理', '数据治理',
                  'DAMA', 'DCMM', 'CDMP']
    skill_avail = [s for s in skill_cols if s in cls_df.columns]
    if skill_avail:
        top_skills = cls_df[skill_avail].sum().sort_values(ascending=False).head(5)
        top_skills = top_skills[top_skills > 0]
        if not top_skills.empty:
            print(f"  核心技能: {', '.join(f'{s}({int(v)})' for s, v in top_skills.items())}")

# ============================================================
# 4. 生成分类汇总图
# ============================================================
print("\n" + "=" * 50)
print("4. 生成分类汇总图")
print("=" * 50)

fig, axes = plt.subplots(1, 2, figsize=(14, 6))

# 左图：各类岗位数量
bars = axes[0].barh(range(len(class_counts)), class_counts.values,
                    color=['#2563eb', '#d97706', '#059669', '#dc2626', '#8b5cf6', '#64748b'])
axes[0].set_yticks(range(len(class_counts)))
axes[0].set_yticklabels(class_counts.index)
axes[0].set_xlabel('岗位数')
axes[0].set_title('各分类岗位数量分布', fontsize=13)
for i, v in enumerate(class_counts.values):
    axes[0].text(v + 3, i, str(v), va='center')

# 右图：各类平均薪资
salary_by_class = df.groupby('大类')['平均薪资'].mean().sort_values(ascending=False)
bars = axes[1].barh(range(len(salary_by_class)), salary_by_class.values,
                    color=['#2563eb', '#d97706', '#059669', '#dc2626', '#8b5cf6', '#64748b'])
axes[1].set_yticks(range(len(salary_by_class)))
axes[1].set_yticklabels(salary_by_class.index)
axes[1].set_xlabel('平均薪资 (元/月)')
axes[1].set_title('各分类平均薪资对比', fontsize=13)
for i, v in enumerate(salary_by_class.values):
    axes[1].text(v + 200, i, f'{v:.0f}', va='center')

plt.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, 'reclassify_summary.svg'), bbox_inches='tight')
print("分类汇总图已保存")
plt.close(fig)

# ============================================================
# 5. 保存结果
# ============================================================
print("\n" + "=" * 50)
print("5. 保存分类结果")
print("=" * 50)

# 保存带分类的完整数据
output_path = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\数据\岗位数据_6大类.csv"
df.to_csv(output_path, index=False, encoding='utf-8-sig')
print(f"已保存: {output_path}")

# 保存分类摘要（供小红书爬取参考）
summary = stats.reset_index()
summary_path = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\数据\分类摘要_小红书参考.csv"
summary.to_csv(summary_path, index=False, encoding='utf-8-sig')
print(f"已保存: {summary_path}")

# ============================================================
# 6. 小红书爬取建议
# ============================================================
print("\n" + "=" * 50)
print("6. 小红书爬取关键词建议")
print("=" * 50)

suggestions = {
    '数据分析师': [
        '数据分析师 工作日常', '数据分析师 工作体验', '数据分析 打工日常',
        '数据分析师 加班', '数据分析师 vlog'
    ],
    'AI数据标注': [
        '数据标注 工作体验', 'AI标注 日常', '数据标注员 工作',
        '人工智能标注 工作'
    ],
    '大数据开发': [
        '大数据开发 工作日常', '数据开发 工作体验', '大数据工程师 日常',
        'ETL 工作', '数仓 工作体验'
    ],
    '运维': [
        '运维 工作日常', 'DBA 工作体验', '运维工程师 日常',
        '数据运维 工作'
    ],
    '数据治理': [
        '数据治理 工作', '数据管理 工作体验', '数据治理 日常'
    ],
    '其他': [
        '算法工程师 工作体验', '数据科学 工作日常', 'AI工程师 工作日常',
        '大模型 打工日常'
    ]
}

for cls_name, keywords in suggestions.items():
    print(f"\n【{cls_name}】推荐搜索关键词:")
    for kw in keywords:
        print(f"  · {kw}")

print("\n" + "=" * 50)
print("完成！")
print("=" * 50)
print(f"""
输出文件：
  1. 岗位数据_6大类.csv     — 每条岗位记录带大类标签
  2. 分类摘要_小红书参考.csv  — 用于小红书爬取规划
  3. reclassify_summary.svg — 分类汇总图

下一步：在模块二按这6个大类从小红书爬取求职者真实感受，
        与模块一的技能/薪资数据一同展示在网页平台。
""")
