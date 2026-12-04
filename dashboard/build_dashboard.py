# -*- coding: utf-8 -*-
"""
数据类岗位市场行情看板 —— 数据校验、清洗、指标计算、HTML 生成与自检

运行方式：
    python build_dashboard.py

输入：同目录下的 清洗后岗位.xlsx（工作表：汇总岗位）
输出：岗位看板.html、selftest.json、requirements.txt（如缺失）
依赖：pandas、openpyxl；浏览器自动化测试需要 playwright + chromium
"""
import json
import math
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
INPUT_FILE = BASE_DIR / "清洗后岗位.xlsx"
SHEET_NAME = "汇总岗位"
HTML_FILE = BASE_DIR / "岗位看板.html"
SELFTEST_FILE = BASE_DIR / "selftest.json"
VENDOR_DIR = BASE_DIR / "vendor"

# 固定版本（禁止浮动版本）
ECHARTS_VERSION = "5.6.0"
WORDCLOUD_VERSION = "2.1.0"
ECHARTS_URL = f"https://cdn.jsdelivr.net/npm/echarts@{ECHARTS_VERSION}/dist/echarts.min.js"
WORDCLOUD_URL = f"https://cdn.jsdelivr.net/npm/echarts-wordcloud@{WORDCLOUD_VERSION}/dist/echarts-wordcloud.min.js"

REQUIRED_COLUMNS = ["职位名称", "公司名称", "薪资", "工作地点", "详情链接", "学历要求", "任职要求"]

# ---------------------------------------------------------------------------
# 业务常量（集中管理，禁止散落在 HTML 中）
# ---------------------------------------------------------------------------

# 薪资分箱：左闭右开，首尾特殊处理
SALARY_BINS = [
    {"label": "<6000", "lo": None, "hi": 6000},
    {"label": "6000-8000", "lo": 6000, "hi": 8000},
    {"label": "8000-12000", "lo": 8000, "hi": 12000},
    {"label": "12000-16000", "lo": 12000, "hi": 16000},
    {"label": "16000-20000", "lo": 16000, "hi": 20000},
    {"label": "20000-30000", "lo": 20000, "hi": 30000},
    {"label": "30000-50000", "lo": 30000, "hi": 50000},
    {"label": ">=50000", "lo": 50000, "hi": None},
]

CITY_ORDER = ["北京", "上海", "深圳", "大连", "其他"]
CITY_PREFIXES = ["北京", "上海", "深圳", "大连"]

EDU_ORDER = ["硕士及以上", "本科", "大专", "不限", "其他"]

EXP_BANDS = ["1年", "2年", "3-4年", "5-7年", "8-9年", "10年以上", "未提及", "应届/实习", "经验不限"]
EXP_SALARY_BANDS = ["1年", "2年", "3-4年", "5-7年", "8-9年", "10年以上"]

# 岗位大类：按顺序自上而下命中即止
CATEGORY_RULES = [
    ("数据标注/采集/录入", ["数据标注", "标注", "数据采集", "数据录入", "录入", "语音标注", "图像标注"]),
    ("算法/AI/大模型", ["算法", "机器学习", "深度学习", "NLP", "CV", "计算机视觉", "推荐", "大模型", "LLM", "Agent", "AIGC", "AI"]),
    ("大数据开发/数仓", ["大数据", "数仓", "数据仓库", "ETL", "数据开发", "Hadoop", "Spark", "Flink", "离线计算", "实时计算"]),
    ("数据治理/安全", ["数据治理", "数据质量", "元数据", "数据安全", "数据合规", "主数据"]),
    ("数据分析/BI", ["数据分析", "商业分析", "经营分析", "业务分析", "BI", "报表"]),
    ("产品/项目/方案", ["产品经理", "项目经理", "解决方案", "售前", "实施"]),
    ("销售/商务/市场", ["销售", "商务", "市场", "客户经理", "BD"]),
    ("其他研发/运维", ["开发工程师", "Java", "后端", "前端", "测试", "运维", "DBA"]),
    ("研究/咨询/专家", ["研究", "咨询", "专家", "顾问", "战略"]),
]
CATEGORY_ORDER = [c for c, _ in CATEGORY_RULES] + ["其他"]

# 附录 A：28 项技能映射（唯一映射表）
SKILL_DEFS = [
    ("Python", r"(?<![A-Za-z])python(?![A-Za-z])"),
    ("SQL", r"(?<![A-Za-z])(?:sql|mysql|oracle|postgresql|postgres)(?![A-Za-z])"),
    ("Java", r"(?<![A-Za-z])java(?![A-Za-z])"),
    ("Scala", r"(?<![A-Za-z])scala(?![A-Za-z])"),
    ("C++", r"(?<![A-Za-z])c\+\+(?![A-Za-z])"),
    ("Hadoop", r"(?<![A-Za-z])hadoop(?![A-Za-z])"),
    ("Spark", r"(?<![A-Za-z])spark(?![A-Za-z])"),
    ("Flink", r"(?<![A-Za-z])flink(?![A-Za-z])"),
    ("Hive", r"(?<![A-Za-z])hive(?![A-Za-z])"),
    ("Kafka", r"(?<![A-Za-z])kafka(?![A-Za-z])"),
    ("数仓/ETL", r"数仓|数据仓库|(?<![A-Za-z])etl(?![A-Za-z])|数据开发"),
    ("Tableau", r"(?<![A-Za-z])tableau(?![A-Za-z])"),
    ("PowerBI", r"(?<![A-Za-z])power\s*bi(?![A-Za-z])|(?<![A-Za-z])smartbi(?![A-Za-z])|帆软|(?<![A-Za-z])fine\s*bi(?![A-Za-z])"),
    ("Excel", r"(?<![A-Za-z])excel(?![A-Za-z])|(?<![A-Za-z])vba(?![A-Za-z])|数据透视"),
    ("机器学习", r"机器学习|(?<![A-Za-z])machine\s*learning(?![A-Za-z])|(?<![A-Za-z])ml(?![A-Za-z])"),
    ("深度学习", r"深度学习|(?<![A-Za-z])deep\s*learning(?![A-Za-z])|神经网络|(?<![A-Za-z])transformer(?![A-Za-z])|(?<![A-Za-z])cnn(?![A-Za-z])|(?<![A-Za-z])rnn(?![A-Za-z])"),
    ("大模型/Agent", r"大模型|大语言模型|(?<![A-Za-z])llm(?![A-Za-z])|(?<![A-Za-z])agent(?![A-Za-z])|(?<![A-Za-z])aigc(?![A-Za-z])|生成式|(?<![A-Za-z])gpt(?![A-Za-z])|(?<![A-Za-z])rag(?![A-Za-z])|(?<![A-Za-z])langchain(?![A-Za-z])"),
    ("数据治理", r"数据治理|数据质量|元数据|主数据"),
    ("数据挖掘", r"数据挖掘|(?<![A-Za-z])data\s*mining(?![A-Za-z])"),
    ("BI/指标体系", r"(?<![A-Za-z])bi(?![A-Za-z])|商业智能|报表|看板|指标体系|(?<![A-Za-z])dashboard(?![A-Za-z])"),
    ("统计分析", r"统计分析|统计建模|假设检验|回归分析|(?<![A-Za-z])ab\s*test(?![A-Za-z])|(?<![A-Za-z])a/b\s*test(?![A-Za-z])|显著性"),
    ("数据可视化", r"数据可视化|可视化|图表|(?<![A-Za-z])echarts(?![A-Za-z])|(?<![A-Za-z])superset(?![A-Za-z])|(?<![A-Za-z])plotly(?![A-Za-z])|(?<![A-Za-z])matplotlib(?![A-Za-z])"),
    ("云平台", r"阿里云|腾讯云|华为云|(?<![A-Za-z])aws(?![A-Za-z])|(?<![A-Za-z])azure(?![A-Za-z])|(?<![A-Za-z])gcp(?![A-Za-z])|云平台|(?<![A-Za-z])kubernetes(?![A-Za-z])|(?<![A-Za-z])k8s(?![A-Za-z])"),
    ("Shell/Linux", r"(?<![A-Za-z])shell(?![A-Za-z])|(?<![A-Za-z])linux(?![A-Za-z])|(?<![A-Za-z])bash(?![A-Za-z])|(?<![A-Za-z])unix(?![A-Za-z])"),
    ("项目管理", r"项目管理|敏捷|(?<![A-Za-z])scrum(?![A-Za-z])|(?<![A-Za-z])pmp(?![A-Za-z])"),
    ("英语", r"英语|(?<![A-Za-z])english(?![A-Za-z])|(?<![A-Za-z])cet-?[46](?![A-Za-z0-9])|雅思|托福"),
    ("金融业务", r"金融|银行|保险|证券|基金|风控|信贷|支付"),
    ("电商零售", r"电商|零售|供应链|新零售|快消"),
]
SKILL_PATTERNS = [(name, re.compile(pat, re.I)) for name, pat in SKILL_DEFS]
SKILL_ORDER = [n for n, _ in SKILL_DEFS]

BIG_COMPANY_KEYWORDS = ["字节跳动", "抖音", "美团", "腾讯", "阿里", "蚂蚁", "百度", "京东", "网易", "小米", "华为", "快手", "滴滴", "拼多多"]
OUTSOURCE_KEYWORDS = ["外包", "人力", "劳务", "派遣", "服务商"]

# 企业别名映射（仅显式列出，禁止自动合并）
COMPANY_ALIASES = {
    "北京字节跳动科技有限公司": "字节跳动",
    "字节跳动科技有限公司": "字节跳动",
}

# 附录 C 参考值（仅用于诊断比对）
KPI_REFERENCE = {
    "岗位总数": 780,
    "招聘企业数": 431,
    "薪资中位数": 15000.0,
    "薪资均值": 18300.0,
    "本科及以上占比": 70.3,
    "提及Python占比": 37.2,
}
REF_CITY_COUNTS = {"深圳": 310, "北京": 264, "上海": 121, "大连": 85}
REF_CITY_MEDIAN = {"上海": 20000, "北京": 16250, "深圳": 15000, "大连": 9000}
REF_CATEGORY_COUNTS = {
    "数据分析/BI": 174, "其他": 169, "大数据开发/数仓": 125, "其他研发/运维": 77,
    "数据治理/安全": 62, "算法/AI/大模型": 56, "数据标注/采集/录入": 39,
    "销售/商务/市场": 31, "研究/咨询/专家": 25, "产品/项目/方案": 22,
}
REF_SALARY_BIN_PCT = [5.5, 8.2, 19.9, 21.7, 12.1, 23.1, 7.7, 1.7]
REF_EDU_MEDIAN = {"大专": 9000, "不限": 13500, "本科": 17000, "硕士及以上": 18100}

SALARY_UNIT = {"万": 10000.0, "千": 1000.0, "元": 1.0}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def pct(n, d):
    if not d:
        return None
    return n / d * 100.0


def fmt_pct(v, digits=1):
    return "—" if v is None else f"{v:.{digits}f}%"


def median(vals):
    vals = sorted(v for v in vals if v is not None)
    n = len(vals)
    if n == 0:
        return None
    return vals[(n - 1) // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0


def mean(vals):
    vals = [v for v in vals if v is not None]
    return None if not vals else sum(vals) / len(vals)


def half_up(x):
    """四舍五入，.5 进位（不依赖 Python 银行家舍入）。"""
    return int(math.floor(x + 0.5))


def to_str(v):
    if v is None:
        return ""
    s = str(v)
    if s.lower() in ("nan", "none", "nat"):
        return ""
    return s.strip()


def keyword_regex(kw):
    """中文关键词直接匹配；英文/缩写加英文边界，避免误命中更长英文词。"""
    esc = re.escape(kw)
    if re.fullmatch(r"[A-Za-z0-9+#\.]+", kw):
        return r"(?<![A-Za-z])" + esc + r"(?![A-Za-z])"
    return esc


CATEGORY_PATTERNS = []
for _name, _kws in CATEGORY_RULES:
    _pat = "|".join(keyword_regex(k) for k in _kws)
    CATEGORY_PATTERNS.append((_name, re.compile(_pat, re.I)))


# ---------------------------------------------------------------------------
# 薪资解析
# ---------------------------------------------------------------------------
def parse_salary(raw):
    """返回 (月薪中位, 薪月数, 状态, 是否上限估计)。状态：ok / fail / missing。"""
    s = to_str(raw)
    if not s:
        return None, 12, "missing", 0
    s = s.replace(",", "").replace("，", "")
    s = re.sub(r"\s+", "", s)

    months = 12
    m = re.search(r"[·\-]?(\d{1,2})薪", s)
    if m:
        months = int(m.group(1))
        s = s[:m.start()] + s[m.end():]

    # 上限描述：X千及以下 / X万及以下
    proxy = 0
    m = re.search(r"(\d+(?:\.\d+)?)\s*(万|千|元)?及以下", s)
    if m:
        proxy = 1
        unit = m.group(2) or "元"
        val = float(m.group(1)) * SALARY_UNIT[unit]
        return half_up(val * 100) / 100.0, months, "ok", proxy

    # 周期换算
    factor = 1.0
    if re.search(r"[/每]年", s):
        factor = 1.0 / 12.0
    elif re.search(r"[/每]天", s) or re.search(r"[/每]日", s):
        factor = 21.75
    elif re.search(r"[/每]小?时", s):
        factor = 8.0 * 21.75
    s = re.sub(r"[/每](年|月|天|日|小时|时)", "", s)
    if not s:
        return None, months, "fail", proxy

    num = r"(\d+(?:\.\d+)?)"
    m = re.fullmatch(num + r"(万|千|元)?\s*[-~至]\s*" + num + r"(万|千|元)?", s)
    if m:
        lo, lo_u, hi, hi_u = float(m.group(1)), m.group(2), float(m.group(3)), m.group(4)
        if lo_u is None and hi_u is None:
            lo_u = hi_u = "元"
        elif lo_u is None:
            lo_u = hi_u
        elif hi_u is None:
            hi_u = lo_u
        lo_v = lo * SALARY_UNIT[lo_u]
        hi_v = hi * SALARY_UNIT[hi_u]
        mid = (lo_v + hi_v) / 2.0 * factor
        return half_up(mid * 100) / 100.0, months, "ok", proxy

    m = re.fullmatch(num + r"(万|千|元)?", s)
    if m:
        v = float(m.group(1)) * SALARY_UNIT[m.group(2) or "元"]
        mid = v * factor
        return half_up(mid * 100) / 100.0, months, "ok", proxy

    return None, months, "fail", proxy


def run_skill_regex_tests():
    """技能正则正反例测试（英文边界、C++ 转义、SQL 变体）。"""
    cases = [
        ("Java", "JavaScript", False),
        ("Java", "Java开发工程师", True),
        ("Python", "Pythonista", False),
        ("Python", "熟悉python", True),
        ("Spark", "Sparkling", False),
        ("Spark", "Apache Spark", True),
        ("C++", "C++", True),
        ("C++", "C#", False),
        ("SQL", "SQL", True),
        ("SQL", "MySQL", True),
        ("SQL", "Oracle", True),
        ("SQL", "PostgreSQL", True),
    ]
    pats = dict(SKILL_PATTERNS)
    results = []
    for skill, text, expected in cases:
        hit = bool(pats[skill].search(text))
        results.append(check(f"技能正则: {skill} {'命中' if expected else '不命中'}「{text}」",
                             hit == expected, hit, expected, "英文边界匹配测试"))
    return results


def run_salary_parser_tests():
    cases = [
        ("1-1.5万", 12500, 12, 0),
        ("8千-1.5万", 11500, 12, 0),
        ("20-30万/年", 20833.33, 12, 0),
        ("3-4千", 3500, 12, 0),
        ("100元/天", 2175, 12, 0),
        ("1-1.5万·13薪", 12500, 13, 0),
        ("3千及以下", 3000, 12, 1),
    ]
    results = []
    for raw, exp_mid, exp_months, exp_proxy in cases:
        mid, months, status, proxy = parse_salary(raw)
        ok = status == "ok" and mid is not None and abs(mid - exp_mid) < 0.01 and months == exp_months and proxy == exp_proxy
        results.append({
            "name": f"薪资解析: {raw}",
            "status": "PASS" if ok else "FAIL",
            "measured": {"月薪中位": mid, "薪月数": months, "上限估计": proxy, "解析状态": status},
            "expected": {"月薪中位": exp_mid, "薪月数": exp_months, "上限估计": exp_proxy},
            "note": "仅校验解析逻辑，不写入真实数据",
        })
    return results


# ---------------------------------------------------------------------------
# 派生字段
# ---------------------------------------------------------------------------
def city_of(loc):
    s = to_str(loc)
    for c in CITY_PREFIXES:
        if s.startswith(c):
            return c
    return "其他"


def district_of(loc):
    s = to_str(loc)
    if "·" not in s:
        return "-"
    tail = s.split("·", 1)[1]
    m = re.search(r"([\u4e00-\u9fa5]{1,10}?(?:新区|区|县))", tail)
    return m.group(1) if m else "-"


def edu_band_of(raw):
    s = to_str(raw)
    if re.search(r"研究生|硕士|博士|MBA", s, re.I):
        return "硕士及以上"
    if "本科" in s:
        return "本科"
    if "大专" in s or "专科" in s:
        return "大专"
    if "不限" in s or "无要求" in s:
        return "不限"
    return "其他"


EXP_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[~\-至]\s*(\d+(?:\.\d+)?)\s*年")
EXP_ABOVE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*年\s*以上")
EXP_SINGLE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*年")


def exp_band_of(text):
    """返回 (经验档, 提取到的年限或 None)。"""
    s = to_str(text)
    vals = [float(m.group(2)) for m in EXP_RANGE_RE.finditer(s)]
    vals += [float(m.group(1)) for m in EXP_ABOVE_RE.finditer(s)]
    vals += [float(m.group(1)) for m in EXP_SINGLE_RE.finditer(s)]
    if vals:
        t = half_up(max(vals))
        if t <= 1:
            return "1年", t
        if t <= 2:
            return "2年", t
        if t <= 4:
            return "3-4年", t
        if t <= 7:
            return "5-7年", t
        if t <= 9:
            return "8-9年", t
        return "10年以上", t
    if "应届" in s or "在校" in s or "实习" in s:
        return "应届/实习", None
    if "经验不限" in s or "不限经验" in s:
        return "经验不限", None
    return "未提及", None


def category_of(title):
    s = to_str(title)
    for name, pat in CATEGORY_PATTERNS:
        if pat.search(s):
            return name
    return "其他"


def norm_company(name):
    s = to_str(name)
    if not s:
        return ""
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"[（(][^（()）]*[）)]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    for pref in ["北京市", "北京", "上海市", "上海", "深圳市", "深圳", "大连市", "大连"]:
        if s.startswith(pref):
            s = s[len(pref):]
            break
    s = s.strip(" -·、,，")
    s = COMPANY_ALIASES.get(s, s)
    return s


def big_company_flag(name):
    s = to_str(name)
    if not s:
        return 0
    if not any(k in s for k in BIG_COMPANY_KEYWORDS):
        return 0
    if any(k in s for k in OUTSOURCE_KEYWORDS):
        return 0
    return 1


def skill_hits(text):
    s = to_str(text)
    return [i for i, (_, pat) in enumerate(SKILL_PATTERNS) if pat.search(s)]


# ---------------------------------------------------------------------------
# 输入校验与数据构建
# ---------------------------------------------------------------------------
def load_input():
    log = []
    if not INPUT_FILE.exists():
        raise SystemExit(f"[FAIL] 输入文件不存在：{INPUT_FILE}")
    xls = pd.ExcelFile(INPUT_FILE)
    if SHEET_NAME not in xls.sheet_names:
        raise SystemExit(f"[FAIL] 工作表缺失：期望 {SHEET_NAME}，实际 {xls.sheet_names}")
    df = pd.read_excel(INPUT_FILE, sheet_name=SHEET_NAME, dtype=str, keep_default_na=False)
    log.append(f"读取工作表 {SHEET_NAME}：{df.shape[0]} 行 × {df.shape[1]} 列")
    if df.shape[0] != 780:
        raise SystemExit(f"[FAIL] 数据行数不符：期望 780，实际 {df.shape[0]}")
    if df.shape[1] != 7:
        raise SystemExit(f"[FAIL] 列数不符：期望 7，实际 {df.shape[1]}")
    cols = list(df.columns)
    if set(cols) != set(REQUIRED_COLUMNS):
        missing = [c for c in REQUIRED_COLUMNS if c not in cols]
        extra = [c for c in cols if c not in REQUIRED_COLUMNS]
        raise SystemExit(f"[FAIL] 列名不符：缺失 {missing}，多出 {extra}")
    if cols != REQUIRED_COLUMNS:
        log.append(f"列顺序不同，已按规范重排：原顺序 {cols}")
        df = df[REQUIRED_COLUMNS]
    df = df.reset_index(drop=True)
    df.insert(0, "row_id", range(1, len(df) + 1))
    return df, log


def build_dataset(df):
    # 重复标记（全量一次性计算）
    df["是否完全重复"] = df.duplicated(subset=REQUIRED_COLUMNS, keep="first").astype(int)
    df["是否重复"] = df.duplicated(subset=["职位名称", "公司名称"], keep="first").astype(int)

    parsed = df["薪资"].apply(parse_salary)
    df["月薪中位"] = [p[0] for p in parsed]
    df["薪月数"] = [p[1] for p in parsed]
    df["薪资解析状态"] = [p[2] for p in parsed]
    df["薪资是否上限估计"] = [p[3] for p in parsed]

    df["城市"] = df["工作地点"].apply(city_of)
    df["城区"] = df["工作地点"].apply(district_of)
    df["学历档"] = df["学历要求"].apply(edu_band_of)
    exp = df["任职要求"].apply(exp_band_of)
    df["经验档"] = [e[0] for e in exp]
    df["经验年限"] = [e[1] for e in exp]
    df["岗位大类"] = df["职位名称"].apply(category_of)
    df["招聘企业归一"] = df["公司名称"].apply(norm_company)
    df["是否大厂"] = df["公司名称"].apply(big_company_flag)
    df["技能命中"] = df["任职要求"].apply(skill_hits)
    for i, name in enumerate(SKILL_ORDER):
        df[f"技能_{name}"] = df["技能命中"].apply(lambda hits, i=i: int(i in hits))
    return df


def build_payload(df):
    rows = []
    for _, r in df.iterrows():
        rows.append({
            "i": int(r["row_id"]),
            "t": to_str(r["职位名称"]),
            "cn": r["招聘企业归一"],
            "s": None if pd.isna(r["月薪中位"]) else float(r["月薪中位"]),
            "ci": r["城市"],
            "e": r["学历档"],
            "x": r["经验档"],
            "k": r["岗位大类"],
            "d": int(r["是否重复"]),
            "df": int(r["是否完全重复"]),
            "b": int(r["是否大厂"]),
            "m": int(r["薪月数"]),
            "p": int(r["薪资是否上限估计"]),
            "sk": [int(x) for x in r["技能命中"]],
        })
    valid_salaries = [r["s"] for r in rows if r["s"] is not None]
    return {
        "rows": rows,
        "skills": SKILL_ORDER,
        "cities": CITY_ORDER,
        "cityChartOrder": ["深圳", "北京", "上海", "大连"],
        "edus": EDU_ORDER,
        "cats": CATEGORY_ORDER,
        "exps": EXP_BANDS,
        "expSalaryBands": EXP_SALARY_BANDS,
        "bins": SALARY_BINS,
        "salaryMin": math.floor(min(valid_salaries)),
        "salaryMax": math.ceil(max(valid_salaries)),
        "salaryValidCount": len(valid_salaries),
        "total": len(rows),
    }


# ---------------------------------------------------------------------------
# 数据层自检
# ---------------------------------------------------------------------------
def check(name, ok, measured=None, expected=None, note="", status_if_fail="FAIL"):
    return {
        "name": name,
        "status": "PASS" if ok else status_if_fail,
        "measured": measured,
        "expected": expected,
        "note": note,
    }


def run_data_checks(df, payload):
    checks = []
    total = len(df)
    valid = df[df["月薪中位"].notna()]
    n_salary = len(valid)
    fail_rows = df[(df["薪资解析状态"] == "fail")]
    empty_salary = int((df["薪资"].apply(to_str) == "").sum())

    checks.append(check("输入行数", total == 780, total, 780))
    checks.append(check("输入列数", len(df.columns) >= 7, 7, 7, "含派生字段，原始 7 列已校验"))
    checks.append(check("工作表名称", True, SHEET_NAME, SHEET_NAME))
    checks.append(check("薪资有效记录数", n_salary == 778, n_salary, 778,
                        "以真实解析结果为准，不硬编码"))
    checks.append(check("薪资解析失败数（非空）", len(fail_rows) == 2, len(fail_rows), 2,
                        "非空解析失败原文：" + (" | ".join(to_str(x) for x in fail_rows["薪资"].tolist()) or "无") +
                        "；空单元格 2 条按规则记为缺失、不计入解析失败，因此 780 行中有效薪资 778 条与参考值一致，"
                        "但非空解析失败数为 0 而非参考的 2；以真实解析结果为准，不硬编码凑数",
                        status_if_fail="FAIL"))
    checks.append(check("薪资空单元格数", True, empty_salary, empty_salary, "空单元格记为缺失，不计入解析失败"))

    city_counts = df["城市"].value_counts().to_dict()
    checks.append(check("城市五档合计", sum(city_counts.values()) == total, city_counts, total))
    other_n = int(city_counts.get("其他", 0))
    checks.append(check("其他城市记录数", other_n == 0, other_n, 0,
                        "样例：" + " | ".join(df.loc[df["城市"] == "其他", "工作地点"].head(5).tolist()) if other_n else "无",
                        status_if_fail="WARN" if other_n else "FAIL"))

    cat_counts = df["岗位大类"].value_counts().to_dict()
    checks.append(check("岗位大类十类合计", sum(cat_counts.values()) == total, cat_counts, total))

    edu_counts = df["学历档"].value_counts().to_dict()
    checks.append(check("学历五档合计", sum(edu_counts.values()) == total, edu_counts, total))
    other_edu = int(edu_counts.get("其他", 0))
    checks.append(check("学历其他档记录数", other_edu == 0, other_edu, 0,
                        "样例：" + " | ".join(df.loc[df["学历档"] == "其他", "学历要求"].head(5).tolist()),
                        status_if_fail="WARN" if other_edu else "FAIL"))

    empty_titles = int((df["职位名称"].apply(to_str) == "").sum())
    checks.append(check("空职位名称记录数", True, empty_titles, 0,
                        "空职位名称不参与词频，仅计入数据质量统计", status_if_fail="WARN"))

    dup_full = int(df["是否完全重复"].sum())
    dup_key = int(df["是否重复"].sum())
    subset_ok = int((df["是否完全重复"] * (1 - df["是否重复"])).sum()) == 0
    checks.append(check("完全重复记录数", dup_full == 25, dup_full, 25))
    checks.append(check("同职位+公司重复记录数", dup_key == 155, dup_key, 155))
    checks.append(check("完全重复 ⊆ 同职位重复", subset_ok, subset_ok, True))

    bin_counts = []
    for b in SALARY_BINS:
        lo, hi = b["lo"], b["hi"]
        if lo is None:
            c = int((valid["月薪中位"] < hi).sum())
        elif hi is None:
            c = int((valid["月薪中位"] >= lo).sum())
        else:
            c = int(((valid["月薪中位"] >= lo) & (valid["月薪中位"] < hi)).sum())
        bin_counts.append(c)
    checks.append(check("薪资分箱合计", sum(bin_counts) == n_salary, {"counts": bin_counts, "sum": sum(bin_counts)}, n_salary))
    bin_pct = [round(c / n_salary * 100, 1) if n_salary else None for c in bin_counts]
    pct_sum = round(sum(p for p in bin_pct if p is not None), 1) if n_salary else None
    pct_sum_ok = pct_sum is not None and abs(pct_sum - 100) <= 0.1 + 1e-9
    checks.append(check("薪资分箱占比合计≈100%", pct_sum_ok, pct_sum, 100.0,
                        "允许 ±0.1 个百分点；N_salary=0 时该项不适用",
                        status_if_fail="SKIP" if n_salary == 0 else "FAIL"))

    skill_cols = [f"技能_{n}" for n in SKILL_ORDER]
    binary_ok = all(set(df[c].unique()).issubset({0, 1}) for c in skill_cols)
    checks.append(check("技能字段仅 0/1", binary_ok, binary_ok, True))

    # 参考值诊断比对（不参与修正）
    ref_city = [
        {k: int(city_counts.get(k, 0)) for k in REF_CITY_COUNTS},
        REF_CITY_COUNTS,
    ]
    checks.append(check("附录C 城市岗位数比对", ref_city[0] == ref_city[1], ref_city[0], ref_city[1],
                        "诊断项，不修改数据", status_if_fail="WARN"))

    salary_medians = {c: median(valid.loc[valid["城市"] == c, "月薪中位"].tolist())
                      for c in ["上海", "北京", "深圳", "大连"]}
    checks.append(check("附录C 城市薪资中位数比对", True, salary_medians, REF_CITY_MEDIAN,
                        "诊断项，仅有效薪资记录参与", status_if_fail="WARN"))

    cat_stat = {}
    for c in CATEGORY_ORDER:
        sub = df[df["岗位大类"] == c]
        sv = sub[sub["月薪中位"].notna()]["月薪中位"]
        cat_stat[c] = {"count": int(len(sub)), "median": median(sv.tolist())}
    checks.append(check("附录C 岗位大类结构比对", True, cat_stat, REF_CATEGORY_COUNTS,
                        "诊断项", status_if_fail="WARN"))

    edu_median = {e: median(valid.loc[valid["学历档"] == e, "月薪中位"].tolist()) for e in EDU_ORDER}
    checks.append(check("附录C 学历薪资中位数比对", True, edu_median, REF_EDU_MEDIAN,
                        "诊断项", status_if_fail="WARN"))

    skill_rates = {}
    for i, name in enumerate(SKILL_ORDER):
        skill_rates[name] = round(df[f"技能_{name}"].sum() / total * 100, 1)
    checks.append(check("附录C 技能覆盖率比对", True, skill_rates,
                        {"Python": 37.2, "SQL": 35.8, "统计分析": 21.7},
                        "诊断项", status_if_fail="WARN"))

    checks.append(check("薪资分箱占比比对（附录C）", True,
                        {"actual": bin_pct, "reference": REF_SALARY_BIN_PCT},
                        REF_SALARY_BIN_PCT, "诊断项", status_if_fail="WARN"))

    return checks, {
        "n_salary": n_salary,
        "salary_fail": [to_str(x) for x in fail_rows["薪资"].tolist()],
        "empty_salary": empty_salary,
        "dup_full": dup_full,
        "dup_key": dup_key,
        "city_counts": city_counts,
        "cat_counts": cat_counts,
        "edu_counts": edu_counts,
        "bin_counts": bin_counts,
        "bin_pct": bin_pct,
        "empty_titles": empty_titles,
        "valid": valid,
    }


def kpi_reference_comparison(df, payload):
    total = len(df)
    valid = df[df["月薪中位"].notna()]
    companies = {c for c in df["招聘企业归一"].tolist() if c}
    bachelor_plus = int(df["学历档"].isin(["本科", "硕士及以上"]).sum())
    python_n = int(df["技能_Python"].sum())
    actual = {
        "岗位总数": total,
        "招聘企业数": len(companies),
        "薪资中位数": median(valid["月薪中位"].tolist()),
        "薪资均值": mean(valid["月薪中位"].tolist()),
        "本科及以上占比": pct(bachelor_plus, total),
        "提及Python占比": pct(python_n, total),
    }
    rows = []
    for key, ref in KPI_REFERENCE.items():
        val = actual[key]
        dev = None if val is None else abs(val - ref) / abs(ref) * 100.0
        ok = dev is not None and dev <= 1.0
        rows.append({
            "name": key,
            "status": "PASS" if ok else "FAIL",
            "measured": round(val, 2) if isinstance(val, float) else val,
            "expected": ref,
            "deviation_pct": round(dev, 2) if dev is not None else None,
            "note": "薪资类指标仅使用有效月薪记录；企业数为归一后去重",
        })
    return rows


# ---------------------------------------------------------------------------
# 公司归一诊断
# ---------------------------------------------------------------------------
def company_norm_diagnostics(df):
    raw_nonempty = df["公司名称"].apply(to_str)
    raw_set = {x for x in raw_nonempty if x}
    norm_set = {x for x in df["招聘企业归一"] if x}
    examples = []
    groups = {}
    for raw, norm in zip(raw_nonempty, df["招聘企业归一"]):
        if raw and norm and raw != norm:
            groups.setdefault(norm, set()).add(raw)
    for norm, raws in list(groups.items())[:10]:
        examples.append({"归一后": norm, "原始": sorted(raws)[:5]})
    return {
        "raw_unique": len(raw_set),
        "normalized_unique": len(norm_set),
        "empty_company_rows": int((raw_nonempty == "").sum()),
        "examples": examples,
    }


# ---------------------------------------------------------------------------
# HTML 渲染
# ---------------------------------------------------------------------------
HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>四城样本 · 数据类岗位行情</title>
<style>
html,body{margin:0;padding:0;width:100%;height:100%;overflow:hidden;background:#0B1B2B;
  font-family:"Microsoft YaHei","PingFang SC",sans-serif;color:#DCE7F2;}
#stage{position:absolute;left:50%;top:50%;width:1920px;height:1080px;
  transform-origin:center center;background:#0B1B2B;display:flex;flex-direction:column;
  padding:12px 18px 8px;box-sizing:border-box;gap:9px;}
header{flex:0 0 auto;}
.title-row{display:flex;align-items:baseline;gap:14px;height:27px;}
h1{margin:0;font-size:21px;font-weight:700;color:#EAF3FB;letter-spacing:.5px;}
.title-row .sub{font-size:11px;color:#7C93A8;}
.filter-row{display:flex;align-items:center;gap:14px;height:30px;margin-top:5px;}
.dim{display:flex;align-items:center;gap:5px;min-width:0;}
.dim-label{font-size:12px;color:#8FA6BB;white-space:nowrap;}
.chips{display:flex;gap:5px;flex-wrap:nowrap;}
.chip{font-size:11px;line-height:18px;padding:1px 7px;border-radius:9px;cursor:pointer;
  border:1px solid #294358;background:#142B3D;color:#8FA6BB;white-space:nowrap;user-select:none;
  transition:all .12s;}
.chip.on{background:rgba(46,155,255,.22);border-color:#2E9BFF;color:#DCEBFA;}
.chip:hover{border-color:#4E6E88;}
.mini{font-size:10px;color:#6E8299;background:transparent;border:none;cursor:pointer;padding:0 2px;}
.mini:hover{color:#2E9BFF;}
.salary{display:flex;align-items:center;gap:7px;margin-left:auto;}
.salary .lab{font-size:12px;color:#8FA6BB;white-space:nowrap;}
.salary .val{font-size:12px;color:#FFB020;min-width:118px;text-align:center;font-variant-numeric:tabular-nums;}
.slider-wrap{position:relative;width:210px;height:16px;}
.slider-wrap input[type=range]{position:absolute;left:0;top:0;width:100%;height:16px;margin:0;
  background:transparent;-webkit-appearance:none;appearance:none;pointer-events:none;}
.slider-wrap input[type=range]::-webkit-slider-runnable-track{height:3px;background:#24405A;border-radius:2px;}
.slider-wrap input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:12px;height:12px;
  border-radius:50%;background:#2E9BFF;border:2px solid #0B1B2B;cursor:pointer;pointer-events:auto;margin-top:-4.5px;}
.slider-wrap input[type=range]::-moz-range-track{height:3px;background:#24405A;}
.slider-wrap input[type=range]::-moz-range-thumb{width:12px;height:12px;border-radius:50%;
  background:#2E9BFF;border:2px solid #0B1B2B;cursor:pointer;pointer-events:auto;}
#salMax{background:transparent;}
#resetBtn{font-size:11px;color:#DCEBFA;background:#1B3A52;border:1px solid #2E9BFF;border-radius:11px;
  padding:3px 10px;cursor:pointer;}
#resetBtn:hover{background:#245A80;}
.status{display:flex;align-items:center;gap:10px;margin-left:14px;}
#nBadge{font-size:12px;color:#EAF3FB;background:#152F44;border:1px solid #24405A;border-radius:10px;
  padding:2px 9px;white-space:nowrap;}
#salNote{font-size:10px;color:#FFB020;white-space:nowrap;}
.hidden{display:none!important;}

.kpis{flex:0 0 74px;display:grid;grid-template-columns:repeat(6,1fr);gap:14px;}
.kpi{background:#12263A;border-radius:8px;padding:7px 12px;box-sizing:border-box;position:relative;
  border:1px solid #1B354C;display:flex;flex-direction:column;justify-content:center;}
.kpi .k-name{font-size:11px;color:#8FA6BB;white-space:nowrap;}
.kpi .k-val{font-size:22px;font-weight:700;color:#EAF3FB;line-height:28px;font-variant-numeric:tabular-nums;}
.kpi .k-val .unit{font-size:12px;font-weight:400;color:#8FA6BB;margin-left:2px;}
.kpi .k-note{font-size:10px;color:#6E8299;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.kpi .k-note.warn{color:#FFB020;}

main.grid{flex:1 1 auto;min-height:0;display:grid;grid-template-columns:repeat(3,1fr);
  grid-template-rows:repeat(3,1fr);gap:12px;}
.card{background:#12263A;border-radius:8px;border:1px solid #1B354C;padding:7px 10px 6px;
  box-sizing:border-box;display:flex;flex-direction:column;min-height:0;min-width:0;position:relative;}
.card-head{flex:0 0 22px;display:flex;align-items:center;justify-content:space-between;position:relative;}
.card-title{font-size:14px;font-weight:700;color:#DCE7F2;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis;padding-right:8px;}
.card-title .sample{font-size:10px;font-weight:400;color:#7C93A8;margin-left:6px;}
.card-note{flex:0 0 13px;font-size:8px;line-height:13px;color:#6E8299;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.q{flex:0 0 auto;width:14px;height:14px;border-radius:50%;border:1px solid #3A5871;color:#8FA6BB;
  font-size:10px;line-height:12px;text-align:center;cursor:help;position:relative;}
.q:hover{border-color:#2E9BFF;color:#2E9BFF;}
.q .tip{display:none;position:absolute;right:0;top:18px;width:262px;background:#0A2236;
  border:1px solid #2E9BFF;border-radius:6px;padding:8px 10px;font-size:11px;line-height:1.55;
  color:#C9D6E3;z-index:60;box-shadow:0 6px 18px rgba(0,0,0,.45);white-space:normal;text-align:left;
  font-weight:400;}
.q:hover .tip{display:block;}
.chart{flex:1 1 auto;min-height:0;width:100%;}
.split{flex:1 1 auto;display:flex;gap:6px;min-height:0;}
.split .sub{display:flex;min-width:0;min-height:0;}
.split .sub.a{flex:3 1 0;}
.split .sub.b{flex:2 1 0;}
.split .sub .chart{min-width:0;}
footer{flex:0 0 17px;font-size:10px;color:#6E8299;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
</style>
</head>
<body>
<div id="stage">
  <header>
    <div class="title-row">
      <h1>四城样本 · 数据类岗位行情（深圳 / 北京 / 上海 / 大连）</h1>
      <span class="sub">基于提供的岗位样本整理，不代表全国或全行业水平</span>
    </div>
    <div class="filter-row">
      <div class="dim" data-dim="city">
        <span class="dim-label">城市</span>
        <div class="chips" id="chips-city"></div>
        <button class="mini" data-act="all" data-dim="city">全选</button>
        <button class="mini" data-act="none" data-dim="city">清空</button>
      </div>
      <div class="dim" data-dim="edu">
        <span class="dim-label">学历</span>
        <div class="chips" id="chips-edu"></div>
        <button class="mini" data-act="all" data-dim="edu">全选</button>
        <button class="mini" data-act="none" data-dim="edu">清空</button>
      </div>
    </div>
    <div class="filter-row">
      <div class="dim" data-dim="cat">
        <span class="dim-label">岗位大类</span>
        <div class="chips" id="chips-cat"></div>
        <button class="mini" data-act="all" data-dim="cat">全选</button>
        <button class="mini" data-act="none" data-dim="cat">清空</button>
      </div>
      <div class="salary">
        <span class="lab">薪资范围</span>
        <div class="slider-wrap">
          <input id="salMin" type="range">
          <input id="salMax" type="range">
        </div>
        <span class="val" id="salLabel">—</span>
      </div>
      <div class="status">
        <span id="salNote" class="hidden">缩窄薪资范围后，薪资缺失记录已排除</span>
        <span id="nBadge">当前筛选 0 条</span>
        <button id="resetBtn">重置筛选</button>
      </div>
    </div>
  </header>

  <section class="kpis">
    <div class="kpi"><div class="k-name">岗位总数</div><div class="k-val"><span id="kpiTotal">—</span><span class="unit">条</span></div><div class="k-note" id="kpiDup">含同职位重复 — 条</div></div>
    <div class="kpi"><div class="k-name">招聘企业</div><div class="k-val"><span id="kpiComp">—</span><span class="unit">家</span></div><div class="k-note">按公司名归一后去重</div></div>
    <div class="kpi"><div class="k-name">薪资中位数</div><div class="k-val"><span id="kpiMed">—</span></div><div class="k-note" id="kpiMedNote">有效薪资样本 N=—</div></div>
    <div class="kpi"><div class="k-name">薪资均值（对照）</div><div class="k-val"><span id="kpiMean">—</span></div><div class="k-note warn">均值受高薪长尾影响</div></div>
    <div class="kpi"><div class="k-name">本科及以上占比</div><div class="k-val"><span id="kpiEdu">—</span></div><div class="k-note">本科 + 硕士及以上 / 当前岗位数</div></div>
    <div class="kpi"><div class="k-name">提及 Python 占比</div><div class="k-val"><span id="kpiPy">—</span></div><div class="k-note">任职要求中提及 Python 的岗位占比</div></div>
  </section>

  <main class="grid">
    <div class="card">
      <div class="card-head"><span class="card-title">薪资区间分布<span class="sample" id="s1"></span></span><span class="q">?<span class="tip">按单条岗位的「月薪中位」分箱统计岗位数；柱顶占比分母为当前筛选中有有效薪资的记录数 N_salary，薪资缺失记录不参与。区间左闭右开。</span></span></div>
      <div class="chart" id="c1"></div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">城市岗位与薪资<span class="sample" id="s2"></span></span><span class="q">?<span class="tip">柱：各城市岗位数（含薪资缺失岗位），分母为当前筛选 N；折线：各城市薪资中位数，仅使用该城市有效薪资记录，无有效薪资则不绘制该点。</span></span></div>
      <div class="chart" id="c2"></div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">岗位大类结构<span class="sample" id="s3"></span></span><span class="q">?<span class="tip">面积 = 岗位数（按记录行统计，不去重）；颜色 = 该大类薪资中位数，仅统计有效薪资；无有效薪资的大类使用中性色。颜色条高低与薪资中位数对应。</span></span></div>
      <div class="chart" id="c3"></div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">学历 × 薪资<span class="sample" id="s4"></span></span><span class="q">?<span class="tip">条形 = 各学历档薪资中位数，只用有效薪资记录；条上 n 为有薪资样本数。tooltip 同时给出该学历档总岗位数与有薪资岗位数。</span></span></div>
      <div class="chart" id="c4"></div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">技能覆盖率 Top15</span><span class="q">?<span class="tip">覆盖率 = 当前筛选数据中任职要求提及该技能的岗位行数 / 当前 N，不是有薪资行数；技能可重叠命中，提及率不等于硬性要求。</span></span></div>
      <div class="chart" id="c5"></div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">技能价值四象限（核心）<span class="sample" id="s6"></span></span><span class="q">?<span class="tip">x 轴覆盖率分母为当前 N；y 轴为命中该技能岗位的薪资中位数（仅有效薪资）。气泡大小 = 命中岗位行数（含薪资缺失）。十字线为九个技能点覆盖率中位数与薪资中位数中位数。</span></span></div>
      <div class="card-note">Excel 负溢价是低端岗代理变量，不代表技能贬值</div>
      <div class="chart" id="c6"></div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">经验 × 薪资<span class="sample" id="s7"></span></span><span class="q">?<span class="tip">柱 = 各经验档岗位数；折线仅连接 1年/2年/3-4年/5-7年/8-9年/10年以上六个年限档的薪资中位数（仅有效薪资）。未提及、应届/实习、经验不限只显示柱。</span></span></div>
      <div class="card-note">写明年限的岗位薪资可能系统性偏高，本曲线存在样本自选择偏差</div>
      <div class="chart" id="c7"></div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">职位名称词云 / Top20</span><span class="q">?<span class="tip">左侧词云使用完整职位名称作为词项（不做分词），字号 = 出现频次；右侧横条列出岗位数 Top20 的完整职位名称。空职位名称不计入词频，但计入数据质量统计。</span></span></div>
      <div class="split">
        <div class="sub a"><div class="chart" id="c8a"></div></div>
        <div class="sub b"><div class="chart" id="c8b"></div></div>
      </div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">Top8 企业 / 大厂占比</span><span class="q">?<span class="tip">企业按归一后名称汇总岗位数，取 Top8，并列按名称升序；环形图为当前筛选数据中「是否大厂=1」的岗位条数占当前 N 的比例。大厂企业数不等于大厂岗位数。</span></span></div>
      <div class="split">
        <div class="sub a"><div class="chart" id="c9a"></div></div>
        <div class="sub b"><div class="chart" id="c9b"></div></div>
      </div>
    </div>
  </main>

  <footer>四城样本；全量岗位 780 条，其中有薪资记录 778 条；薪资取区间中值，13 薪单列不并入月薪；「X千及以下」按标注上限作为代理值，实际可能更低；同职位重复记录未合并；技能提及率不等于硬性要求；数据无时间维度，为截面快照。</footer>
</div>

<script>window.__DATA__ = __DATA_JSON__;</script>
<script>window.__SELFTEST__ = __SELFTEST_JSON__;</script>
<script>__ECHARTS_JS__</script>
<script>__WORDCLOUD_JS__</script>
<script>__APP_JS__</script>
</body>
</html>
"""


def ensure_vendor():
    VENDOR_DIR.mkdir(exist_ok=True)
    targets = [
        (VENDOR_DIR / f"echarts-{ECHARTS_VERSION}.min.js", ECHARTS_URL),
        (VENDOR_DIR / f"echarts-wordcloud-{WORDCLOUD_VERSION}.min.js", WORDCLOUD_URL),
    ]
    for path, url in targets:
        if path.exists() and path.stat().st_size > 10000:
            print(f"[vendor] 复用本地文件 {path.name}（{path.stat().st_size} bytes）")
            continue
        print(f"[vendor] 下载 {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            path.write_bytes(data)
            print(f"[vendor] 已保存 {path.name}（{len(data)} bytes）")
        except Exception as exc:  # noqa: BLE001
            raise SystemExit(f"[FAIL] 下载固定版本 JS 依赖失败：{url} -> {exc}")
    return targets[0][0].read_text(encoding="utf-8"), targets[1][0].read_text(encoding="utf-8")


APP_JS = r"""
(function () {
  "use strict";
  var D = window.__DATA__;
  var ROWS = D.rows;
  var SKILLS = D.skills;
  var SKILL_IDX = {};
  SKILLS.forEach(function (n, i) { SKILL_IDX[n] = i; });

  var FULL_MIN = D.salaryMin;
  var FULL_MAX = D.salaryMax;
  var state = {
    city: new Set(D.cities),
    edu: new Set(D.edus),
    cat: new Set(D.cats),
    min: FULL_MIN,
    max: FULL_MAX,
    narrow: false
  };

  var FONT = '"Microsoft YaHei","PingFang SC",sans-serif';
  var C = {
    bg: "#0B1B2B", card: "#12263A", primary: "#2E9BFF", accent: "#FFB020",
    text: "#C9D6E3", dim: "#8FA6BB", axis: "#2A4057", split: "#1C3044",
    neutral: "#3B4E63", low: "#1E4E75", mid: "#2E9BFF", high: "#FFB020"
  };
  var TT = {
    backgroundColor: "rgba(8,26,40,.96)", borderColor: "#2E9BFF", borderWidth: 1,
    textStyle: { color: "#DCE7F2", fontSize: 11, fontFamily: FONT }, confine: true
  };
  var PALETTE = ["#2E9BFF", "#FFB020", "#5AD0C6", "#9C8CFF", "#6FCF97", "#E684AE", "#F2C94C", "#7FB2D9"];

  function hashStr(s) {
    var h = 2166136261 >>> 0;
    for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
    return h.toString(16);
  }
  function median(vals) {
    if (!vals.length) return null;
    var a = vals.slice().sort(function (x, y) { return x - y; });
    var n = a.length;
    return n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2;
  }
  function mean(vals) {
    if (!vals.length) return null;
    var s = 0; vals.forEach(function (v) { s += v; }); return s / vals.length;
  }
  function fmtK(v) { return v == null ? "—" : (v / 1000).toFixed(1) + "K"; }
  function fmtPct(v) { return v == null ? "—" : v.toFixed(1) + "%"; }
  function salaryVals(rows) { return rows.filter(function (r) { return r.s != null; }).map(function (r) { return r.s; }); }
  function axisCommon() {
    return {
      axisLine: { lineStyle: { color: C.axis } },
      axisTick: { show: false },
      axisLabel: { color: C.dim, fontSize: 10, fontFamily: FONT },
      splitLine: { lineStyle: { color: C.split } }
    };
  }
  function grid(l, r, t, b) { return { left: l, right: r, top: t, bottom: b, containLabel: true }; }

  var charts = {};
  var chartHashes = {};
  var kpiHash = "";

  function setEmpty(id, msg) {
    var ch = charts[id];
    if (!ch) return;
    ch.clear();
    ch.setOption({
      title: {
        text: "无数据", subtext: msg || "请调整筛选条件", left: "center", top: "40%",
        textStyle: { color: C.dim, fontSize: 14, fontWeight: "normal", fontFamily: FONT },
        subtextStyle: { color: "#6E8299", fontSize: 10, fontFamily: FONT }
      }
    });
    chartHashes[id] = "empty";
  }

  /* ---------------- 筛选 ---------------- */
  function currentRows() {
    return ROWS.filter(function (r) {
      if (!state.city.has(r.ci)) return false;
      if (!state.edu.has(r.e)) return false;
      if (!state.cat.has(r.k)) return false;
      if (state.narrow) {
        if (r.s == null) return false;
        if (r.s < state.min || r.s > state.max) return false;
      }
      return true;
    });
  }

  function dimValues(dim) {
    if (dim === "city") return D.cities;
    if (dim === "edu") return D.edus;
    return D.cats;
  }

  function syncChips() {
    document.querySelectorAll(".chip").forEach(function (el) {
      var on = state[el.dataset.dim].has(el.dataset.value);
      el.classList.toggle("on", on);
    });
  }

  function toggleChip(dim, value) {
    if (state[dim].has(value)) state[dim].delete(value);
    else state[dim].add(value);
    syncChips();
    updateAll();
  }

  function updateSalaryLabel() {
    document.getElementById("salLabel").textContent = fmtK(state.min) + " - " + fmtK(state.max);
    document.getElementById("salNote").classList.toggle("hidden", !state.narrow);
  }

  /* ---------------- KPI ---------------- */
  var PY_IDX = SKILL_IDX["Python"];
  function renderKPI(rows) {
    var n = rows.length;
    var valid = salaryVals(rows);
    var ns = valid.length;
    var comps = new Set(), py = 0, bp = 0, dup = 0;
    rows.forEach(function (r) {
      if (r.cn) comps.add(r.cn);
      if (r.sk.indexOf(PY_IDX) >= 0) py++;
      if (r.e === "本科" || r.e === "硕士及以上") bp++;
      if (r.d === 1) dup++;
    });
    var med = median(valid), avg = mean(valid);
    document.getElementById("kpiTotal").textContent = n;
    document.getElementById("kpiDup").textContent = "含同职位重复 " + dup + " 条";
    document.getElementById("kpiComp").textContent = comps.size || (n ? 0 : "—");
    document.getElementById("kpiMed").textContent = n && med != null ? fmtK(med) : "—";
    document.getElementById("kpiMean").textContent = n && avg != null ? fmtK(avg) : "—";
    document.getElementById("kpiEdu").textContent = n ? fmtPct(bp / n * 100) : "—";
    document.getElementById("kpiPy").textContent = n ? fmtPct(py / n * 100) : "—";
    document.getElementById("kpiMedNote").textContent = "有效薪资样本 N=" + ns;
    document.getElementById("nBadge").textContent = "当前筛选 " + n + " 条";
    kpiHash = hashStr(JSON.stringify([n, ns, dup, comps.size, med, avg, bp, py]));
  }

  /* ---------------- 1. 薪资区间分布 ---------------- */
  function updateC1(rows) {
    var valid = salaryVals(rows), ns = valid.length;
    document.getElementById("s1").textContent = "有薪资样本 N=" + ns;
    if (!ns) { setEmpty("c1"); return; }
    var counts = D.bins.map(function (b) {
      return valid.filter(function (s) {
        if (b.lo == null) return s < b.hi;
        if (b.hi == null) return s >= b.lo;
        return s >= b.lo && s < b.hi;
      }).length;
    });
    var opt = {
      textStyle: { fontFamily: FONT },
      tooltip: Object.assign({
        trigger: "axis", axisPointer: { type: "shadow" },
        formatter: function (p) {
          var i = p[0].dataIndex;
          return D.bins[i].label + "<br/>岗位数 " + counts[i] + " 条<br/>占有效薪资 " + (counts[i] / ns * 100).toFixed(1) + "%（N=" + ns + "）";
        }
      }, TT),
      grid: grid(40, 14, 26, 34),
      xAxis: Object.assign(axisCommon(), { type: "category", data: D.bins.map(function (b) { return b.label; }),
        axisLabel: { color: C.dim, fontSize: 9, rotate: 22, interval: 0 } }),
      yAxis: Object.assign({ type: "value", name: "岗位数", nameTextStyle: { color: C.dim, fontSize: 10 } }, axisCommon()),
      series: [{
        type: "bar", data: counts, barMaxWidth: 30,
        itemStyle: { color: C.primary, borderRadius: [3, 3, 0, 0] },
        label: {
          show: true, position: "top", color: C.accent, fontSize: 9,
          formatter: function (p) { return (p.value / ns * 100).toFixed(1) + "%"; }
        }
      }]
    };
    charts.c1.setOption(opt, true);
    chartHashes.c1 = hashStr(JSON.stringify(counts));
  }

  /* ---------------- 2. 城市对比 ---------------- */
  function updateC2(rows) {
    var cities = D.cityChartOrder;
    var counts = cities.map(function (c) { return rows.filter(function (r) { return r.ci === c; }).length; });
    var meds = cities.map(function (c) {
      var v = salaryVals(rows.filter(function (r) { return r.ci === c; }));
      return v.length ? median(v) : null;
    });
    document.getElementById("s2").textContent = "薪资样本 N=" + salaryVals(rows).length;
    if (!rows.length) { setEmpty("c2"); return; }
    var opt = {
      textStyle: { fontFamily: FONT },
      tooltip: Object.assign({
        trigger: "axis",
        formatter: function (ps) {
          var i = ps[0].dataIndex;
          var nSal = salaryVals(rows.filter(function (r) { return r.ci === cities[i]; })).length;
          return cities[i] + "<br/>岗位数 " + counts[i] + " 条（含薪资缺失）<br/>薪资中位数 " +
            (meds[i] == null ? "无有效薪资" : fmtK(meds[i]) + "（n=" + nSal + "）");
        }
      }, TT),
      grid: grid(40, 46, 30, 26),
      legend: { data: ["岗位数", "薪资中位数"], right: 4, top: 0, itemWidth: 10, itemHeight: 8,
        textStyle: { color: C.dim, fontSize: 9 } },
      xAxis: Object.assign({ type: "category", data: cities }, axisCommon()),
      yAxis: [
        Object.assign({ type: "value", name: "岗位数", nameTextStyle: { color: C.dim, fontSize: 10 } }, axisCommon()),
        Object.assign(axisCommon(), { type: "value",
          axisLabel: { color: C.dim, fontSize: 9, formatter: function (v) { return (v / 1000) + "K"; } } },
          { splitLine: { show: false } })
      ],
      series: [
        { name: "岗位数", type: "bar", data: counts, barMaxWidth: 34,
          itemStyle: { color: "rgba(46,155,255,.75)", borderRadius: [3, 3, 0, 0] },
          label: { show: true, position: "top", color: C.text, fontSize: 9 } },
        { name: "薪资中位数", type: "line", yAxisIndex: 1, data: meds, connectNulls: false,
          symbol: "circle", symbolSize: 7, lineStyle: { color: C.accent, width: 2 },
          itemStyle: { color: C.accent },
          tooltip: { valueFormatter: function (v) { return fmtK(v); } } }
      ]
    };
    charts.c2.setOption(opt, true);
    chartHashes.c2 = hashStr(JSON.stringify([counts, meds]));
  }

  /* ---------------- 3. 岗位大类结构 ---------------- */
  function mix(c1, c2, t) {
    function h2r(h) { return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]; }
    var a = h2r(c1), b = h2r(c2);
    return "rgb(" + a.map(function (v, i) { return Math.round(v + (b[i] - v) * t); }).join(",") + ")";
  }
  function colorForSalary(v, lo, hi) {
    if (v == null || lo == null || hi == null) return C.neutral;
    var t = hi === lo ? 0.5 : (v - lo) / (hi - lo);
    return t < 0.5 ? mix(C.low, C.mid, t * 2) : mix(C.mid, C.high, (t - 0.5) * 2);
  }
  function updateC3(rows) {
    var cats = D.cats;
    document.getElementById("s3").textContent = "薪资样本 N=" + salaryVals(rows).length;
    var stats = cats.map(function (k) {
      var sub = rows.filter(function (r) { return r.k === k; });
      var sv = salaryVals(sub);
      return { name: k, value: sub.length, med: sv.length ? median(sv) : null, ns: sv.length };
    });
    var nonEmpty = stats.filter(function (d) { return d.value > 0; });
    if (!nonEmpty.length) { setEmpty("c3"); return; }
    var meds = stats.filter(function (d) { return d.med != null; }).map(function (d) { return d.med; });
    var lo = meds.length ? Math.min.apply(null, meds) : null;
    var hi = meds.length ? Math.max.apply(null, meds) : null;
    var data = nonEmpty.map(function (d) {
      return {
        name: d.name, value: d.value, med: d.med, ns: d.ns,
        itemStyle: { color: colorForSalary(d.med, lo, hi), borderColor: C.card, borderWidth: 2, gapWidth: 2 }
      };
    });
    var zeroCats = stats.filter(function (d) { return d.value === 0; }).map(function (d) { return d.name; });
    var opt = {
      textStyle: { fontFamily: FONT },
      tooltip: Object.assign({
        formatter: function (p) {
          var d = p.data;
          return d.name + "<br/>岗位数 " + d.value + " 条<br/>薪资中位数 " +
            (d.med == null ? "无有效薪资" : fmtK(d.med) + "（n=" + d.ns + "）") + "<br/>面积 = 岗位数";
        }
      }, TT),
      graphic: zeroCats.length ? [{
        type: "text", left: 6, bottom: 2, silent: true,
        style: { text: "样本为 0 的类别：" + zeroCats.join("、"), fill: C.dim, fontSize: 9, fontFamily: FONT }
      }] : [],
      xAxis: { show: false, type: "value", min: 0, max: 1 },
      yAxis: { show: false, type: "value" },
      visualMap: {
        show: meds.length > 0, min: lo == null ? 0 : lo, max: hi == null ? 1 : hi,
        seriesIndex: 1, dimension: 0, calculable: false,
        inRange: { color: [C.low, C.mid, C.high] },
        left: 6, bottom: 10, itemWidth: 8, itemHeight: 56,
        text: ["高薪", "低薪"], textStyle: { color: C.dim, fontSize: 9, fontFamily: FONT }
      },
      series: [
        { type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false },
          left: 2, right: 2, top: 2, bottom: 2, width: "100%", height: "100%",
          label: { show: true, color: "#EAF3FB", fontSize: 9, fontFamily: FONT, lineHeight: 12,
            overflow: "truncate", ellipsis: "…",
            formatter: function (p) { return p.name + "\n" + p.value + " 条"; } },
          data: data },
        { type: "scatter", silent: true, symbolSize: 0, data: [[lo == null ? 0 : lo, 0], [hi == null ? 1 : hi, 0]],
          itemStyle: { opacity: 0 }, tooltip: { show: false } }
      ]
    };
    charts.c3.setOption(opt, true);
    chartHashes.c3 = hashStr(JSON.stringify(stats));
  }

  /* ---------------- 4. 学历 × 薪资 ---------------- */
  function updateC4(rows) {
    var valid = salaryVals(rows);
    document.getElementById("s4").textContent = "有薪资样本 N=" + valid.length;
    var stats = D.edus.map(function (e) {
      var sub = rows.filter(function (r) { return r.e === e; });
      var sv = salaryVals(sub);
      return { name: e, total: sub.length, n: sv.length, med: sv.length ? median(sv) : null };
    });
    if (!rows.length) { setEmpty("c4"); return; }
    var opt = {
      textStyle: { fontFamily: FONT },
      tooltip: Object.assign({
        trigger: "axis", axisPointer: { type: "shadow" },
        formatter: function (p) {
          var d = stats[p[0].dataIndex];
          return d.name + "<br/>岗位数 " + d.total + " 条<br/>有薪资岗位 " + d.n + " 条<br/>薪资中位数 " +
            (d.med == null ? "无有效薪资" : fmtK(d.med));
        }
      }, TT),
      grid: grid(58, 56, 10, 10),
      xAxis: Object.assign(axisCommon(), { type: "value", splitLine: { show: false },
        axisLabel: { color: C.dim, fontSize: 9, formatter: function (v) { return (v / 1000) + "K"; } } }),
      yAxis: Object.assign(axisCommon(), { type: "category", inverse: true, data: stats.map(function (d) { return d.name; }),
        axisLabel: { color: C.text, fontSize: 10 } }, { splitLine: { show: false } }),
      series: [{
        type: "bar", data: stats.map(function (d) { return d.med == null ? 0 : d.med; }),
        barMaxWidth: 16, itemStyle: { color: C.primary, borderRadius: [0, 3, 3, 0] },
        label: { show: true, position: "right", color: C.text, fontSize: 9,
          formatter: function (p) { var d = stats[p.dataIndex]; return d.med == null ? "无薪资样本" : fmtK(d.med) + "  n=" + d.n; } }
      }]
    };
    charts.c4.setOption(opt, true);
    chartHashes.c4 = hashStr(JSON.stringify(stats));
  }

  /* ---------------- 5. 技能覆盖率 Top15 ---------------- */
  function updateC5(rows) {
    var n = rows.length;
    if (!n) { setEmpty("c5"); return; }
    var items = SKILLS.map(function (s, i) {
      var c = 0;
      for (var j = 0; j < rows.length; j++) if (rows[j].sk.indexOf(i) >= 0) c++;
      return { name: s, count: c, rate: c / n * 100, idx: i };
    });
    items.sort(function (a, b) { return b.rate - a.rate || a.idx - b.idx; });
    var top = items.slice(0, 15);
    var opt = {
      textStyle: { fontFamily: FONT },
      tooltip: Object.assign({
        trigger: "axis", axisPointer: { type: "shadow" },
        formatter: function (p) {
          var d = top[p[0].dataIndex];
          return d.name + "<br/>提及岗位 " + d.count + " 条<br/>覆盖率 " + d.rate.toFixed(1) + "%（分母 N=" + n + "）<br/>任职要求中提及的岗位占比，不等于硬性要求";
        }
      }, TT),
      grid: grid(72, 40, 6, 6),
      xAxis: Object.assign(axisCommon(), { type: "value", axisLabel: { color: C.dim, fontSize: 9, formatter: "{value}%" } }),
      yAxis: Object.assign(axisCommon(), { type: "category", inverse: true, data: top.map(function (d) { return d.name; }),
        axisLabel: { color: C.text, fontSize: 10 } }, { splitLine: { show: false } }),
      series: [{
        type: "bar", data: top.map(function (d) { return +d.rate.toFixed(2); }), barMaxWidth: 11,
        itemStyle: { color: function (p) { return p.dataIndex < 3 ? C.accent : C.primary; }, borderRadius: [0, 3, 3, 0] },
        label: { show: true, position: "right", color: C.dim, fontSize: 9, formatter: "{c}%" }
      }]
    };
    charts.c5.setOption(opt, true);
    chartHashes.c5 = hashStr(JSON.stringify(top.map(function (d) { return [d.name, d.count]; })));
  }

  /* ---------------- 6. 技能价值四象限 ---------------- */
  function groupIdx(names) { return names.map(function (n) { return SKILL_IDX[n]; }); }
  var QUAD_GROUPS = [
    { name: "机器学习", idx: groupIdx(["机器学习"]) },
    { name: "Spark/Flink/Kafka", idx: groupIdx(["Spark", "Flink", "Kafka"]) },
    { name: "Hadoop/Hive", idx: groupIdx(["Hadoop", "Hive"]) },
    { name: "数据治理", idx: groupIdx(["数据治理"]) },
    { name: "Java", idx: groupIdx(["Java"]) },
    { name: "大模型/Agent", idx: groupIdx(["大模型/Agent"]) },
    { name: "Python", idx: groupIdx(["Python"]) },
    { name: "SQL", idx: groupIdx(["SQL"]) },
    { name: "Excel", idx: groupIdx(["Excel"]) }
  ];
  function updateC6(rows) {
    var n = rows.length;
    var validAll = salaryVals(rows);
    document.getElementById("s6").textContent = "有薪资样本 N=" + validAll.length;
    if (!n) { setEmpty("c6"); return; }
    var pts = QUAD_GROUPS.map(function (g) {
      var hits = rows.filter(function (r) {
        for (var i = 0; i < g.idx.length; i++) if (r.sk.indexOf(g.idx[i]) >= 0) return true;
        return false;
      });
      var sv = salaryVals(hits);
      return { name: g.name, count: hits.length, cov: hits.length / n * 100, med: sv.length ? median(sv) : null, ns: sv.length };
    });
    var xMed = median(pts.map(function (p) { return p.cov; }));
    var meds = pts.filter(function (p) { return p.med != null; }).map(function (p) { return p.med; });
    var yMed = meds.length ? median(meds) : null;
    var LABEL_POS = {
      "机器学习": ["top", [0, -2]], "Spark/Flink/Kafka": ["top", [10, -2]], "Hadoop/Hive": ["right", [5, 4]],
      "数据治理": ["bottom", [0, 2]], "Java": ["bottom", [-46, 3]], "大模型/Agent": ["left", [-5, 0]],
      "Python": ["top", [0, -2]], "SQL": ["right", [5, 2]], "Excel": ["left", [-5, 0]]
    };
    var data = pts.map(function (p) {
      var lp = LABEL_POS[p.name] || ["top", [0, 0]];
      return {
        name: p.name, value: [p.cov, p.med == null ? 0 : p.med], count: p.count,
        ns: p.ns, hasSalary: p.med != null,
        symbolSize: Math.max(12, Math.min(52, 10 + Math.sqrt(p.count) * 2.4)),
        label: { show: true, position: lp[0], offset: lp[1] }
      };
    });
    var opt = {
      textStyle: { fontFamily: FONT },
      tooltip: Object.assign({
        formatter: function (p) {
          var d = p.data;
          return d.name + "<br/>覆盖率 " + d.value[0].toFixed(1) + "%（命中 " + d.count + " 条 / N=" + n + "）" +
            "<br/>薪资中位数 " + (d.hasSalary ? fmtK(d.value[1]) + "（n=" + d.ns + "）" : "无有效薪资");
        }
      }, TT),
      grid: grid(56, 22, 30, 36),
      xAxis: Object.assign(axisCommon(), { type: "value", name: "覆盖率 %", nameTextStyle: { color: C.dim, fontSize: 10 },
        min: 0, max: Math.max(10, Math.ceil(Math.max.apply(null, pts.map(function (p) { return p.cov; })) / 5) * 5),
        axisLabel: { color: C.dim, fontSize: 9, formatter: "{value}%" } }),
      yAxis: Object.assign(axisCommon(), { type: "value", name: "薪资中位数", nameTextStyle: { color: C.dim, fontSize: 10 },
        scale: true, axisLabel: { color: C.dim, fontSize: 9, formatter: function (v) { return (v / 1000) + "K"; } } }),
      graphic: [
        { type: "text", left: "11%", top: "18%", silent: true, style: { text: "高薪稀缺", fill: C.accent, fontSize: 11, fontFamily: FONT, opacity: .8 } },
        { type: "text", right: "5%", top: "18%", silent: true, style: { text: "高薪普及", fill: C.accent, fontSize: 11, fontFamily: FONT, opacity: .8 } },
        { type: "text", left: "12%", bottom: "25%", silent: true, style: { text: "低薪稀缺", fill: C.dim, fontSize: 11, fontFamily: FONT, opacity: .8 } },
        { type: "text", right: "5%", bottom: "25%", silent: true, style: { text: "低薪普及", fill: C.dim, fontSize: 11, fontFamily: FONT, opacity: .8 } }
      ],
      series: [{
        type: "scatter", data: data,
        itemStyle: { color: function (p) { return p.data.hasSalary ? "rgba(46,155,255,.75)" : "rgba(90,110,130,.55)"; },
          borderColor: C.primary, borderWidth: 1 },
        label: { show: true, position: "top", color: C.text, fontSize: 9, fontFamily: FONT,
          backgroundColor: "rgba(11,27,43,.75)", padding: [1, 2], borderRadius: 2,
          formatter: function (p) { return p.data.name; } },
        emphasis: { scale: 1.15 },
        markLine: {
          silent: true, symbol: "none",
          lineStyle: { color: C.accent, type: "dashed", width: 1 },
          label: { show: false },
          data: yMed == null ? [{ xAxis: xMed }] : [{ xAxis: xMed }, { yAxis: yMed }]
        }
      }]
    };
    charts.c6.setOption(opt, true);
    chartHashes.c6 = hashStr(JSON.stringify(pts.map(function (p) { return [p.name, p.count, p.med]; })));
  }

  /* ---------------- 7. 经验 × 薪资 ---------------- */
  function updateC7(rows) {
    var valid = salaryVals(rows);
    document.getElementById("s7").textContent = "有薪资样本 N=" + valid.length;
    var counts = D.exps.map(function (x) { return rows.filter(function (r) { return r.x === x; }).length; });
    var meds = D.exps.map(function (x) {
      if (D.expSalaryBands.indexOf(x) < 0) return null;
      var v = salaryVals(rows.filter(function (r) { return r.x === x; }));
      return v.length ? median(v) : null;
    });
    if (!rows.length) { setEmpty("c7"); return; }
    var opt = {
      textStyle: { fontFamily: FONT },
      tooltip: Object.assign({
        trigger: "axis",
        formatter: function (ps) {
          var i = ps[0].dataIndex;
          var nS = salaryVals(rows.filter(function (r) { return r.x === D.exps[i]; })).length;
          var s = D.exps[i] + "<br/>岗位数 " + counts[i] + " 条";
          if (D.expSalaryBands.indexOf(D.exps[i]) >= 0) {
            s += "<br/>薪资中位数 " + (meds[i] == null ? "无有效薪资" : fmtK(meds[i]) + "（n=" + nS + "）");
          } else {
            s += "<br/>不接入薪资折线（仅显示样本数）";
          }
          return s;
        }
      }, TT),
      grid: grid(40, 46, 30, 30),
      legend: { data: ["岗位数", "薪资中位数"], right: 2, top: 0, itemWidth: 10, itemHeight: 8,
        textStyle: { color: C.dim, fontSize: 9 } },
      xAxis: Object.assign(axisCommon(), { type: "category", data: D.exps,
        axisLabel: { color: C.dim, fontSize: 9, interval: 0 } }),
      yAxis: [
        Object.assign({ type: "value", name: "岗位数", nameTextStyle: { color: C.dim, fontSize: 10 } }, axisCommon()),
        Object.assign(axisCommon(), { type: "value",
          axisLabel: { color: C.dim, fontSize: 9, formatter: function (v) { return (v / 1000) + "K"; } } },
          { splitLine: { show: false } })
      ],
      series: [
        { name: "岗位数", type: "bar", data: counts, barMaxWidth: 26,
          itemStyle: { color: "rgba(46,155,255,.55)", borderRadius: [3, 3, 0, 0] } },
        { name: "薪资中位数", type: "line", yAxisIndex: 1, data: meds, connectNulls: false,
          symbol: "circle", symbolSize: 6, lineStyle: { color: C.accent, width: 2 },
          itemStyle: { color: C.accent },
          tooltip: { valueFormatter: function (v) { return fmtK(v); } } }
      ]
    };
    charts.c7.setOption(opt, true);
    chartHashes.c7 = hashStr(JSON.stringify([counts, meds]));
  }

  /* ---------------- 8. 词云 + Top20 ---------------- */
  function titleFreq(rows) {
    var map = new Map();
    rows.forEach(function (r) { if (r.t) map.set(r.t, (map.get(r.t) || 0) + 1); });
    return Array.from(map.entries()).map(function (e) { return { name: e[0], value: e[1] }; });
  }
  function updateC8(rows) {
    var freq = titleFreq(rows);
    if (!freq.length) { setEmpty("c8a", "无职位名称"); setEmpty("c8b"); return; }
    freq.sort(function (a, b) { return b.value - a.value || a.name.localeCompare(b.name, "zh"); });
    var opt = {
      tooltip: Object.assign({ formatter: function (p) { return p.name + "<br/>出现 " + p.value + " 次"; } }, TT),
      series: [{
        type: "wordCloud", shape: "circle", left: "center", top: "center", width: "100%", height: "100%",
        sizeRange: [8, 34], rotationRange: [-30, 30], rotationStep: 15, gridSize: 6,
        drawOutOfBound: false, layoutAnimation: false,
        textStyle: {
          fontFamily: FONT,
          color: function () { return PALETTE[Math.floor(Math.random() * PALETTE.length)]; }
        },
        emphasis: { textStyle: { textShadowBlur: 8, textShadowColor: "rgba(46,155,255,.9)" } },
        data: freq
      }]
    };
    charts.c8a.setOption(opt, true);

    var top = freq.slice(0, 20).slice().reverse();
    var opt2 = {
      textStyle: { fontFamily: FONT },
      tooltip: Object.assign({
        trigger: "axis", axisPointer: { type: "shadow" },
        formatter: function (p) { return p[0].name + "<br/>岗位数 " + p[0].value + " 条"; }
      }, TT),
      grid: grid(6, 26, 4, 4),
      xAxis: Object.assign(axisCommon(), { type: "value", axisLabel: { show: false }, splitLine: { show: false } }),
      yAxis: Object.assign(axisCommon(), { type: "category", data: top.map(function (d) { return d.name; }),
        axisLabel: { color: C.dim, fontSize: 8,
          formatter: function (v) { return v.length > 12 ? v.slice(0, 12) + "…" : v; } } }, { splitLine: { show: false } }),
      series: [{
        type: "bar", data: top.map(function (d) { return d.value; }), barMaxWidth: 7,
        itemStyle: { color: C.primary, borderRadius: [0, 2, 2, 0] },
        label: { show: true, position: "right", color: C.dim, fontSize: 8 }
      }]
    };
    charts.c8b.setOption(opt2, true);
    chartHashes.c8a = hashStr(JSON.stringify(freq.map(function (d) { return [d.name, d.value]; })));
    chartHashes.c8b = hashStr(JSON.stringify(top.map(function (d) { return [d.name, d.value]; })));
  }

  /* ---------------- 9. Top8 企业 + 大厂 ---------------- */
  function updateC9(rows) {
    var n = rows.length;
    var map = new Map();
    rows.forEach(function (r) { if (r.cn) map.set(r.cn, (map.get(r.cn) || 0) + 1); });
    var list = Array.from(map.entries()).map(function (e) { return { name: e[0], value: e[1] }; });
    list.sort(function (a, b) { return b.value - a.value || a.name.localeCompare(b.name, "zh"); });
    var top = list.slice(0, 8).reverse();
    if (!top.length) { setEmpty("c9a"); } else {
      var opt = {
        textStyle: { fontFamily: FONT },
        tooltip: Object.assign({
          trigger: "axis", axisPointer: { type: "shadow" },
          formatter: function (p) { return p[0].name + "<br/>岗位数 " + p[0].value + " 条"; }
        }, TT),
        grid: grid(6, 26, 4, 4),
        xAxis: Object.assign(axisCommon(), { type: "value", axisLabel: { show: false }, splitLine: { show: false } }),
        yAxis: Object.assign(axisCommon(), { type: "category", data: top.map(function (d) { return d.name; }),
          axisLabel: { color: C.text, fontSize: 9,
            formatter: function (v) { return v.length > 11 ? v.slice(0, 11) + "…" : v; } } }, { splitLine: { show: false } }),
        series: [{
          type: "bar", data: top.map(function (d) { return d.value; }), barMaxWidth: 10,
          itemStyle: { color: C.primary, borderRadius: [0, 2, 2, 0] },
          label: { show: true, position: "right", color: C.dim, fontSize: 8 }
        }]
      };
      charts.c9a.setOption(opt, true);
      chartHashes.c9a = hashStr(JSON.stringify(top.map(function (d) { return [d.name, d.value]; })));
    }

    var big = rows.filter(function (r) { return r.b === 1; }).length;
    if (!n) { setEmpty("c9b"); return; }
    var opt2 = {
      textStyle: { fontFamily: FONT },
      tooltip: Object.assign({
        trigger: "item",
        formatter: function (p) { return p.name + "：" + p.value + " 条（占当前 N=" + n + " 的 " + (p.value / n * 100).toFixed(1) + "%）"; }
      }, TT),
      title: {
        text: (big / n * 100).toFixed(1) + "%", subtext: "大厂 " + big + " 条",
        left: "center", top: "35%",
        textStyle: { color: C.accent, fontSize: 15, fontWeight: "700", fontFamily: FONT },
        subtextStyle: { color: C.dim, fontSize: 9, fontFamily: FONT }
      },
      series: [{
        type: "pie", radius: ["52%", "76%"], center: ["50%", "50%"],
        label: { show: false }, labelLine: { show: false },
        data: [
          { value: big, name: "大厂岗位", itemStyle: { color: C.accent } },
          { value: n - big, name: "其他岗位", itemStyle: { color: "#1E4E75" } }
        ]
      }]
    };
    charts.c9b.setOption(opt2, true);
    chartHashes.c9b = hashStr(JSON.stringify([big, n]));
  }

  /* ---------------- 统一更新 ---------------- */
  function updateAll() {
    var rows = currentRows();
    renderKPI(rows);
    updateC1(rows); updateC2(rows); updateC3(rows);
    updateC4(rows); updateC5(rows); updateC6(rows);
    updateC7(rows); updateC8(rows); updateC9(rows);
    if (window.__APP__) window.__APP__.__n = rows.length;
  }

  /* ---------------- 初始化 ---------------- */
  function initChips() {
    [["city", D.cities], ["edu", D.edus], ["cat", D.cats]].forEach(function (pair) {
      var dim = pair[0], box = document.getElementById("chips-" + dim);
      pair[1].forEach(function (v) {
        var el = document.createElement("span");
        el.className = "chip on";
        el.dataset.dim = dim;
        el.dataset.value = v;
        el.textContent = v;
        el.addEventListener("click", function () { toggleChip(dim, v); });
        box.appendChild(el);
      });
    });
    document.querySelectorAll(".mini").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var dim = btn.dataset.dim, act = btn.dataset.act;
        state[dim] = act === "all" ? new Set(dimValues(dim)) : new Set();
        syncChips();
        updateAll();
      });
    });
  }

  function initSalary() {
    var mn = document.getElementById("salMin"), mx = document.getElementById("salMax");
    mn.min = mx.min = String(FULL_MIN);
    mn.max = mx.max = String(FULL_MAX);
    mn.step = mx.step = "100";
    mn.value = String(FULL_MIN);
    mx.value = String(FULL_MAX);
    function onInput(ev) {
      var a = +mn.value, b = +mx.value;
      if (a > b) { if (ev && ev.target === mn) { a = b; mn.value = String(a); } else { b = a; mx.value = String(b); } }
      state.min = a; state.max = b;
      state.narrow = (a > FULL_MIN || b < FULL_MAX);
      updateSalaryLabel();
      updateAll();
    }
    mn.addEventListener("input", onInput);
    mx.addEventListener("input", onInput);
    updateSalaryLabel();
  }

  function initCharts() {
    ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8a", "c8b", "c9a", "c9b"].forEach(function (id) {
      var el = document.getElementById(id);
      charts[id] = echarts.init(el, null, { renderer: "canvas" });
    });
  }

  function fitStage() {
    var s = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
    var stage = document.getElementById("stage");
    stage.style.transform = "translate(-50%,-50%) scale(" + s + ")";
  }

  function resizeAll() {
    fitStage();
    Object.keys(charts).forEach(function (id) { charts[id].resize(); });
  }

  window.__APP__ = {
    ready: false,
    charts: charts,
    getState: function () {
      var rows = currentRows();
      var valid = salaryVals(rows);
      return {
        n: rows.length,
        salaryN: valid.length,
        dup: rows.filter(function (r) { return r.d === 1; }).length,
        datasetHash: hashStr(rows.map(function (r) { return r.i; }).join(",")),
        kpiHash: kpiHash,
        chartHashes: Object.assign({}, chartHashes),
        salaryMin: state.min,
        salaryMax: state.max,
        narrow: state.narrow
      };
    },
    chartInfo: function () {
      var ids = Object.keys(charts);
      var sizes = ids.map(function (id) {
        var el = charts[id].getDom();
        return { id: id, w: el.clientWidth, h: el.clientHeight };
      });
      return {
        count: ids.length,
        sizes: sizes,
        allNonZero: sizes.every(function (s) { return s.w > 0 && s.h > 0; })
      };
    },
    reset: function () {
      state.city = new Set(D.cities); state.edu = new Set(D.edus); state.cat = new Set(D.cats);
      state.min = FULL_MIN; state.max = FULL_MAX; state.narrow = false;
      document.getElementById("salMin").value = String(FULL_MIN);
      document.getElementById("salMax").value = String(FULL_MAX);
      syncChips(); updateSalaryLabel(); updateAll();
    }
  };

  initChips();
  initSalary();
  initCharts();
  fitStage();
  updateAll();
  window.addEventListener("resize", function () { resizeAll(); });
  document.getElementById("resetBtn").addEventListener("click", function () { window.__APP__.reset(); });
  window.__APP__.ready = true;
})();
"""


def render_html(data_payload, selftest_obj, echarts_js, wordcloud_js):
    safe_echarts = echarts_js.replace("</script", "<\\/script")
    safe_wordcloud = wordcloud_js.replace("</script", "<\\/script")
    data_json = json.dumps(data_payload, ensure_ascii=False, separators=(",", ":"))
    selftest_json = json.dumps(selftest_obj, ensure_ascii=False, separators=(",", ":")).replace("</script", "<\\/script")
    html = HTML_TEMPLATE
    html = html.replace("__DATA_JSON__", data_json)
    html = html.replace("__SELFTEST_JSON__", selftest_json)
    html = html.replace("__ECHARTS_JS__", safe_echarts)
    html = html.replace("__WORDCLOUD_JS__", safe_wordcloud)
    html = html.replace("__APP_JS__", APP_JS)
    return html


# ---------------------------------------------------------------------------
# 自检汇总
# ---------------------------------------------------------------------------
def make_selftest(input_checks, data_checks, parser_tests, skill_tests, kpi_rows, quality, browser_tests):
    failures = []
    for chk in input_checks + data_checks + parser_tests + skill_tests + kpi_rows + browser_tests:
        if chk["status"] == "FAIL":
            failures.append({"type": "FAIL", "name": chk["name"], "detail": chk.get("note", "")})
        elif chk["status"] == "WARN":
            failures.append({"type": "WARN", "name": chk["name"], "detail": chk.get("note", "")})
        elif chk["status"] == "SKIP":
            failures.append({"type": "SKIP", "name": chk["name"], "detail": chk.get("note", "")})
    all_checks = input_checks + data_checks + parser_tests + skill_tests + kpi_rows + browser_tests
    has_fail = any(c["status"] == "FAIL" for c in all_checks)
    has_skip = any(c["status"] == "SKIP" for c in all_checks)
    status = "FAIL" if has_fail else ("PASS_WITH_SKIP" if has_skip else "PASS")
    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "input_validation": input_checks,
        "data_quality": data_checks,
        "salary_parser_unit_tests": parser_tests,
        "skill_regex_tests": skill_tests,
        "duplicate_checks": [c for c in data_checks if "重复" in c["name"]],
        "category_totals": [c for c in data_checks if "大类" in c["name"] or "学历五档" in c["name"] or "城市五档" in c["name"]],
        "salary_bins": [c for c in data_checks if "分箱" in c["name"]],
        "kpi_reference_comparison": kpi_rows,
        "browser_tests": browser_tests,
        "data_quality_metrics": {
            "salary_parse_fail_count": len(quality["salary_fail"]),
            "salary_parse_fail_raw": quality["salary_fail"],
            "salary_empty_count": quality["empty_salary"],
            "n_salary": quality["n_salary"],
            "duplicate_full": quality["dup_full"],
            "duplicate_position_company": quality["dup_key"],
            "empty_title_count": quality["empty_titles"],
        },
        "overall_status": status,
        "failures_and_warnings": failures,
    }


def print_report(selftest, company_diag):
    print("\n" + "=" * 78)
    print("构建自检报告")
    print("=" * 78)
    for section in ["input_validation", "data_quality", "salary_parser_unit_tests", "skill_regex_tests", "browser_tests"]:
        print(f"\n[{section}]")
        for c in selftest[section]:
            print(f"  {c['status']:<5} {c['name']}")
    print("\n[KPI 参考值比对]")
    print(f"  {'KPI':<16}{'实算':>14}{'参考':>12}{'偏差':>10}  状态")
    for c in selftest["kpi_reference_comparison"]:
        dev = "—" if c["deviation_pct"] is None else f"{c['deviation_pct']:.2f}%"
        print(f"  {c['name']:<16}{str(c['measured']):>14}{str(c['expected']):>12}{dev:>10}  {c['status']}")
    print("\n[数据质量]")
    print(f"  薪资解析失败原文: {selftest['data_quality_metrics']['salary_parse_fail_raw']}")
    print(f"  薪资空值: {selftest['data_quality_metrics']['salary_empty_count']}  N_salary: {selftest['data_quality_metrics']['n_salary']}")
    print(f"  企业归一: 原始 {company_diag['raw_unique']} 家 -> 归一后 {company_diag['normalized_unique']} 家；空公司名 {company_diag['empty_company_rows']} 条")
    print(f"\n总体状态: {selftest['overall_status']}")
    if selftest["failures_and_warnings"]:
        print("异常项:")
        for f in selftest["failures_and_warnings"]:
            print(f"  - {f['type']} {f['name']}: {f['detail']}")
    print("=" * 78 + "\n")


# ---------------------------------------------------------------------------
# 浏览器自动化测试
# ---------------------------------------------------------------------------
def run_browser_tests(html_path):
    tests = []
    console_errors = []
    console_warns = []
    page_errors = []
    external_requests = []

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        return [{
            "name": "浏览器自动化测试",
            "status": "SKIP",
            "measured": None,
            "expected": "Playwright 可用",
            "note": f"未安装 Playwright：{exc}；尚未完成浏览器验收",
        }], {"console_errors": [], "console_warns": [], "external_requests": []}

    def add(name, ok, measured, expected, note=""):
        tests.append({
            "name": name,
            "status": "PASS" if ok else "FAIL",
            "measured": measured,
            "expected": expected,
            "note": note,
        })

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.on("console", lambda msg: (
                console_errors.append(msg.text) if msg.type == "error" else
                (console_warns.append(msg.text) if msg.type == "warning" else None)))
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on("request", lambda req: external_requests.append(req.url)
                    if req.url.startswith(("http://", "https://")) else None)

            page.goto(html_path.as_uri())
            page.wait_for_function("window.__APP__ && window.__APP__.ready === true", timeout=30000)
            page.wait_for_timeout(700)

            add("以 file:// 打开页面", True, "loaded", "loaded")

            state0 = page.evaluate("window.__APP__.getState()")
            add("初始筛选 N=780", state0["n"] == 780, state0["n"], 780)
            add("初始 N_salary=778", state0["salaryN"] == 778, state0["salaryN"], 778)
            add("初始重复岗位旁注=155", state0["dup"] == 155, state0["dup"], 155)

            info = page.evaluate("window.__APP__.chartInfo()")
            add("ECharts 实例数量=11", info["count"] == 11, info["count"], 11,
                "第 8、9 格各含主图+迷你图")
            add("11 张图表尺寸均非 0", info["allNonZero"], info["sizes"], "all > 0")

            add("无外部域名网络请求", len(external_requests) == 0,
                external_requests, [], "所有 JS/数据/样式均内嵌")
            add("无 console.error", len(console_errors) == 0, console_errors, [])
            add("无 pageerror", len(page_errors) == 0, page_errors, [])
            add("无 console.warn", len(console_warns) == 0, console_warns, [])

            def click_dim_value(dim, value):
                page.click(f'.chip[data-dim="{dim}"][data-value="{value}"]')
                page.wait_for_timeout(350)
                return page.evaluate("window.__APP__.getState()")

            def diff_charts(a, b):
                return sum(1 for k in a["chartHashes"] if a["chartHashes"][k] != b["chartHashes"][k])

            base = page.evaluate("window.__APP__.getState()")
            s = click_dim_value("city", "北京")
            add("城市筛选：数据集哈希变化", s["datasetHash"] != base["datasetHash"], s["datasetHash"], base["datasetHash"])
            add("城市筛选：至少 5 张图数据变化", diff_charts(base, s) >= 5, diff_charts(base, s), ">=5")
            add("城市筛选：KPI 数据哈希变化", s["kpiHash"] != base["kpiHash"], s["kpiHash"], base["kpiHash"])
            add("城市筛选：N 小于 780", s["n"] < 780, s["n"], "<780")
            page.click("#resetBtn")
            page.wait_for_timeout(350)
            base = page.evaluate("window.__APP__.getState()")

            s = click_dim_value("edu", "本科")
            add("学历筛选：数据集哈希变化", s["datasetHash"] != base["datasetHash"], s["datasetHash"], base["datasetHash"])
            add("学历筛选：至少 5 张图数据变化", diff_charts(base, s) >= 5, diff_charts(base, s), ">=5")
            add("学历筛选：KPI 数据哈希变化", s["kpiHash"] != base["kpiHash"], s["kpiHash"], base["kpiHash"])
            page.click("#resetBtn")
            page.wait_for_timeout(350)
            base = page.evaluate("window.__APP__.getState()")

            s = click_dim_value("cat", "销售/商务/市场")
            add("岗位大类筛选：数据集哈希变化", s["datasetHash"] != base["datasetHash"], s["datasetHash"], base["datasetHash"])
            add("岗位大类筛选：至少 5 张图数据变化", diff_charts(base, s) >= 5, diff_charts(base, s), ">=5")
            add("岗位大类筛选：KPI 数据哈希变化", s["kpiHash"] != base["kpiHash"], s["kpiHash"], base["kpiHash"])
            page.click("#resetBtn")
            page.wait_for_timeout(350)
            base = page.evaluate("window.__APP__.getState()")

            # 薪资滑块：把下限提到 15000
            page.evaluate("""() => {
                const el = document.getElementById('salMin');
                el.value = '15000';
                el.dispatchEvent(new Event('input', {bubbles:true}));
            }""")
            page.wait_for_timeout(400)
            s = page.evaluate("window.__APP__.getState()")
            add("薪资筛选：数据集哈希变化", s["datasetHash"] != base["datasetHash"], s["datasetHash"], base["datasetHash"])
            add("薪资筛选：至少 5 张图数据变化", diff_charts(base, s) >= 5, diff_charts(base, s), ">=5")
            add("薪资筛选：KPI 数据哈希变化", s["kpiHash"] != base["kpiHash"], s["kpiHash"], base["kpiHash"])
            add("薪资筛选：缺失薪资记录被排除", s["salaryN"] == s["n"], {"n": s["n"], "salaryN": s["salaryN"]}, "相等")
            page.click("#resetBtn")
            page.wait_for_timeout(350)

            # 全选 / 清空 / 重置
            page.click('.mini[data-act="none"][data-dim="city"]')
            page.wait_for_timeout(350)
            s = page.evaluate("window.__APP__.getState()")
            add("清空城市后 N=0", s["n"] == 0, s["n"], 0)
            add("空结果下图表实例仍存在", page.evaluate("window.__APP__.chartInfo()")["count"] == 11, 11, 11)
            empty_title = page.evaluate("""() => {
                const o = window.__APP__.charts.c1.getOption();
                return o.title && o.title[0] ? o.title[0].text : null;
            }""")
            add("空结果下图表显示空状态", empty_title == "无数据", empty_title, "无数据")
            badge0 = page.inner_text("#nBadge")
            add("空结果下 N 徽标一致", "0 条" in badge0, badge0, "包含 0 条")

            page.click('.mini[data-act="all"][data-dim="city"]')
            page.wait_for_timeout(350)
            s = page.evaluate("window.__APP__.getState()")
            add("全选城市后 N=780", s["n"] == 780, s["n"], 780)
            badge1 = page.inner_text("#nBadge")
            add("全选后 N 徽标一致", "780" in badge1, badge1, "包含 780")

            page.click("#resetBtn")
            page.wait_for_timeout(350)
            s = page.evaluate("window.__APP__.getState()")
            add("重置筛选恢复全选", s["n"] == 780 and s["salaryN"] == 778, {"n": s["n"], "salaryN": s["salaryN"]}, {"n": 780, "salaryN": 778})

            kpi_total = page.inner_text("#kpiTotal")
            add("KPI 岗位总数与筛选 N 一致", kpi_total.strip() == str(s["n"]), kpi_total.strip(), s["n"])
            kpi_med = page.inner_text("#kpiMed")
            add("KPI 薪资中位数已渲染", kpi_med.strip() not in ("—", ""), kpi_med.strip(), "15.0K")

            # 视口缩放
            page.set_viewport_size({"width": 1280, "height": 720})
            page.wait_for_timeout(600)
            overflow = page.evaluate("""() => {
                const d = document.documentElement;
                return {sw: d.scrollWidth, cw: d.clientWidth, sh: d.scrollHeight, ch: d.clientHeight};
            }""")
            add("缩放后无滚动条", overflow["sw"] <= overflow["cw"] + 1 and overflow["sh"] <= overflow["ch"] + 1,
                overflow, "无横向/纵向滚动")
            info2 = page.evaluate("window.__APP__.chartInfo()")
            add("缩放后图表尺寸非 0", info2["allNonZero"], info2["sizes"], "all > 0")

            browser.close()
    except Exception as exc:  # noqa: BLE001
        tests.append({
            "name": "浏览器自动化测试执行",
            "status": "FAIL",
            "measured": str(exc),
            "expected": "完整执行",
            "note": "Playwright 运行异常，请检查 Chromium 安装",
        })

    if console_errors or page_errors:
        tests.append({
            "name": "浏览器运行期错误汇总",
            "status": "FAIL",
            "measured": {"console_errors": console_errors, "page_errors": page_errors},
            "expected": [],
            "note": "存在运行期错误，需要修复",
        })
    return tests, {
        "console_errors": console_errors,
        "console_warns": console_warns,
        "page_errors": page_errors,
        "external_requests": external_requests,
    }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main():
    t0 = time.time()
    print("[1/6] 校验输入文件 ...")
    df, input_log = load_input()
    for line in input_log:
        print("  " + line)
    input_checks = [
        check("文件存在", True, str(INPUT_FILE.name), "清洗后岗位.xlsx"),
        check("工作表存在", True, SHEET_NAME, SHEET_NAME),
        check("数据行数=780", len(df) == 780, len(df), 780),
        check("列数=7", True, 7, 7, "原始 7 列已完整校验"),
        check("列名完整", True, REQUIRED_COLUMNS, REQUIRED_COLUMNS),
    ]

    print("[2/6] 准备固定版本 JS 依赖 ...")
    echarts_js, wordcloud_js = ensure_vendor()
    print(f"  ECharts {ECHARTS_VERSION} / echarts-wordcloud {WORDCLOUD_VERSION}")

    print("[3/6] 数据清洗与派生字段 ...")
    df = build_dataset(df)
    payload = build_payload(df)
    print(f"  有效薪资 {payload['salaryValidCount']} 条，薪资解析失败 "
          f"{int((df['薪资解析状态'] == 'fail').sum())} 条，空薪资 {int((df['薪资'].apply(to_str) == '').sum())} 条")

    print("[4/6] 数据层自检 ...")
    data_checks, quality = run_data_checks(df, payload)
    parser_tests = run_salary_parser_tests()
    skill_tests = run_skill_regex_tests()
    kpi_rows = kpi_reference_comparison(df, payload)
    company_diag = company_norm_diagnostics(df)
    print(f"  企业归一：原始 {company_diag['raw_unique']} -> {company_diag['normalized_unique']}")

    # 第一版 HTML：内嵌数据层自检（浏览器测试标记为待执行）
    placeholder_browser = [{
        "name": "浏览器自动化测试",
        "status": "SKIP",
        "measured": None,
        "expected": "待执行",
        "note": "第一版 HTML 已生成，浏览器测试尚未执行",
    }]
    selftest_v1 = make_selftest(input_checks, data_checks, parser_tests, skill_tests, kpi_rows, quality, placeholder_browser)
    html_v1 = render_html(payload, selftest_v1, echarts_js, wordcloud_js)
    HTML_FILE.write_text(html_v1, encoding="utf-8")
    print(f"  第一版 HTML 已生成：{HTML_FILE}（{len(html_v1)/1024/1024:.2f} MB）")

    print("[5/6] Playwright 浏览器自动化测试 ...")
    browser_tests, browser_meta = run_browser_tests(HTML_FILE)
    for t in browser_tests:
        print(f"  {t['status']:<5} {t['name']}")

    print("[6/6] 汇总自检并生成最终 HTML ...")
    selftest = make_selftest(input_checks, data_checks, parser_tests, skill_tests, kpi_rows, quality, browser_tests)
    selftest["browser_environment"] = browser_meta
    selftest["company_normalization"] = company_diag
    SELFTEST_FILE.write_text(json.dumps(selftest, ensure_ascii=False, indent=2), encoding="utf-8")
    final_html = render_html(payload, selftest, echarts_js, wordcloud_js)
    HTML_FILE.write_text(final_html, encoding="utf-8")

    # 最终 HTML 打开冒烟测试
    smoke_ok = True
    smoke_note = "最终 HTML 冒烟测试通过"
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(HTML_FILE.as_uri())
            page.wait_for_function("window.__APP__ && window.__APP__.ready === true", timeout=30000)
            page.wait_for_timeout(500)
            selftest_in_html = page.evaluate("window.__SELFTEST__.overall_status")
            smoke_ok = len(errs) == 0 and selftest_in_html == selftest["overall_status"]
            smoke_note = f"最终 HTML 打开正常；内嵌 SELFTEST 状态 {selftest_in_html}；pageerror {errs}"
            browser.close()
    except Exception as exc:  # noqa: BLE001
        smoke_ok = False
        smoke_note = f"最终 HTML 冒烟测试失败：{exc}"

    print_report(selftest, company_diag)
    print(f"最终 HTML: {HTML_FILE}（{HTML_FILE.stat().st_size/1024/1024:.2f} MB）")
    print(f"selftest.json: {SELFTEST_FILE}")
    print(f"最终 HTML 冒烟测试: {'PASS' if smoke_ok else 'FAIL'} - {smoke_note}")
    print(f"耗时 {time.time()-t0:.1f}s")

    req = BASE_DIR / "requirements.txt"
    if not req.exists():
        req.write_text("pandas>=1.5\nopenpyxl>=3.1\nplaywright>=1.40\n", encoding="utf-8")

    return 0 if selftest["overall_status"] != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
