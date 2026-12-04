import os
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')  # 服务器环境不需要显示图形
import matplotlib.pyplot as plt
import seaborn as sns
import warnings
warnings.filterwarnings('ignore')

# 中文字体设置
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'PingFang SC']
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['figure.dpi'] = 150
plt.rcParams['savefig.dpi'] = 150

# ============ 1. 读取数据 ============
# 可以从 PySpark 导出的 CSV 读取，也可以直接从 MySQL 读取
df = pd.read_sql(
    "SELECT * FROM job.jobs_cleaned",
    f"mysql+pymysql://{os.environ.get('MYSQL_USER', 'root')}:{os.environ.get('MYSQL_PASSWORD', '')}"
    f"@{os.environ.get('MYSQL_HOST', '127.0.0.1')}:{os.environ.get('MYSQL_PORT', '3306')}"
    f"/{os.environ.get('MYSQL_DATABASE', 'job')}?charset=utf8mb4"
)
print(f"共 {len(df)} 条记录")
print(f"列名: {list(df.columns)}")

# 输出目录
OUTPUT_DIR = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\报告图表"


# ============ 辅助函数 ============
def save_chart(fig, filename):
    """保存图表为 SVG"""
    import os
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, filename)
    fig.savefig(path, bbox_inches='tight', format='svg')
    print(f"  已保存: {path}")
    plt.close(fig)


# ============ 2. 薪资分布分析 ============
print("\n[2] 薪资分布分析...")
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# 直方图 + 核密度
axes[0].hist(df['平均薪资'].dropna(), bins=40, color='#2563eb', alpha=0.7, edgecolor='white', density=True)
df['平均薪资'].dropna().plot(kind='kde', color='#d97706', linewidth=2, ax=axes[0])
axes[0].axvline(df['平均薪资'].mean(), color='red', linestyle='--', label=f"均值: {df['平均薪资'].mean():.0f}")
axes[0].axvline(df['平均薪资'].median(), color='green', linestyle='--', label=f"中位数: {df['平均薪资'].median():.0f}")
axes[0].set_title('薪资分布直方图', fontsize=13)
axes[0].set_xlabel('月薪 (元)')
axes[0].set_ylabel('密度')
axes[0].legend()

# 箱线图
df.boxplot(column='平均薪资', ax=axes[1])
axes[1].set_title('薪资箱线图', fontsize=13)
axes[1].set_ylabel('月薪 (元)')

plt.tight_layout()
save_chart(fig, 'salary_analysis.svg')

print(f"  平均薪资: {df['平均薪资'].mean():.0f} 元/月")
print(f"  中位薪资: {df['平均薪资'].median():.0f} 元/月")
print(f"  薪资范围: {df['平均薪资'].min():.0f} - {df['平均薪资'].max():.0f} 元/月")
print(f"  标准差: {df['平均薪资'].std():.0f}")


# ============ 3. 技能需求分析 ============
print("\n[3] 技能需求分析...")
skill_cols = ['Python', 'SQL', 'Java', 'R', 'Scala', 'C++', 'Go',
              'Hadoop', 'Spark', 'Flink', 'Hive', 'Kafka', 'HBase',
              'ClickHouse', 'Doris', 'Tableau', 'Power BI', 'FineBI',
              '数据可视化', '机器学习', '深度学习', '大模型',
              'Prompt', 'RAG', 'Agent', 'LangChain',
              '数据采集', '数据分析', '元数据管理', '数据治理',
              'DAMA', 'DCMM', 'CDMP']

skill_counts = df[skill_cols].sum().sort_values(ascending=False)
skill_pct = (skill_counts / len(df) * 100)

fig, ax = plt.subplots(figsize=(12, 8))
colors = ['#2563eb'] * 10 + ['#64748b'] * (len(skill_counts) - 10)
colors[0] = '#d97706'  # Top 1 高亮

bars = ax.barh(range(len(skill_counts)), skill_pct.values, color=colors[::-1], edgecolor='white')
ax.set_yticks(range(len(skill_counts)))
ax.set_yticklabels(skill_counts.index[::-1], fontsize=10)
ax.set_xlabel('岗位需求占比 (%)', fontsize=12)
ax.set_title('大数据岗位技能需求排名', fontsize=14)

# 在条形上标注数字
for i, (v, n) in enumerate(zip(skill_pct.values[::-1], skill_counts.values[::-1])):
    ax.text(v + 0.5, i, f'{v:.1f}%  ({n} 个)', va='center', fontsize=9)

plt.tight_layout()
save_chart(fig, 'skill_analysis.svg')

print("Top 10 技能:")
for i, (skill, count) in enumerate(skill_counts.head(10).items()):
    print(f"  {i+1}. {skill}: {count} 个岗位 ({skill_pct[skill]:.1f}%)")


# ============ 4. 技能相关性热力图 ============
print("\n[4] 技能相关性分析...")
# 选Top15技能做相关性分析
top_skills = skill_counts.head(15).index.tolist()
corr_matrix = df[top_skills].corr()

fig, ax = plt.subplots(figsize=(12, 10))
mask = np.triu(np.ones_like(corr_matrix, dtype=bool), k=1)
sns.heatmap(corr_matrix, mask=mask, annot=True, fmt='.2f',
            cmap='RdBu_r', center=0, square=True,
            linewidths=0.5, cbar_kws={'shrink': 0.8},
            annot_kws={'fontsize': 8}, ax=ax)
ax.set_title('技能相关性热力图（Top 15）', fontsize=14)
plt.tight_layout()
save_chart(fig, 'skill_correlation.svg')


# ============ 5. 岗位类别分析 ============
print("\n[5] 岗位类别分析...")

# 先从任职要求提取岗位类别
# 这里直接使用 MySQL 中已有字段，先用简单规则分类

def classify_position(title):
    if not isinstance(title, str):
        return '其他大数据岗位'
    t = title
    if '数据开发' in t or 'ETL' in t or '数仓' in t:
        return '数据开发工程师'
    if '数据分析' in t or '数据运营' in t or '商业分析' in t or '经营分析' in t:
        return '数据分析师'
    if '大数据' in t and '分析' not in t:
        return '大数据工程师'
    if '算法' in t or '推荐' in t or '搜索' in t or 'NLP' in t:
        return '算法工程师'
    if '数据科学' in t or 'Data Scientist' in t:
        return '数据科学家'
    if '产品' in t:
        return '数据产品经理'
    if '数据治理' in t or '数据管理' in t:
        return '数据治理工程师'
    if '大模型' in t or 'LLM' in t or 'AIGC' in t:
        return '大模型/AI应用'
    if '运维' in t or 'DBA' in t:
        return '数据运维/平台'
    return '其他大数据岗位'

df['岗位类别'] = df['职位名称'].apply(classify_position)

position_stats = df.groupby('岗位类别').agg(
    岗位数=('平均薪资', 'count'),
    平均薪资=('平均薪资', 'mean')
).sort_values('岗位数', ascending=False)

fig, axes = plt.subplots(1, 2, figsize=(16, 6))

# 岗位数量分布
colors = plt.cm.Blues(np.linspace(0.4, 0.9, len(position_stats)))
axes[0].barh(range(len(position_stats)), position_stats['岗位数'].values, color=colors[::-1])
axes[0].set_yticks(range(len(position_stats)))
axes[0].set_yticklabels(position_stats.index[::-1], fontsize=10)
axes[0].set_xlabel('岗位数')
axes[0].set_title('各岗位类别数量分布', fontsize=13)
for i, v in enumerate(position_stats['岗位数'].values[::-1]):
    axes[0].text(v + 1, i, str(v), va='center')

# 平均薪资对比
salary_sorted = position_stats.sort_values('平均薪资', ascending=False)
colors2 = plt.cm.Greens(np.linspace(0.3, 0.9, len(salary_sorted)))
axes[1].barh(range(len(salary_sorted)), salary_sorted['平均薪资'].values, color=colors2[::-1])
axes[1].set_yticks(range(len(salary_sorted)))
axes[1].set_yticklabels(salary_sorted.index[::-1], fontsize=10)
axes[1].set_xlabel('平均薪资 (元/月)')
axes[1].set_title('各岗位类别平均薪资对比', fontsize=13)
for i, v in enumerate(salary_sorted['平均薪资'].values[::-1]):
    axes[1].text(v + 200, i, f'{v:.0f}', va='center')

plt.tight_layout()
save_chart(fig, 'position_analysis.svg')

print("岗位类别统计:")
for name, row in position_stats.iterrows():
    print(f"  {name:15s} {int(row['岗位数']):3d} 个, 平均薪资 {row['平均薪资']:.0f} 元/月")


# ============ 6. 学历与经验分析 ============
print("\n[6] 学历与经验分析...")

fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# 学历分布
edu_order = ['大专', '大专及以上', '本科', '本科及以上', '研究生及以上', '不限']
edu_map = {e: i for i, e in enumerate(edu_order)}
edu_counts = df['学历要求'].value_counts()
edu_counts = edu_counts.reindex([e for e in edu_order if e in edu_counts.index])

axes[0].bar(range(len(edu_counts)), edu_counts.values, color='#2563eb', alpha=0.7, edgecolor='white')
axes[0].set_xticks(range(len(edu_counts)))
axes[0].set_xticklabels(edu_counts.index, fontsize=9, rotation=20)
axes[0].set_ylabel('岗位数')
axes[0].set_title('学历要求分布', fontsize=13)
for i, v in enumerate(edu_counts.values):
    axes[0].text(i, v + 2, str(v), ha='center', fontsize=9)

# 学历 vs 薪资 (箱线图)
edu_salary = df[df['学历要求'].isin(edu_counts.index)]
order = [e for e in edu_order if e in edu_salary['学历要求'].unique()]
sns.boxplot(data=edu_salary, x='学历要求', y='平均薪资', order=order, ax=axes[1], palette='Blues')
axes[1].set_title('不同学历要求的薪资分布', fontsize=13)
axes[1].tick_params(axis='x', rotation=20)
axes[1].set_ylabel('月薪 (元)')

plt.tight_layout()
save_chart(fig, 'education_experience.svg')

print("学历分布:")
for edu, count in edu_counts.items():
    print(f"  {edu}: {count} 个 ({count/len(df)*100:.1f}%)")


# ============ 7. 多因素薪资影响分析 ============
print("\n[7] 多因素薪资影响分析...")

fig, axes = plt.subplots(2, 2, figsize=(14, 12))

# 学历对薪资的影响
edu_salary_mean = df.groupby('学历编号')['平均薪资'].mean()
edu_labels = {0: '大专', 1: '本科', 2: '研究生+', 3: '不限'}
axes[0, 0].bar(range(len(edu_salary_mean)), edu_salary_mean.values, color=['#94a3b8', '#3b82f6', '#1d4ed8', '#cbd5e1'])
axes[0, 0].set_xticks(range(len(edu_salary_mean)))
axes[0, 0].set_xticklabels([edu_labels.get(i, str(i)) for i in edu_salary_mean.index], fontsize=10)
axes[0, 0].set_ylabel('平均薪资 (元/月)')
axes[0, 0].set_title('学历对薪资的影响', fontsize=13)
for i, v in enumerate(edu_salary_mean.values):
    axes[0, 0].text(i, v + 200, f'{v:.0f}', ha='center', fontsize=9)

# 城市对薪资的影响
city_salary = df.groupby('城市')['平均薪资'].agg(['count', 'mean']).query('count >= 5').sort_values('mean', ascending=False)
axes[0, 1].bar(range(len(city_salary)), city_salary['mean'].values, color='#2563eb', alpha=0.7)
axes[0, 1].set_xticks(range(len(city_salary)))
axes[0, 1].set_xticklabels(city_salary.index, fontsize=9, rotation=30)
axes[0, 1].set_ylabel('平均薪资 (元/月)')
axes[0, 1].set_title('城市对薪资的影响', fontsize=13)

# 技能数量对薪资的影响
df['技能总数'] = df[skill_cols].sum(axis=1)
skill_bins = pd.cut(df['技能总数'], bins=5)
skill_salary = df.groupby(skill_bins)['平均薪资'].mean()
axes[1, 0].plot(range(len(skill_salary)), skill_salary.values, marker='o', linewidth=2, color='#d97706')
axes[1, 0].set_xticks(range(len(skill_salary)))
axes[1, 0].set_xticklabels([f'{int(interval.left)}-{int(interval.right)}' for interval in skill_salary.index], fontsize=8)
axes[1, 0].set_xlabel('技能数量区间')
axes[1, 0].set_ylabel('平均薪资 (元/月)')
axes[1, 0].set_title('技能广度对薪资的影响', fontsize=13)

# 技能簇对薪资的影响
cluster_cols = {
    '编程技能': ['Python', 'SQL', 'Java', 'R', 'Scala', 'C++', 'Go'],
    '大数据技能': ['Hadoop', 'Spark', 'Flink', 'Hive', 'Kafka', 'HBase'],
    'AI技能': ['机器学习', '深度学习', '大模型', 'Prompt', 'RAG', 'Agent'],
    '数据治理': ['数据治理', '元数据管理', 'DAMA', 'DCMM', 'CDMP']
}
cluster_salaries = {}
for cluster_name, skills in cluster_cols.items():
    has_skill = df[skills].sum(axis=1) >= 1
    cluster_salaries[cluster_name] = [df[has_skill]['平均薪资'].mean(), df[~has_skill]['平均薪资'].mean()]

cluster_df = pd.DataFrame(cluster_salaries, index=['掌握技能', '未掌握']).T
cluster_df.plot(kind='bar', ax=axes[1, 1], color=['#2563eb', '#94a3b8'], edgecolor='white')
axes[1, 1].set_title('技能簇对薪资的影响', fontsize=13)
axes[1, 1].set_ylabel('平均薪资 (元/月)')
axes[1, 1].legend(fontsize=9)
axes[1, 1].tick_params(axis='x', rotation=15)

plt.tight_layout()
save_chart(fig, 'salary_factors.svg')


# ============ 8. 岗位技能雷达图（按6大类） ============
print("\n[8] 岗位技能雷达图（按6大类）...")

# 先用05的规则给数据打上6大类标签
import re

def reclassify_to_6(row):
    title = str(row.get('职位名称', ''))
    if re.search(r'数据分析|数据运营|经营分析|业务分析|商业分析|BI|数据报表|数据专员', title):
        return '数据分析师'
    if re.search(r'标注|数据标注|AI标注|人工智能标注|数据采集|爬虫|数据标记', title):
        return 'AI数据标注'
    if re.search(r'数据开发|ETL|数仓|数据仓库|数据平台|大数据[^分]|大数据工程|大数据架构|'
                 r'Spark|Flink|Hadoop', title, re.IGNORECASE):
        return '大数据开发'
    if re.search(r'数据挖掘|挖掘', title):
        return '大数据开发'
    if re.search(r'运维|运维开发|DBA|数据库管理|数据库运维|平台运维|SRE|系统运维', title):
        return '运维'
    if re.search(r'数据治理|数据管理|数据标准|数据质量|数据安全|数据合规|'
                 r'元数据|数据资产|数据架构', title):
        return '数据治理'
    return '其他'

df['6大类'] = df.apply(reclassify_to_6, axis=1)

# 6个大类全量展示
radar_categories = ['数据分析师', 'AI数据标注', '大数据开发', '运维', '数据治理', '其他']
radar_skills = ['Python', 'SQL', 'Spark', 'Hadoop', 'Flink', 'Hive',
                '机器学习', '大模型', '数据治理', '数据可视化']

fig, ax = plt.subplots(figsize=(10, 10), subplot_kw=dict(polar=True))

angles = np.linspace(0, 2 * np.pi, len(radar_skills), endpoint=False).tolist()
angles += angles[:1]

colors_polar = ['#2563eb', '#d97706', '#059669', '#dc2626', '#8b5cf6', '#64748b']

for idx, cat in enumerate(radar_categories):
    subset = df[df['6大类'] == cat]
    if len(subset) == 0:
        continue
    values = []
    for skill in radar_skills:
        if skill in df.columns:
            values.append(subset[skill].mean() * 100)
        else:
            values.append(0)
    values += values[:1]
    ax.plot(angles, values, 'o-', linewidth=2, label=cat, color=colors_polar[idx])
    ax.fill(angles, values, alpha=0.1, color=colors_polar[idx])

ax.set_xticks(angles[:-1])
ax.set_xticklabels(radar_skills, fontsize=10)
ax.set_title('六大类岗位技能需求雷达图', fontsize=14, pad=20)
ax.legend(loc='upper right', bbox_to_anchor=(1.3, 1.1))
ax.set_ylim(0, 100)

plt.tight_layout()
save_chart(fig, 'skill_radar.svg')

print("雷达图生成完成（6大类）")


# ============ 9. 保存分析结果摘要 ============
summary = {
    '总岗位数': len(df),
    '平均薪资': f"{df['平均薪资'].mean():.0f} 元/月",
    '薪资中位数': f"{df['平均薪资'].median():.0f} 元/月",
    '薪资范围': f"{df['平均薪资'].min():.0f} - {df['平均薪资'].max():.0f} 元/月",
    '技能总数': len(skill_cols),
    '最高需求技能': skill_counts.index[0],
}

print("\n" + "=" * 50)
print("分析结果摘要")
print("=" * 50)
for k, v in summary.items():
    print(f"  {k}: {v}")
print(f"\n所有图表已保存至: {OUTPUT_DIR}")
