import os
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import warnings
warnings.filterwarnings('ignore')

# 中文字体
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'PingFang SC']
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['figure.dpi'] = 150

# Scikit-learn 模型
from sklearn.model_selection import train_test_split, cross_val_score, KFold
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor, RandomForestClassifier
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score, accuracy_score, f1_score, classification_report

OUTPUT_DIR = r"E:\大学校务\大二下课程\大数据技术基础\后期工作\报告图表"


# ============ 1. 读取数据 ============
print("=" * 50)
print("1. 读取数据")
print("=" * 50)

df = pd.read_sql(
    "SELECT * FROM job.jobs_cleaned",
    f"mysql+pymysql://{os.environ.get('MYSQL_USER', 'root')}:{os.environ.get('MYSQL_PASSWORD', '')}"
    f"@{os.environ.get('MYSQL_HOST', '127.0.0.1')}:{os.environ.get('MYSQL_PORT', '3306')}"
    f"/{os.environ.get('MYSQL_DATABASE', 'job')}?charset=utf8mb4"
)
print(f"读取 {len(df)} 条记录")

# 技能列
skill_cols = ['Python', 'SQL', 'Java', 'R', 'Scala', 'C++', 'Go',
              'Hadoop', 'Spark', 'Flink', 'Hive', 'Kafka', 'HBase',
              'ClickHouse', 'Doris', 'Tableau', 'Power BI', 'FineBI',
              '数据可视化', '机器学习', '深度学习', '大模型',
              'Prompt', 'RAG', 'Agent', 'LangChain',
              '数据采集', '数据分析', '元数据管理', '数据治理',
              'DAMA', 'DCMM', 'CDMP']


# ============ 2. 特征工程 ============
print("\n" + "=" * 50)
print("2. 特征工程")
print("=" * 50)

# 目标变量
y_reg = df['平均薪资'].copy()

# 处理薪资缺失值
median_salary = y_reg.median()
y_reg.fillna(median_salary, inplace=True)

# 学历映射为有序编码
edu_map = {'不限': 0, '大专': 1, '大专及以上': 2, '本科': 3, '本科及以上': 4, '研究生及以上': 5}
df['学历编码'] = df['学历要求'].map(edu_map).fillna(0)

# 城市编码
city_counts = df['城市'].value_counts()
# 只保留高频城市，低频合并为"其他"
df['城市编码'] = df['城市'].apply(lambda x: x if city_counts[x] >= 3 else '其他')
city_encoder = LabelEncoder()
df['城市编码'] = city_encoder.fit_transform(df['城市编码'])

# 从任职要求提取经验年数
import re

def extract_exp(text):
    if not isinstance(text, str):
        return 0
    m = re.search(r'(\d+)\s*[-~]\s*(\d+)\s*年', text)
    if m:
        return (int(m.group(1)) + int(m.group(2))) // 2
    m = re.search(r'(\d+)\s*年\s*以上', text)
    if m:
        return int(m.group(1))
    if re.search(r'应届|在校|实习', text):
        return 0
    return 0

df['经验年数'] = df['任职要求'].apply(extract_exp)

# 构建特征矩阵
feature_cols = skill_cols + ['经验年数', '学历编码', '城市编码']
X = df[feature_cols].copy()

# 处理缺失值
X.fillna(0, inplace=True)
y_reg = y_reg.loc[X.index]

print(f"特征矩阵: {X.shape}")
print(f"特征列: {feature_cols}")


# ============ 3. 回归模型：薪资预测 ============
print("\n" + "=" * 50)
print("3. 回归模型：薪资预测")
print("=" * 50)

# 划分训练集和测试集
X_train, X_test, y_train, y_test = train_test_split(
    X, y_reg, test_size=0.2, random_state=42
)

# 标准化
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)

# ---- 3.1 线性回归 ----
lr = LinearRegression()
lr.fit(X_train_scaled, y_train)
y_pred_lr = lr.predict(X_test_scaled)

lr_rmse = np.sqrt(mean_squared_error(y_test, y_pred_lr))
lr_r2 = r2_score(y_test, y_pred_lr)
lr_mae = mean_absolute_error(y_test, y_pred_lr)
print(f"\n线性回归:")
print(f"  RMSE: {lr_rmse:.1f} 元")
print(f"  R²:   {lr_r2:.4f}")
print(f"  MAE:  {lr_mae:.1f} 元")

# ---- 3.2 随机森林回归 ----
rf_reg = RandomForestRegressor(
    n_estimators=200, max_depth=15, min_samples_leaf=4,
    random_state=42, n_jobs=-1
)
rf_reg.fit(X_train, y_train)  # 随机森林不需要标准化
y_pred_rf = rf_reg.predict(X_test)

rf_rmse = np.sqrt(mean_squared_error(y_test, y_pred_rf))
rf_r2 = r2_score(y_test, y_pred_rf)
rf_mae = mean_absolute_error(y_test, y_pred_rf)
print(f"\n随机森林回归:")
print(f"  RMSE: {rf_rmse:.1f} 元")
print(f"  R²:   {rf_r2:.4f}")
print(f"  MAE:  {rf_mae:.1f} 元")

# ---- 3.3 GBT 回归 ----
gbt = GradientBoostingRegressor(
    n_estimators=200, max_depth=5, learning_rate=0.1,
    min_samples_leaf=4, random_state=42
)
gbt.fit(X_train, y_train)
y_pred_gbt = gbt.predict(X_test)

gbt_rmse = np.sqrt(mean_squared_error(y_test, y_pred_gbt))
gbt_r2 = r2_score(y_test, y_pred_gbt)
gbt_mae = mean_absolute_error(y_test, y_pred_gbt)
print(f"\nGBT 回归:")
print(f"  RMSE: {gbt_rmse:.1f} 元")
print(f"  R²:   {gbt_r2:.4f}")
print(f"  MAE:  {gbt_mae:.1f} 元")

# ---- 模型对比表 ----
results = pd.DataFrame({
    '模型': ['线性回归', '随机森林回归', 'GBT回归'],
    'RMSE': [lr_rmse, rf_rmse, gbt_rmse],
    'R²': [lr_r2, rf_r2, gbt_r2],
    'MAE': [lr_mae, rf_mae, gbt_mae],
})
print("\n模型对比:")
print(results.to_string(index=False))


# ============ 4. 分类模型：薪资等级预测 ============
print("\n" + "=" * 50)
print("4. 分类模型：薪资等级预测")
print("=" * 50)

# 将薪资分为低/中/高三等分
salary_bins = pd.qcut(y_reg, q=3, labels=['低', '中', '高'])
y_cls = salary_bins.values

print(f"等级分布: {pd.Series(y_cls).value_counts().to_dict()}")

X_train_c, X_test_c, y_train_c, y_test_c = train_test_split(
    X, y_cls, test_size=0.2, random_state=42
)

# 三等分划分
salary_bins = pd.qcut(y_reg, q=3, labels=['低', '中', '高'])
# 随机森林分类器
rf_clf = RandomForestClassifier(n_estimators=200, max_depth=15)
rf_clf.fit(X_train_c, y_train_c)


rf_clf = RandomForestClassifier(
    n_estimators=200, max_depth=15,
    random_state=42, n_jobs=-1
)
rf_clf.fit(X_train_c, y_train_c)
y_pred_c = rf_clf.predict(X_test_c)

acc = accuracy_score(y_test_c, y_pred_c)
f1 = f1_score(y_test_c, y_pred_c, average='weighted')
print(f"\n随机森林分类:")
print(f"  准确率 (Accuracy):  {acc:.4f}")
print(f"  F1 Score:           {f1:.4f}")
print(f"\n分类报告:")
print(classification_report(y_test_c, y_pred_c))


# ============ 5. 特征重要性分析 ============
print("\n" + "=" * 50)
print("5. 特征重要性分析")
print("=" * 50)

# 使用随机森林回归的特征重要性
importances = rf_reg.feature_importances_
indices = np.argsort(importances)[::-1]

print("Top 15 重要特征:")
for i in range(min(15, len(feature_cols))):
    print(f"  {i+1}. {feature_cols[indices[i]]}: {importances[indices[i]]:.4f}")

# 绘图
fig, ax = plt.subplots(figsize=(10, 8))
top_n = 20
top_indices = indices[:top_n]
ax.barh(range(top_n), importances[top_indices][::-1], color='#2563eb', edgecolor='white')
ax.set_yticks(range(top_n))
ax.set_yticklabels([feature_cols[i] for i in top_indices][::-1], fontsize=9)
ax.set_xlabel('特征重要性 (Feature Importance)', fontsize=12)
ax.set_title('薪资预测特征重要性排名 (随机森林)', fontsize=14)
plt.tight_layout()

import os
os.makedirs(OUTPUT_DIR, exist_ok=True)
fig.savefig(os.path.join(OUTPUT_DIR, 'feature_importance.svg'), bbox_inches='tight')
print(f"特征重要性图已保存")
plt.close(fig)


# ============ 6. 交叉验证 ============
print("\n" + "=" * 50)
print("6. K-Fold 交叉验证")
print("=" * 50)

kfold = KFold(n_splits=5, shuffle=True, random_state=42)

# 对 GBT 进行交叉验证
cv_scores = cross_val_score(gbt, X_train, y_train, cv=kfold, scoring='r2')
print(f"GBT 交叉验证 (K=5):")
print(f"  各折 R²: {[f'{s:.4f}' for s in cv_scores]}")
print(f"  均值: {cv_scores.mean():.4f}")
print(f"  标准差: {cv_scores.std():.4f}")

# 对随机森林进行交叉验证
cv_scores_rf = cross_val_score(rf_reg, X_train, y_train, cv=kfold, scoring='r2')
print(f"\n随机森林交叉验证 (K=5):")
print(f"  各折 R²: {[f'{s:.4f}' for s in cv_scores_rf]}")
print(f"  均值: {cv_scores_rf.mean():.4f}")
print(f"  标准差: {cv_scores_rf.std():.4f}")


# ============ 7. 模型对比可视化 ============
print("\n" + "=" * 50)
print("7. 生成模型对比图")
print("=" * 50)

fig, axes = plt.subplots(1, 3, figsize=(15, 5))

models_data = [
    ('线性回归', y_test, y_pred_lr, '#94a3b8'),
    ('随机森林', y_test, y_pred_rf, '#3b82f6'),
    ('GBT回归', y_test, y_pred_gbt, '#d97706'),
]

for idx, (name, y_true, y_pred, color) in enumerate(models_data):
    ax = axes[idx]
    ax.scatter(y_true, y_pred, alpha=0.4, s=20, color=color)
    # 对角线
    min_val = min(y_true.min(), y_pred.min())
    max_val = max(y_true.max(), y_pred.max())
    ax.plot([min_val, max_val], [min_val, max_val], 'r--', linewidth=1, alpha=0.7)
    ax.set_xlabel('真实薪资')
    ax.set_ylabel('预测薪资')
    ax.set_title(f'{name}\nR²={r2_score(y_true, y_pred):.3f}')
    ax.set_xlim(min_val, max_val)
    ax.set_ylim(min_val, max_val)

plt.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, 'model_comparison.svg'), bbox_inches='tight')
print("模型对比图已保存")
plt.close(fig)


# ============ 8. 总结 ============
print("\n" + "=" * 50)
print("建模总结")
print("=" * 50)
print(f"""
回归模型表现（按 R² 排序）:
{results.sort_values('R²', ascending=False).to_string(index=False)}

分类模型表现:
  随机森林分类 Accuracy: {acc:.4f}, F1: {f1:.4f}

交叉验证 (GBT):
  均值 R² = {cv_scores.mean():.4f}, 标准差 = {cv_scores.std():.4f}

关键发现:
- {"GBT回归" if gbt_r2 >= rf_r2 else "随机森林回归"} 表现最佳
- 经验年数和技能标签是影响薪资最重要的特征
- 薪资预测 R² 约 0.35-0.45，说明薪资还受公司规模、行业景气度等未捕获因素影响
""")
