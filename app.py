import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import datetime

st.set_page_config(page_title="最早SKU周度表现看板", layout="wide")
st.title("最早SKU 周度表现看板")

# ========= 1. 上传 =========
st.header("一、上传数据")

c1, c2 = st.columns(2)
with c1:
    file_acc = st.file_uploader(
        "上传【账户数据】（表1）", type=["xlsx", "xls"], key="acc"
    )
with c2:
    file_dim = st.file_uploader(
        "上传【最早SKU维度表】（表2）", type=["xlsx", "xls"], key="dim"
    )

if not (file_acc and file_dim):
    st.info("请先上传两张表。")
    st.stop()


# ========= 2. 读取 & 匹配 =========
@st.cache_data
def load_data(file_acc, file_dim):
    df1 = pd.read_excel(file_acc)
    df2 = pd.read_excel(file_dim)

    # ---- 表1 列名统一 ----
    df1 = df1.rename(columns={
        "账号名称": "账号名称",
        "客户 ID": "客户ID",
        "产品 ID": "产品ID",
        "周": "周",
        "费用": "费用",
        "转化价值（按转化时间）": "转化价值_按转化时间",
        "点击次数": "点击次数",
        "转化次数（按转化时间）": "转化次数_按转化时间",
    })

    # ---- 表2 列名统一 ----
    df2 = df2.rename(columns={
        "国家": "国家",
        "SKU": "SKU",
        "商城SKU": "商城SKU",
        "本体SKU": "本体SKU",
        "最早SKU": "最早SKU",
        "BU": "BU",
        "三级分类": "三级分类",
        "四级分类": "四级分类",
        "新品年份": "新品年份",
        "库存": "库存",
    })

    # 1）从账号名称提取国家
    def extract_country(name):
        if pd.isna(name):
            return np.nan
        s = str(name)
        if "-" in s:
            return s.split("-")[-1].strip()
        if " " in s:
            return s.split(" ")[-1].strip()
        return s.strip()

    df1["国家_账户"] = df1["账号名称"].apply(extract_country)

    # 2）大小写统一后做匹配：产品ID ↔ 最早SKU
    df1["产品ID_upper"] = df1["产品ID"].astype(str).str.upper()
    df2["最早SKU_upper"] = df2["最早SKU"].astype(str).str.upper()

    dim_cols = ["最早SKU", "最早SKU_upper", "国家", "BU", "四级分类", "新品年份"]
    dim_cols = [c for c in dim_cols if c in df2.columns]
    df2_dim = df2[dim_cols].drop_duplicates(subset=["最早SKU_upper"])

    df = pd.merge(
        df1,
        df2_dim,
        how="left",
        left_on="产品ID_upper",
        right_on="最早SKU_upper",
        suffixes=("", "_dim"),
    )

    # 最终国家：优先账户表，其次维度表
    if "国家" in df.columns:
        df["国家_最终"] = df["国家_账户"].fillna(df["国家"])
    else:
        df["国家_最终"] = df["国家_账户"]

    # 把“周”转成日期（如果失败就保持原样）
    try:
        df["周"] = pd.to_datetime(df["周"])
    except Exception:
        pass

    # 3）算指标
    df["ROAS"] = np.where(
        df["费用"] > 0,
        df["转化价值_按转化时间"] / df["费用"],
        np.nan,
    )
    df["CPC"] = np.where(
        df["点击次数"] > 0,
        df["费用"] / df["点击次数"],
        np.nan,
    )
    df["转化率"] = np.where(
        df["点击次数"] > 0,
        df["转化次数_按转化时间"] / df["点击次数"],
        np.nan,
    )

    return df, df2


df_all, df_dim_raw = load_data(file_acc, file_dim)

st.success("数据已读取并完成匹配（产品ID ↔ 最早SKU，已统一为大写匹配）。")

# ---- 匹配检查 ----
with st.expander("调试：查看前50行匹配结果（确认四级分类/新品年份是否抓到）", expanded=False):
    cols_check = [
        "账号名称", "产品ID", "产品ID_upper",
        "最早SKU", "最早SKU_upper",
        "国家_最终", "四级分类", "新品年份",
        "周", "费用", "转化价值_按转化时间", "ROAS",
    ]
    cols_check = [c for c in cols_check if c in df_all.columns]
    st.dataframe(df_all[cols_check].head(50))

# 必须存在的列
for must_col in ["国家_最终", "四级分类", "新品年份", "周", "最早SKU"]:
    if must_col not in df_all.columns:
        st.error(f"缺少列：{must_col}，请检查原始表。")
        st.stop()

# ========= 3. 筛选条件 =========
st.header("二、筛选条件")

countries = sorted(df_all["国家_最终"].dropna().unique().tolist())
cat4s = sorted(df_all["四级分类"].dropna().unique().tolist())
years = sorted(df_all["新品年份"].dropna().unique().tolist())

c1, c2, c3 = st.columns(3)
with c1:
    sel_country = st.selectbox("选择国家", ["全部"] + countries, index=0)
with c2:
    sel_cat4 = st.selectbox("选择四级分类", ["全部"] + cat4s, index=0)
with c3:
    sel_year = st.selectbox("选择新品年份", ["全部"] + years, index=0)

df_f = df_all.copy()
if sel_country != "全部":
    df_f = df_f[df_f["国家_最终"] == sel_country]
if sel_cat4 != "全部":
    df_f = df_f[df_f["四级分类"] == sel_cat4]
if sel_year != "全部":
    df_f = df_f[df_f["新品年份"] == sel_year]

if df_f.empty:
    st.warning("当前筛选下没有数据，请调整筛选。")
    st.stop()

# ========= 4. 总览指标 =========
st.header("三、总览指标（当前筛选范围）")

total_cost = df_f["费用"].sum()
total_val = df_f["转化价值_按转化时间"].sum()
total_click = df_f["点击次数"].sum()
total_conv = df_f["转化次数_按转化时间"].sum()

roas = total_val / total_cost if total_cost > 0 else np.nan
cpc = total_cost / total_click if total_click > 0 else np.nan
cr = total_conv / total_click if total_click > 0 else np.nan

m1, m2, m3, m4 = st.columns(4)
m1.metric("总费用", f"{total_cost:,.0f}")
m2.metric("总转化价值", f"{total_val:,.0f}")
m3.metric("整体 ROAS", f"{roas:,.2f}" if not np.isnan(roas) else "—")
m4.metric("整体转化率", f"{cr*100:,.2f}%" if not np.isnan(cr) else "—")

# ========= 5. 周度趋势（费用 / 转化价值 / ROAS）=========
st.header("四、周度趋势（按四级分类聚合）")

df_week = (
    df_f.groupby(["周", "四级分类"], as_index=False)
        .agg({
            "费用": "sum",
            "转化价值_按转化时间": "sum"
        })
)
df_week["ROAS"] = np.where(
    df_week["费用"] > 0,
    df_week["转化价值_按转化时间"] / df_week["费用"],
    np.nan,
)

if df_week.empty:
    st.info("当前筛选下没有周度数据。")
else:
    fig = go.Figure()

    for cat in df_week["四级分类"].unique():
        sub = df_week[df_week["四级分类"] == cat]

        fig.add_trace(go.Bar(
            x=sub["周"],
            y=sub["费用"],
            name=f"{cat} - 费用",
            opacity=0.6
        ))
        fig.add_trace(go.Bar(
            x=sub["周"],
            y=sub["转化价值_按转化时间"],
            name=f"{cat} - 转化价值",
            opacity=0.6
        ))

    df_roas_week = (
        df_f.groupby("周", as_index=False)
            .agg({"费用": "sum", "转化价值_按转化时间": "sum"})
    )
    df_roas_week["ROAS"] = np.where(
        df_roas_week["费用"] > 0,
        df_roas_week["转化价值_按转化时间"] / df_roas_week["费用"],
        np.nan,
    )
    df_roas_week["ROAS"] = df_roas_week["ROAS"].round(2)

    fig.add_trace(go.Scatter(
        x=df_roas_week["周"],
        y=df_roas_week["ROAS"],
        mode="lines+markers",
        name="整体 ROAS",
        yaxis="y2",
        line=dict(color="red", width=3)
    ))

    fig.update_layout(
        barmode="group",
        xaxis_title="周",
        yaxis=dict(title="费用 / 转化价值"),
        yaxis2=dict(
            title="ROAS",
            overlaying="y",
            side="right"
        ),
        legend=dict(orientation="h", y=-0.2),
        height=500,
        template="plotly_white",
        title="周度费用 / 转化价值 / ROAS"
    )

    st.plotly_chart(fig, use_container_width=True)

# ========= 6. 最早SKU 维度 =========
st.header("五、最早SKU 维度数据")

sku_list = sorted(df_f["最早SKU"].dropna().unique().tolist())
if not sku_list:
    st.warning("当前筛选下没有任何最早SKU，请先在上面的调试表里确认匹配是否成功。")
    st.stop()

sel_sku = st.selectbox(
    "选择一个最早SKU查看详情（选择“全部”则查看当前筛选范围内所有最早SKU表现）",
    options=["全部"] + sku_list,
    index=0
)

# ========= 列顺序统一设置 =========
detail_cols_order = [
    "产品ID", "最早SKU", "BU", "四级分类", "新品年份",
    "周", "费用", "转化价值_按转化时间", "ROAS",
    "点击次数", "转化次数_按转化时间"
]

agg_cols_order = [
    "最早SKU", "BU", "四级分类", "新品年份",
    "费用", "转化价值_按转化时间", "ROAS",
    "点击次数", "转化次数_按转化时间"
]

# ========== 情况一：选择了具体 SKU ==========
if sel_sku != "全部":
    df_sku = df_f[df_f["最早SKU"] == sel_sku]

    st.subheader("该最早SKU的明细（按周）")

    # 只保留我们想要的列 & 顺序
    cols_show = [c for c in detail_cols_order if c in df_sku.columns]
    df_sku_display = df_sku[cols_show].copy()
    df_sku_display["ROAS"] = df_sku_display["ROAS"].round(2)

    st.dataframe(df_sku_display.sort_values("周"))

    # 周度聚合
    df_sku_w = (
        df_sku.groupby("周", as_index=False)
              .agg({
                  "费用": "sum",
                  "转化价值_按转化时间": "sum"
              })
    )
    df_sku_w["ROAS"] = np.where(
        df_sku_w["费用"] > 0,
        df_sku_w["转化价值_按转化时间"] / df_sku_w["费用"],
        np.nan,
    )
    df_sku_w["ROAS"] = df_sku_w["ROAS"].round(2)

    fig_sku = go.Figure()
    fig_sku.add_trace(go.Bar(
        x=df_sku_w["周"],
        y=df_sku_w["费用"],
        name="费用",
        opacity=0.6
    ))
    fig_sku.add_trace(go.Bar(
        x=df_sku_w["周"],
        y=df_sku_w["转化价值_按转化时间"],
        name="转化价值",
        opacity=0.6
    ))
    fig_sku.add_trace(go.Scatter(
        x=df_sku_w["周"],
        y=df_sku_w["ROAS"],
        mode="lines+markers",
        name="ROAS",
        yaxis="y2",
        line=dict(color="red", width=3)
    ))

    fig_sku.update_layout(
        barmode="group",
        xaxis_title="周",
        yaxis=dict(title="费用 / 转化价值"),
        yaxis2=dict(
            title="ROAS",
            overlaying="y",
            side="right"
        ),
        legend=dict(orientation="h", y=-0.2),
        height=450,
        template="plotly_white",
        title=f"{sel_sku} 周度费用 / 转化价值 / ROAS"
    )

    st.plotly_chart(fig_sku, use_container_width=True)

# ========== 情况二：选择“全部” ==========
else:
    st.subheader("当前筛选范围内所有最早SKU表现（可按列头排序）")

    # —— 日期范围筛选（时间维度）——
    # 只从当前筛选后的 df_f 里取日期
    if not np.issubdtype(df_f["周"].dtype, np.datetime64):
        # 再尝试一次转换
        try:
            df_f["周"] = pd.to_datetime(df_f["周"])
        except Exception:
            pass

    if np.issubdtype(df_f["周"].dtype, np.datetime64):
        min_date = df_f["周"].min().date()
        max_date = df_f["周"].max().date()
    else:
        # 如果还是不是日期，就不做范围过滤
        min_date = None
        max_date = None

    if min_date and max_date:
        date_range = st.date_input(
            "选择时间范围（按“周”字段的日期）",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date
        )

        if isinstance(date_range, tuple) and len(date_range) == 2:
            start_date, end_date = date_range
            mask = (df_f["周"].dt.date >= start_date) & (df_f["周"].dt.date <= end_date)
            df_for_agg = df_f[mask].copy()
        else:
            df_for_agg = df_f.copy()
    else:
        st.info("当前“周”字段不是日期格式，暂时无法使用日期范围筛选，将使用全部数据。")
        df_for_agg = df_f.copy()

    if df_for_agg.empty:
        st.warning("当前国家/分类/年份 + 时间范围 下没有数据。")
    else:
        # 按 最早SKU + 维度 聚合
        df_sku_all = (
            df_for_agg.groupby(["最早SKU", "BU", "四级分类", "新品年份"], as_index=False)
                      .agg({
                          "费用": "sum",
                          "转化价值_按转化时间": "sum",
                          "点击次数": "sum",
                          "转化次数_按转化时间": "sum"
                      })
        )

        df_sku_all["ROAS"] = np.where(
            df_sku_all["费用"] > 0,
            df_sku_all["转化价值_按转化时间"] / df_sku_all["费用"],
            np.nan,
        )
        df_sku_all["ROAS"] = df_sku_all["ROAS"].round(2)

        # 默认按费用降序
        df_sku_all = df_sku_all.sort_values("费用", ascending=False)

        # ROAS 颜色：>5.3 红，<4.5 绿
        def roas_color(val):
            try:
                v = float(val)
            except Exception:
                return ""
            if v < 4.5:
                return "color: green"
            elif v > 5.3:
                return "color: red"
            else:
                return ""

        display_cols = [c for c in agg_cols_order if c in df_sku_all.columns]

        styler = (
            df_sku_all[display_cols]
            .style
            .format({
                "费用": "{:,.2f}",
                "转化价值_按转化时间": "{:,.2f}",
                "ROAS": "{:,.2f}",
            })
            .map(roas_color, subset="ROAS")
        )

        st.dataframe(styler, use_container_width=True)
