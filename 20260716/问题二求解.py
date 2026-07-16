from __future__ import annotations

import json
import math
import shutil
from collections import defaultdict
from pathlib import Path

import gurobipy as gp
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from gurobipy import GRB
from matplotlib import font_manager
from matplotlib.ticker import FuncFormatter
from openpyxl import load_workbook
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output_q2"
FIG = OUT / "figures"
YEARS = list(range(2024, 2031))
SEED = 20260716
N_SCENARIOS = 1000
N_REPRESENTATIVES = 2
ALPHA = 0.90
BASE_RISK_WEIGHT = 0.35
RISK_WEIGHTS = [0.00, 0.20, 0.35, 0.50, 0.70]
EPS = 1e-6


def parse_price(value: object) -> float:
    text = str(value).strip()
    if "-" in text:
        lo, hi = text.split("-", maxsplit=1)
        return (float(lo) + float(hi)) / 2
    return float(text)


def crop_category(crop_type: str, crop_id: int) -> str:
    if crop_id == 41:
        return "羊肚菌"
    if "食用菌" in crop_type:
        return "食用菌"
    if "蔬菜" in crop_type:
        return "蔬菜"
    return "粮食"


def truncated_normal(
    rng: np.random.Generator,
    shape: tuple[int, ...],
    mean: float,
    std: float,
    low: float,
    high: float,
) -> np.ndarray:
    values = rng.normal(mean, std, shape)
    return np.clip(values, low, high)


def load_inputs() -> dict:
    land = pd.read_excel(ROOT / "附件1.xlsx", sheet_name="乡村的现有耕地")
    land = land.iloc[:, :3].copy()
    land.columns = ["地块名称", "地块类型", "地块面积"]
    land = land.dropna(subset=["地块名称"]).reset_index(drop=True)
    land["地块名称"] = land["地块名称"].astype(str).str.strip()
    land["地块类型"] = land["地块类型"].astype(str).str.strip()
    land["地块面积"] = pd.to_numeric(land["地块面积"])

    crop_table = pd.read_excel(ROOT / "附件1.xlsx", sheet_name="乡村种植的农作物")
    crop_table = crop_table.iloc[:, :3].copy()
    crop_table.columns = ["作物编号", "作物名称", "作物类型"]
    crop_table["作物编号"] = pd.to_numeric(crop_table["作物编号"], errors="coerce")
    crop_table = crop_table.dropna(subset=["作物编号"]).copy()
    crop_table["作物编号"] = crop_table["作物编号"].astype(int)
    crop_table["作物名称"] = crop_table["作物名称"].astype(str).str.strip()
    crop_table["作物类型"] = crop_table["作物类型"].astype(str).str.strip()

    planting = pd.read_excel(ROOT / "附件2.xlsx", sheet_name="2023年的农作物种植情况")
    planting = planting.iloc[:, :6].copy()
    planting.columns = ["地块名称", "作物编号", "作物名称", "作物类型", "种植面积", "种植季次"]
    planting["地块名称"] = planting["地块名称"].ffill()
    planting["地块名称"] = planting["地块名称"].astype(str).str.strip()
    planting["作物编号"] = pd.to_numeric(planting["作物编号"], errors="coerce")
    planting = planting.dropna(subset=["作物编号"]).copy()
    planting["作物编号"] = planting["作物编号"].astype(int)
    planting["作物名称"] = planting["作物名称"].astype(str).str.strip()
    planting["种植季次"] = planting["种植季次"].astype(str).str.strip()
    planting["种植面积"] = pd.to_numeric(planting["种植面积"])
    planting = planting.merge(land[["地块名称", "地块类型", "地块面积"]], on="地块名称", how="left")

    stats = pd.read_excel(ROOT / "附件2.xlsx", sheet_name="2023年统计的相关数据")
    stats = stats.iloc[:, :8].copy()
    stats.columns = [
        "序号",
        "作物编号",
        "作物名称",
        "地块类型",
        "种植季次",
        "亩产量",
        "种植成本",
        "销售单价",
    ]
    stats["作物编号"] = pd.to_numeric(stats["作物编号"], errors="coerce")
    stats = stats.dropna(subset=["作物编号"]).copy()
    stats["作物编号"] = stats["作物编号"].astype(int)
    stats["作物名称"] = stats["作物名称"].astype(str).str.strip()
    stats["地块类型"] = stats["地块类型"].astype(str).str.strip()
    stats["种植季次"] = stats["种植季次"].astype(str).str.strip()
    stats["亩产量"] = pd.to_numeric(stats["亩产量"])
    stats["种植成本"] = pd.to_numeric(stats["种植成本"])
    stats["销售单价"] = stats["销售单价"].map(parse_price)

    smart_first = stats[
        (stats["地块类型"] == "普通大棚") & (stats["种植季次"] == "第一季")
    ].copy()
    smart_first["地块类型"] = "智慧大棚"
    stats = pd.concat([stats, smart_first], ignore_index=True)
    stats = stats.merge(crop_table[["作物编号", "作物类型"]], on="作物编号", how="left")
    stats["参数键"] = list(
        zip(stats["地块类型"], stats["种植季次"], stats["作物编号"], strict=True)
    )
    stats["市场键"] = stats["作物编号"]

    lookup = stats.set_index(["地块类型", "种植季次", "作物编号"])["亩产量"].to_dict()
    planting["亩产量"] = [
        lookup[(r.地块类型, r.种植季次, r.作物编号)] for r in planting.itertuples()
    ]
    planting["2023产量"] = planting["种植面积"] * planting["亩产量"]
    demand = (
        planting.groupby("作物编号", as_index=False)["2023产量"]
        .sum()
        .rename(columns={"2023产量": "预期销售量"})
    )
    demand["市场键"] = demand["作物编号"]

    crop_name = crop_table.set_index("作物编号")["作物名称"].to_dict()
    crop_type = crop_table.set_index("作物编号")["作物类型"].to_dict()
    plot_area = land.set_index("地块名称")["地块面积"].to_dict()
    plot_type = land.set_index("地块名称")["地块类型"].to_dict()
    type_area = land.groupby("地块类型")["地块面积"].sum().to_dict()
    bean_crops = set(crop_table.loc[crop_table["作物类型"].str.contains("豆类"), "作物编号"])

    return {
        "land": land,
        "crops": crop_table,
        "planting": planting,
        "stats": stats,
        "demand": demand,
        "crop_name": crop_name,
        "crop_type": crop_type,
        "plot_area": plot_area,
        "plot_type": plot_type,
        "type_area": type_area,
        "bean_crops": bean_crops,
    }


def select_candidates(data: dict) -> tuple[pd.DataFrame, dict[tuple[str, str], list[int]]]:
    stats = data["stats"].copy()
    positive_market = set(data["demand"]["市场键"])
    stats = stats[stats["市场键"].isin(positive_market)].copy()
    stats["基准亩利润"] = stats["亩产量"] * stats["销售单价"] - stats["种植成本"]
    candidate_map: dict[tuple[str, str], list[int]] = {}

    for (land_type, season), group in stats.groupby(["地块类型", "种植季次"]):
        candidate_map[(land_type, season)] = sorted(group["作物编号"].unique().tolist())

    selected = stats.copy().reset_index(drop=True)
    selected["参数键"] = list(
        zip(selected["地块类型"], selected["种植季次"], selected["作物编号"], strict=True)
    )
    selected["市场键"] = selected["作物编号"]
    return selected, candidate_map


def build_scenarios(data: dict, selected: pd.DataFrame) -> dict:
    rng = np.random.default_rng(SEED)
    param_keys = selected["参数键"].tolist()
    market_keys = sorted(set(selected["市场键"]))
    p_index = {key: i for i, key in enumerate(param_keys)}
    m_index = {key: i for i, key in enumerate(market_keys)}
    y_count = len(YEARS)
    p_count = len(param_keys)
    m_count = len(market_keys)

    base_yield = selected["亩产量"].to_numpy(float)
    base_cost = selected["种植成本"].to_numpy(float)
    price_by_market = selected.groupby("市场键")["销售单价"].mean().to_dict()
    base_price = np.array([price_by_market[key] for key in market_keys], dtype=float)
    demand_by_market = data["demand"].set_index("市场键")["预期销售量"].to_dict()
    base_demand = np.array([demand_by_market[key] for key in market_keys], dtype=float)

    yield_values = np.empty((N_SCENARIOS, y_count, p_count))
    cost_values = np.empty_like(yield_values)
    demand_values = np.empty((N_SCENARIOS, y_count, m_count))
    price_values = np.empty_like(demand_values)

    yield_factor = rng.uniform(0.90, 1.10, size=(N_SCENARIOS, y_count, p_count))
    yield_values[:] = base_yield[None, None, :] * yield_factor

    annual_cost_growth = truncated_normal(
        rng, (N_SCENARIOS, y_count, p_count), 0.05, 0.01, 0.03, 0.07
    )
    cost_values[:] = base_cost[None, None, :] * np.cumprod(1 + annual_cost_growth, axis=1)

    wheat_corn = np.array([crop_id in {6, 7} for crop_id in market_keys])
    demand_growth = rng.uniform(0.05, 0.10, size=(N_SCENARIOS, y_count, m_count))
    wheat_corn_path = np.cumprod(1 + demand_growth, axis=1)
    other_factor = rng.uniform(0.95, 1.05, size=(N_SCENARIOS, y_count, m_count))
    demand_factor = np.where(wheat_corn[None, None, :], wheat_corn_path, other_factor)
    demand_values[:] = base_demand[None, None, :] * demand_factor

    price_factor = np.ones((N_SCENARIOS, y_count, m_count))
    for m, crop_id in enumerate(market_keys):
        category = crop_category(data["crop_type"][crop_id], crop_id)
        if category == "蔬菜":
            growth = truncated_normal(rng, (N_SCENARIOS, y_count), 0.05, 0.01, 0.03, 0.07)
            price_factor[:, :, m] = np.cumprod(1 + growth, axis=1)
        elif category == "食用菌":
            decline = rng.uniform(0.01, 0.05, size=(N_SCENARIOS, y_count))
            price_factor[:, :, m] = np.cumprod(1 - decline, axis=1)
        elif category == "羊肚菌":
            price_factor[:, :, m] = 0.95 ** np.arange(1, y_count + 1)[None, :]
    price_values[:] = base_price[None, None, :] * price_factor

    features = []
    grain_mask = np.array(
        [crop_category(data["crop_type"][crop_id], crop_id) == "粮食" for crop_id in market_keys]
    )
    veg_mask = np.array(
        [crop_category(data["crop_type"][crop_id], crop_id) == "蔬菜" for crop_id in market_keys]
    )
    fungi_mask = np.array(
        [
            crop_category(data["crop_type"][crop_id], crop_id) in {"食用菌", "羊肚菌"}
            for crop_id in market_keys
        ]
    )
    for y in range(y_count):
        features.extend(
            [
                demand_values[:, y, wheat_corn].mean(axis=1)
                / base_demand[wheat_corn].mean(),
                demand_values[:, y, ~wheat_corn].mean(axis=1)
                / base_demand[~wheat_corn].mean(),
                yield_values[:, y, :].mean(axis=1) / base_yield.mean(),
                cost_values[:, y, :].mean(axis=1) / base_cost.mean(),
                price_values[:, y, grain_mask].mean(axis=1)
                / base_price[grain_mask].mean(),
                price_values[:, y, veg_mask].mean(axis=1) / base_price[veg_mask].mean(),
                price_values[:, y, fungi_mask].mean(axis=1)
                / base_price[fungi_mask].mean(),
            ]
        )
    feature_matrix = np.column_stack(features)
    scaled = StandardScaler().fit_transform(feature_matrix)
    kmeans = KMeans(n_clusters=N_REPRESENTATIVES, random_state=SEED, n_init=30)
    labels = kmeans.fit_predict(scaled)
    representative_indices = []
    probabilities = []
    for cluster in range(N_REPRESENTATIVES):
        members = np.where(labels == cluster)[0]
        center = kmeans.cluster_centers_[cluster]
        distances = np.linalg.norm(scaled[members] - center, axis=1)
        representative_indices.append(int(members[np.argmin(distances)]))
        probabilities.append(float(len(members) / N_SCENARIOS))

    severity = [
        feature_matrix[idx].mean() for idx in representative_indices
    ]
    order = np.argsort(severity)
    representative_indices = [representative_indices[i] for i in order]
    probabilities = [probabilities[i] for i in order]

    return {
        "param_keys": param_keys,
        "market_keys": market_keys,
        "p_index": p_index,
        "m_index": m_index,
        "base_yield": base_yield,
        "base_cost": base_cost,
        "base_demand": base_demand,
        "base_price": base_price,
        "yield": yield_values,
        "cost": cost_values,
        "demand": demand_values,
        "price": price_values,
        "representatives": representative_indices,
        "probabilities": np.array(probabilities),
        "features": feature_matrix,
    }


def previous_state(data: dict) -> tuple[dict[tuple[str, int], float], dict[str, float]]:
    planting = data["planting"].copy()
    season_order = {"单季": 1, "第一季": 1, "第二季": 2}
    planting["季序"] = planting["种植季次"].map(season_order)
    max_order = planting.groupby("地块名称")["季序"].transform("max")
    last = planting[planting["季序"] == max_order]
    previous_crop_area = (
        last.groupby(["地块类型", "作物编号"])["种植面积"].sum().to_dict()
    )
    previous_bean_area = (
        planting[planting["作物编号"].isin(data["bean_crops"])]
        .groupby("地块类型")["种植面积"]
        .sum()
        .to_dict()
    )
    previous_bean_area = {
        land_type: min(data["type_area"][land_type], previous_bean_area.get(land_type, 0.0))
        for land_type in data["type_area"]
    }
    return previous_crop_area, previous_bean_area


def solve_master(
    data: dict,
    selected: pd.DataFrame,
    scenarios: dict,
    risk_weight: float,
) -> dict:
    model = gp.Model(f"mean_cvar_rho_{risk_weight:.2f}")
    model.Params.OutputFlag = 0
    model.Params.MIPGap = 1e-4
    model.Params.TimeLimit = 120
    model.Params.Seed = SEED
    model.Params.Threads = 0

    param_keys = scenarios["param_keys"]
    market_keys = scenarios["market_keys"]
    representatives = scenarios["representatives"]
    probabilities = scenarios["probabilities"]
    type_area = data["type_area"]
    previous_crop_area, previous_bean_area = previous_state(data)

    x = {
        (key, year): model.addVar(lb=0, name=f"x[{key},{year}]")
        for key in param_keys
        for year in YEARS
    }
    water_units = {
        year: model.addVar(
            vtype=GRB.INTEGER,
            lb=0,
            ub=round(type_area["水浇地"] * 10),
            name=f"water_veg_units[{year}]",
        )
        for year in YEARS
    }
    bean_credit = {
        (land_type, year): model.addVar(
            lb=0, ub=type_area[land_type], name=f"bean_credit[{land_type},{year}]"
        )
        for land_type in type_area
        for year in YEARS
    }
    sales = {
        (market_key, year, w): model.addVar(lb=0, name=f"sales[{market_key},{year},{w}]")
        for market_key in market_keys
        for year in YEARS
        for w in range(len(representatives))
    }
    eta = model.addVar(lb=-GRB.INFINITY, name="eta")
    shortfall = {
        w: model.addVar(lb=0, name=f"shortfall[{w}]")
        for w in range(len(representatives))
    }
    model.update()

    keys_by_group = defaultdict(list)
    keys_by_market = defaultdict(list)
    for key in param_keys:
        land_type, season, crop_id = key
        keys_by_group[(land_type, season)].append(key)
        keys_by_market[crop_id].append(key)

    for year in YEARS:
        for land_type in ["平旱地", "梯田", "山坡地"]:
            model.addConstr(
                gp.quicksum(x[key, year] for key in keys_by_group[(land_type, "单季")])
                == type_area[land_type]
            )
        veg_area = 0.1 * water_units[year]
        model.addConstr(x[("水浇地", "单季", 16), year] <= type_area["水浇地"] - veg_area)
        model.addConstr(
            gp.quicksum(x[key, year] for key in keys_by_group[("水浇地", "第一季")])
            == veg_area
        )
        model.addConstr(
            gp.quicksum(x[key, year] for key in keys_by_group[("水浇地", "第二季")])
            == veg_area
        )
        model.addConstr(
            x[("水浇地", "单季", 16), year] + veg_area == type_area["水浇地"]
        )
        for land_type, season in [
            ("普通大棚", "第一季"),
            ("普通大棚", "第二季"),
            ("智慧大棚", "第一季"),
            ("智慧大棚", "第二季"),
        ]:
            model.addConstr(
                gp.quicksum(x[key, year] for key in keys_by_group[(land_type, season)])
                == type_area[land_type]
            )

    for land_type in ["平旱地", "梯田", "山坡地"]:
        area = type_area[land_type]
        for key in keys_by_group[(land_type, "单季")]:
            crop_id = key[2]
            first_cap = area - previous_crop_area.get((land_type, crop_id), 0.0)
            model.addConstr(x[key, 2024] <= first_cap)
            for y1, y2 in zip(YEARS[:-1], YEARS[1:], strict=True):
                model.addConstr(x[key, y1] + x[key, y2] <= area)

    water_area = type_area["水浇地"]
    rice_key = ("水浇地", "单季", 16)
    model.addConstr(
        x[rice_key, 2024] <= water_area - previous_crop_area.get(("水浇地", 16), 0.0)
    )
    for y1, y2 in zip(YEARS[:-1], YEARS[1:], strict=True):
        model.addConstr(x[rice_key, y1] + x[rice_key, y2] <= water_area)

    smart_area = type_area["智慧大棚"]
    smart_first = {key[2]: key for key in keys_by_group[("智慧大棚", "第一季")]}
    smart_second = {key[2]: key for key in keys_by_group[("智慧大棚", "第二季")]}
    for crop_id in sorted(set(smart_first) | set(smart_second)):
        if crop_id in smart_first:
            cap = smart_area - previous_crop_area.get(("智慧大棚", crop_id), 0.0)
            model.addConstr(x[smart_first[crop_id], 2024] <= cap)
        if crop_id in smart_first and crop_id in smart_second:
            for year in YEARS:
                model.addConstr(
                    x[smart_first[crop_id], year] + x[smart_second[crop_id], year]
                    <= smart_area
                )
            for y1, y2 in zip(YEARS[:-1], YEARS[1:], strict=True):
                model.addConstr(
                    x[smart_second[crop_id], y1] + x[smart_first[crop_id], y2]
                    <= smart_area
                )

    for land_type, area in type_area.items():
        bean_keys = [key for key in param_keys if key[0] == land_type and key[2] in data["bean_crops"]]
        for year in YEARS:
            model.addConstr(
                bean_credit[land_type, year]
                <= gp.quicksum(x[key, year] for key in bean_keys)
            )
        model.addConstr(
            previous_bean_area[land_type]
            + bean_credit[land_type, 2024]
            + bean_credit[land_type, 2025]
            >= area
        )
        for start in range(2024, 2029):
            model.addConstr(
                gp.quicksum(bean_credit[land_type, year] for year in range(start, start + 3))
                >= area
            )

    profit_expr: dict[int, gp.LinExpr] = {}
    for w, scenario_idx in enumerate(representatives):
        revenue = gp.LinExpr()
        cost = gp.LinExpr()
        for yi, year in enumerate(YEARS):
            for market_key in market_keys:
                m = scenarios["m_index"][market_key]
                sale = sales[market_key, year, w]
                model.addConstr(sale <= scenarios["demand"][scenario_idx, yi, m])
                production = gp.quicksum(
                    scenarios["yield"][scenario_idx, yi, scenarios["p_index"][key]]
                    * x[key, year]
                    for key in keys_by_market[market_key]
                )
                model.addConstr(sale <= production)
                revenue += scenarios["price"][scenario_idx, yi, m] * sale
            for key in param_keys:
                p = scenarios["p_index"][key]
                cost += scenarios["cost"][scenario_idx, yi, p] * x[key, year]
        profit_expr[w] = (revenue - cost) / 10000
        model.addConstr(shortfall[w] >= eta - profit_expr[w])

    expected_profit = gp.quicksum(
        probabilities[w] * profit_expr[w] for w in range(len(representatives))
    )
    cvar = eta - gp.quicksum(
        probabilities[w] * shortfall[w] for w in range(len(representatives))
    ) / (1 - ALPHA)
    model.setObjective(
        (1 - risk_weight) * expected_profit + risk_weight * cvar,
        GRB.MAXIMIZE,
    )
    model.optimize()
    if model.SolCount == 0:
        raise RuntimeError(f"主模型无可用解，状态码 {model.Status}")

    targets = {
        (key, year): x[key, year].X for key in param_keys for year in YEARS
    }
    rep_profits = np.array([profit_expr[w].getValue() for w in range(len(representatives))])
    result = {
        "risk_weight": risk_weight,
        "targets": targets,
        "representative_profits": rep_profits,
        "objective": model.ObjVal,
        "expected_representative_profit": float(np.dot(probabilities, rep_profits)),
        "cvar_representative": float(
            eta.X
            - np.dot(probabilities, np.array([shortfall[w].X for w in range(len(representatives))]))
            / (1 - ALPHA)
        ),
        "status": int(model.Status),
        "gap": float(model.MIPGap) if model.IsMIP else 0.0,
        "runtime": float(model.Runtime),
        "variables": int(model.NumVars),
        "constraints": int(model.NumConstrs),
        "water_veg_area": {year: 0.1 * water_units[year].X for year in YEARS},
    }
    return result


def evaluate_targets(targets: dict, scenarios: dict) -> tuple[np.ndarray, np.ndarray]:
    param_keys = scenarios["param_keys"]
    market_keys = scenarios["market_keys"]
    n = scenarios["yield"].shape[0]
    annual = np.zeros((n, len(YEARS)))
    keys_by_market = defaultdict(list)
    for key in param_keys:
        keys_by_market[key[2]].append(key)

    for yi, year in enumerate(YEARS):
        production = np.zeros((n, len(market_keys)))
        for mi, market_key in enumerate(market_keys):
            for key in keys_by_market[market_key]:
                p = scenarios["p_index"][key]
                production[:, mi] += scenarios["yield"][:, yi, p] * targets[(key, year)]
        sold = np.minimum(production, scenarios["demand"][:, yi, :])
        revenue = np.sum(sold * scenarios["price"][:, yi, :], axis=1)
        cost = np.zeros(n)
        for key in param_keys:
            p = scenarios["p_index"][key]
            cost += scenarios["cost"][:, yi, p] * targets[(key, year)]
        annual[:, yi] = (revenue - cost) / 10000
    return annual.sum(axis=1), annual


def risk_metrics(profits: np.ndarray) -> dict[str, float]:
    var = float(np.quantile(profits, 1 - ALPHA))
    tail = profits[profits <= var + EPS]
    return {
        "均值": float(np.mean(profits)),
        "标准差": float(np.std(profits, ddof=1)),
        "VaR": var,
        "CVaR": float(np.mean(tail)),
        "P05": float(np.quantile(profits, 0.05)),
        "中位数": float(np.median(profits)),
        "P95": float(np.quantile(profits, 0.95)),
        "最小值": float(np.min(profits)),
        "最大值": float(np.max(profits)),
        "亏损概率": float(np.mean(profits < 0)),
    }


def disaggregate_plan(
    data: dict,
    selected: pd.DataFrame,
    targets: dict,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    land = data["land"]
    plot_area = data["plot_area"]
    plot_type = data["plot_type"]
    candidate_rows = {
        (row.地块类型, row.种植季次, row.作物编号): row
        for row in selected.itertuples()
    }
    candidate_map = defaultdict(list)
    for (land_type, season), group in selected.groupby(["地块类型", "种植季次"]):
        active = {
            int(crop_id)
            for crop_id in group["作物编号"]
            if any(targets[((land_type, season, int(crop_id)), year)] > 1e-4 for year in YEARS)
        }
        ranked = group.sort_values("基准亩利润", ascending=False).drop_duplicates("作物编号")
        bean_backups = ranked[ranked["作物编号"].isin(data["bean_crops"])][
            "作物编号"
        ].head(2)
        general_backups = ranked["作物编号"].head(2)
        active.update(int(crop_id) for crop_id in bean_backups)
        active.update(int(crop_id) for crop_id in general_backups)
        candidate_map[(land_type, season)] = sorted(active)

    planting = data["planting"].copy()
    order = {"单季": 1, "第一季": 1, "第二季": 2}
    planting["季序"] = planting["种植季次"].map(order)
    last_order = planting.groupby("地块名称")["季序"].transform("max")
    last_crops = {
        plot: set(group["作物编号"].astype(int))
        for plot, group in planting[planting["季序"] == last_order].groupby("地块名称")
    }
    bean_history = {
        plot: {2023: min(plot_area[plot], group.loc[
            group["作物编号"].isin(data["bean_crops"]), "种植面积"
        ].sum())}
        for plot, group in planting.groupby("地块名称")
    }
    records: list[dict] = []
    tracking: list[dict] = []

    for year in YEARS:
        model = gp.Model(f"plot_plan_{year}")
        model.Params.OutputFlag = 0
        model.Params.MIPGap = 1e-5
        model.Params.TimeLimit = 120
        model.Params.Seed = SEED + year

        area_vars = {}
        use_vars = {}
        plot_output_keys = defaultdict(list)
        target_keys = defaultdict(list)
        mode_veg = {}

        for plot in land["地块名称"]:
            land_type = plot_type[plot]
            area = plot_area[plot]
            if land_type in {"平旱地", "梯田", "山坡地"}:
                groups = [("第一季", "单季")]
            elif land_type == "水浇地":
                groups = [("第一季", "单季"), ("第一季", "第一季"), ("第二季", "第二季")]
                mode_veg[plot] = model.addVar(vtype=GRB.BINARY, name=f"veg_mode[{plot}]")
            else:
                groups = [("第一季", "第一季"), ("第二季", "第二季")]

            for output_season, param_season in groups:
                for crop_id in candidate_map[(land_type, param_season)]:
                    key = (plot, output_season, param_season, crop_id)
                    min_fraction = 0.5 if "大棚" in land_type else 0.2
                    min_area = min_fraction * area
                    area_vars[key] = model.addVar(lb=0, ub=area, name=f"a{key}")
                    use_vars[key] = model.addVar(vtype=GRB.BINARY, name=f"z{key}")
                    model.addConstr(area_vars[key] <= area * use_vars[key])
                    model.addConstr(area_vars[key] >= min_area * use_vars[key])
                    if output_season == "第一季" and crop_id in last_crops.get(plot, set()):
                        use_vars[key].UB = 0
                    plot_output_keys[(plot, output_season)].append(key)
                    target_keys[(land_type, param_season, crop_id)].append(key)

        for plot in land["地块名称"]:
            land_type = plot_type[plot]
            area = plot_area[plot]
            first_keys = plot_output_keys[(plot, "第一季")]
            second_keys = plot_output_keys[(plot, "第二季")]
            if land_type in {"平旱地", "梯田", "山坡地"}:
                model.addConstr(gp.quicksum(area_vars[key] for key in first_keys) == area)
            elif land_type == "水浇地":
                rice_keys = [key for key in first_keys if key[2] == "单季"]
                veg_keys = [key for key in first_keys if key[2] == "第一季"]
                model.addConstr(
                    gp.quicksum(area_vars[key] for key in rice_keys)
                    == area * (1 - mode_veg[plot])
                )
                model.addConstr(
                    gp.quicksum(area_vars[key] for key in veg_keys)
                    == area * mode_veg[plot]
                )
                model.addConstr(
                    gp.quicksum(area_vars[key] for key in second_keys)
                    == area * mode_veg[plot]
                )
            else:
                model.addConstr(gp.quicksum(area_vars[key] for key in first_keys) == area)
                model.addConstr(gp.quicksum(area_vars[key] for key in second_keys) == area)

            max_crops = 2 if "大棚" in land_type else 3
            for output_season in ["第一季", "第二季"]:
                keys = plot_output_keys[(plot, output_season)]
                if keys:
                    model.addConstr(gp.quicksum(use_vars[key] for key in keys) <= max_crops)
            first_by_crop = {key[3]: key for key in first_keys}
            second_by_crop = {key[3]: key for key in second_keys}
            for crop_id in set(first_by_crop) & set(second_by_crop):
                model.addConstr(
                    use_vars[first_by_crop[crop_id]] + use_vars[second_by_crop[crop_id]] <= 1
                )

            bean_keys = [
                key
                for key in first_keys + second_keys
                if key[3] in data["bean_crops"]
            ]
            if bean_keys:
                model.addConstr(gp.quicksum(area_vars[key] for key in bean_keys) <= area)
                if year >= 2025:
                    previous = sum(
                        bean_history[plot].get(previous_year, 0.0)
                        for previous_year in [year - 2, year - 1]
                    )
                    required = max(0.0, area - previous)
                    if required > EPS:
                        model.addConstr(
                            gp.quicksum(area_vars[key] for key in bean_keys) >= required
                        )

        market_use = defaultdict(list)
        for key, z in use_vars.items():
            _, output_season, _, crop_id = key
            market_use[(output_season, crop_id)].append(z)
        for (output_season, crop_id), variables in market_use.items():
            category = crop_category(data["crop_type"][crop_id], crop_id)
            if category in {"食用菌", "羊肚菌"}:
                limit = 6
            elif crop_id in {35, 36, 37}:
                limit = 4
            else:
                limit = 8
            model.addConstr(gp.quicksum(variables) <= limit)

        deviation_terms = []
        for param_key, keys in target_keys.items():
            target = targets[(param_key, year)]
            positive = model.addVar(lb=0, name=f"dev_plus[{param_key}]")
            negative = model.addVar(lb=0, name=f"dev_minus[{param_key}]")
            model.addConstr(
                gp.quicksum(area_vars[key] for key in keys) - target == positive - negative
            )
            scale = max(1.0, target, data["type_area"][param_key[0]] / 20)
            deviation_terms.append((positive + negative) / scale)

        model.setObjective(
            gp.quicksum(deviation_terms)
            + 0.002 * gp.quicksum(use_vars.values()),
            GRB.MINIMIZE,
        )
        model.optimize()
        if model.SolCount == 0:
            raise RuntimeError(f"{year} 年地块分配模型无可用解，状态码 {model.Status}")

        year_bean = defaultdict(float)
        new_last_crops = {}
        for plot in land["地块名称"]:
            first_crops = set()
            second_crops = set()
            for key in plot_output_keys[(plot, "第一季")]:
                amount = area_vars[key].X
                if amount > 1e-5:
                    crop_id = key[3]
                    first_crops.add(crop_id)
                    if crop_id in data["bean_crops"]:
                        year_bean[plot] += amount
                    records.append(
                        {
                            "年份": year,
                            "季次": "第一季",
                            "地块名称": plot,
                            "地块类型": plot_type[plot],
                            "作物编号": crop_id,
                            "作物名称": data["crop_name"][crop_id],
                            "作物类型": data["crop_type"][crop_id],
                            "种植面积": amount,
                            "参数季次": key[2],
                        }
                    )
            for key in plot_output_keys[(plot, "第二季")]:
                amount = area_vars[key].X
                if amount > 1e-5:
                    crop_id = key[3]
                    second_crops.add(crop_id)
                    if crop_id in data["bean_crops"]:
                        year_bean[plot] += amount
                    records.append(
                        {
                            "年份": year,
                            "季次": "第二季",
                            "地块名称": plot,
                            "地块类型": plot_type[plot],
                            "作物编号": crop_id,
                            "作物名称": data["crop_name"][crop_id],
                            "作物类型": data["crop_type"][crop_id],
                            "种植面积": amount,
                            "参数季次": key[2],
                        }
                    )
            new_last_crops[plot] = second_crops if second_crops else first_crops
            bean_history[plot][year] = min(plot_area[plot], year_bean[plot])
        last_crops = new_last_crops

        for param_key, keys in target_keys.items():
            realized = sum(area_vars[key].X for key in keys)
            target = targets[(param_key, year)]
            tracking.append(
                {
                    "年份": year,
                    "地块类型": param_key[0],
                    "参数季次": param_key[1],
                    "作物编号": param_key[2],
                    "作物名称": data["crop_name"][param_key[2]],
                    "主模型目标面积": target,
                    "地块分配面积": realized,
                    "绝对偏差": abs(realized - target),
                }
            )

    return pd.DataFrame(records), pd.DataFrame(tracking)


def evaluate_plan(
    plan: pd.DataFrame,
    scenarios: dict,
) -> tuple[np.ndarray, np.ndarray]:
    targets = defaultdict(float)
    for row in plan.itertuples():
        key = (row.地块类型, row.参数季次, row.作物编号)
        targets[(key, row.年份)] += row.种植面积
    complete = {
        (key, year): targets[(key, year)]
        for key in scenarios["param_keys"]
        for year in YEARS
    }
    return evaluate_targets(complete, scenarios)


def disaggregate_plan_by_type(
    data: dict,
    selected: pd.DataFrame,
    targets: dict,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    land = data["land"]
    plot_area = data["plot_area"]
    plot_type = data["plot_type"]
    candidate_map = defaultdict(list)
    for (land_type, season), group in selected.groupby(["地块类型", "种植季次"]):
        active = {
            int(crop_id)
            for crop_id in group["作物编号"]
            if any(targets[((land_type, season, int(crop_id)), year)] > 1e-4 for year in YEARS)
        }
        ranked = group.sort_values("基准亩利润", ascending=False).drop_duplicates("作物编号")
        active.update(
            int(crop_id)
            for crop_id in ranked[
                ranked["作物编号"].isin(data["bean_crops"])
            ]["作物编号"].head(2)
        )
        active.update(int(crop_id) for crop_id in ranked["作物编号"].head(2))
        candidate_map[(land_type, season)] = sorted(active)

    planting = data["planting"].copy()
    season_order = {"单季": 1, "第一季": 1, "第二季": 2}
    planting["季序"] = planting["种植季次"].map(season_order)
    last_order = planting.groupby("地块名称")["季序"].transform("max")
    last_crops = {
        plot: set(group["作物编号"].astype(int))
        for plot, group in planting[planting["季序"] == last_order].groupby("地块名称")
    }
    bean_history = {
        plot: {
            2023: min(
                plot_area[plot],
                group.loc[
                    group["作物编号"].isin(data["bean_crops"]), "种植面积"
                ].sum(),
            )
        }
        for plot, group in planting.groupby("地块名称")
    }
    records: list[dict] = []
    tracking: list[dict] = []

    for year in YEARS:
        for land_type in data["land"]["地块类型"].drop_duplicates():
            plots = land.loc[land["地块类型"] == land_type, "地块名称"].tolist()
            model = gp.Model(f"plot_plan_{land_type}_{year}")
            model.Params.OutputFlag = 0
            model.Params.MIPGap = 1e-5
            model.Params.TimeLimit = 120
            model.Params.Seed = SEED + year

            area_vars = {}
            use_vars = {}
            plot_output_keys = defaultdict(list)
            target_keys = defaultdict(list)
            mode_veg = {}
            coverage_terms = []

            for plot in plots:
                area = plot_area[plot]
                if land_type in {"平旱地", "梯田", "山坡地"}:
                    groups = [("第一季", "单季")]
                elif land_type == "水浇地":
                    groups = [
                        ("第一季", "单季"),
                        ("第一季", "第一季"),
                        ("第二季", "第二季"),
                    ]
                    mode_veg[plot] = model.addVar(
                        vtype=GRB.BINARY, name=f"veg_mode[{plot}]"
                    )
                else:
                    groups = [("第一季", "第一季"), ("第二季", "第二季")]

                for output_season, param_season in groups:
                    for crop_id in candidate_map[(land_type, param_season)]:
                        key = (plot, output_season, param_season, crop_id)
                        min_fraction = 0.5 if "大棚" in land_type else 0.2
                        area_vars[key] = model.addVar(lb=0, ub=area, name=f"a{key}")
                        use_vars[key] = model.addVar(vtype=GRB.BINARY, name=f"z{key}")
                        model.addConstr(area_vars[key] <= area * use_vars[key])
                        model.addConstr(
                            area_vars[key] >= min_fraction * area * use_vars[key]
                        )
                        if (
                            output_season == "第一季"
                            and crop_id in last_crops.get(plot, set())
                        ):
                            use_vars[key].UB = 0
                        plot_output_keys[(plot, output_season)].append(key)
                        target_keys[(land_type, param_season, crop_id)].append(key)

            for plot in plots:
                area = plot_area[plot]
                first_keys = plot_output_keys[(plot, "第一季")]
                second_keys = plot_output_keys[(plot, "第二季")]
                if land_type in {"平旱地", "梯田", "山坡地"}:
                    model.addConstr(
                        gp.quicksum(area_vars[key] for key in first_keys) == area
                    )
                elif land_type == "水浇地":
                    rice_keys = [key for key in first_keys if key[2] == "单季"]
                    veg_keys = [key for key in first_keys if key[2] == "第一季"]
                    model.addConstr(
                        gp.quicksum(area_vars[key] for key in rice_keys)
                        == area * (1 - mode_veg[plot])
                    )
                    model.addConstr(
                        gp.quicksum(area_vars[key] for key in veg_keys)
                        == area * mode_veg[plot]
                    )
                    model.addConstr(
                        gp.quicksum(area_vars[key] for key in second_keys)
                        == area * mode_veg[plot]
                    )
                else:
                    model.addConstr(
                        gp.quicksum(area_vars[key] for key in first_keys) == area
                    )
                    model.addConstr(
                        gp.quicksum(area_vars[key] for key in second_keys) == area
                    )

                max_crops = 2 if "大棚" in land_type else 3
                for output_season in ["第一季", "第二季"]:
                    keys = plot_output_keys[(plot, output_season)]
                    if keys:
                        model.addConstr(
                            gp.quicksum(use_vars[key] for key in keys) <= max_crops
                        )
                first_by_crop = {key[3]: key for key in first_keys}
                second_by_crop = {key[3]: key for key in second_keys}
                for crop_id in set(first_by_crop) & set(second_by_crop):
                    model.addConstr(
                        use_vars[first_by_crop[crop_id]]
                        + use_vars[second_by_crop[crop_id]]
                        <= 1
                    )

                bean_keys = [
                    key
                    for key in first_keys + second_keys
                    if key[3] in data["bean_crops"]
                ]
                if bean_keys:
                    model.addConstr(
                        gp.quicksum(area_vars[key] for key in bean_keys) <= area
                    )
                    previous = sum(
                        bean_history[plot].get(previous_year, 0.0)
                        for previous_year in [year - 2, year - 1]
                    )
                    coverage_shortfall = model.addVar(
                        lb=0, name=f"bean_coverage_shortfall[{plot}]"
                    )
                    model.addConstr(
                        coverage_shortfall
                        >= area
                        - previous
                        - gp.quicksum(area_vars[key] for key in bean_keys)
                    )
                    coverage_terms.append(coverage_shortfall / area)
                    if year >= 2025:
                        required = max(0.0, area - previous)
                        if required > EPS:
                            model.addConstr(
                                gp.quicksum(area_vars[key] for key in bean_keys)
                                >= required
                            )

            market_use = defaultdict(list)
            for key, variable in use_vars.items():
                market_use[(key[1], key[3])].append(variable)
            for (_, crop_id), variables in market_use.items():
                category = crop_category(data["crop_type"][crop_id], crop_id)
                if category in {"食用菌", "羊肚菌"}:
                    limit = 6
                elif crop_id in {35, 36, 37}:
                    limit = 4
                else:
                    limit = 8
                model.addConstr(gp.quicksum(variables) <= limit)

            deviation_terms = []
            for param_key, keys in target_keys.items():
                target = targets[(param_key, year)]
                positive = model.addVar(lb=0, name=f"dev_plus[{param_key}]")
                negative = model.addVar(lb=0, name=f"dev_minus[{param_key}]")
                model.addConstr(
                    gp.quicksum(area_vars[key] for key in keys) - target
                    == positive - negative
                )
                scale = max(1.0, target, data["type_area"][land_type] / 20)
                deviation_terms.append((positive + negative) / scale)

            model.setObjective(
                gp.quicksum(deviation_terms)
                + 0.35 * gp.quicksum(coverage_terms)
                + 0.002 * gp.quicksum(use_vars.values()),
                GRB.MINIMIZE,
            )
            model.optimize()
            if model.SolCount == 0:
                raise RuntimeError(
                    f"{year} 年{land_type}地块分配模型无可用解，状态码 {model.Status}"
                )

            for plot in plots:
                first_crops = set()
                second_crops = set()
                yearly_bean_area = 0.0
                for output_season in ["第一季", "第二季"]:
                    for key in plot_output_keys[(plot, output_season)]:
                        amount = area_vars[key].X
                        if amount <= 1e-4:
                            continue
                        crop_id = key[3]
                        if output_season == "第一季":
                            first_crops.add(crop_id)
                        else:
                            second_crops.add(crop_id)
                        if crop_id in data["bean_crops"]:
                            yearly_bean_area += amount
                        records.append(
                            {
                                "年份": year,
                                "季次": output_season,
                                "地块名称": plot,
                                "地块类型": land_type,
                                "作物编号": crop_id,
                                "作物名称": data["crop_name"][crop_id],
                                "作物类型": data["crop_type"][crop_id],
                                "种植面积": amount,
                                "参数季次": key[2],
                            }
                        )
                last_crops[plot] = second_crops if second_crops else first_crops
                bean_history[plot][year] = min(plot_area[plot], yearly_bean_area)

            for param_key, keys in target_keys.items():
                realized = sum(area_vars[key].X for key in keys)
                target = targets[(param_key, year)]
                tracking.append(
                    {
                        "年份": year,
                        "地块类型": param_key[0],
                        "参数季次": param_key[1],
                        "作物编号": param_key[2],
                        "作物名称": data["crop_name"][param_key[2]],
                        "主模型目标面积": target,
                        "地块分配面积": realized,
                        "绝对偏差": abs(realized - target),
                    }
                )

    return pd.DataFrame(records), pd.DataFrame(tracking)


def audit_plan(data: dict, plan: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    plot_area = data["plot_area"]
    plot_type = data["plot_type"]
    candidate_set = set(
        zip(
            plan["地块类型"],
            plan["参数季次"],
            plan["作物编号"],
            strict=True,
        )
    )
    area_audit = []
    max_area_error = 0.0
    min_area_violations = 0
    crop_count_violations = 0
    for year in YEARS:
        for plot in data["land"]["地块名称"]:
            land_type = plot_type[plot]
            area = plot_area[plot]
            rows = plan[(plan["年份"] == year) & (plan["地块名称"] == plot)]
            for season in ["第一季", "第二季"]:
                season_rows = rows[rows["季次"] == season]
                total = season_rows["种植面积"].sum()
                if land_type in {"平旱地", "梯田", "山坡地"}:
                    expected = area if season == "第一季" else 0.0
                elif land_type == "水浇地":
                    rice = rows[(rows["季次"] == "第一季") & (rows["作物编号"] == 16)]
                    veg_mode = rice.empty
                    expected = area if season == "第一季" or (season == "第二季" and veg_mode) else 0.0
                else:
                    expected = area
                error = abs(total - expected)
                max_area_error = max(max_area_error, error)
                max_crops = 2 if "大棚" in land_type else 3
                if len(season_rows) > max_crops:
                    crop_count_violations += 1
                for row in season_rows.itertuples():
                    min_fraction = 0.5 if "大棚" in land_type else 0.2
                    if row.种植面积 + 1e-4 < min_fraction * area:
                        min_area_violations += 1
                area_audit.append(
                    {
                        "年份": year,
                        "地块名称": plot,
                        "季次": season,
                        "应种面积": expected,
                        "实际种植面积": total,
                        "面积误差": error,
                        "作物数": len(season_rows),
                    }
                )

    sequence_violations = 0
    bean_deficiency = 0.0
    planting = data["planting"].copy()
    season_order = {"单季": 1, "第一季": 1, "第二季": 2}
    planting["季序"] = planting["种植季次"].map(season_order)
    last_order = planting.groupby("地块名称")["季序"].transform("max")
    previous = {
        plot: set(group["作物编号"].astype(int))
        for plot, group in planting[planting["季序"] == last_order].groupby("地块名称")
    }
    bean_year = defaultdict(float)
    for plot, group in planting.groupby("地块名称"):
        bean_year[(plot, 2023)] = min(
            plot_area[plot],
            group.loc[group["作物编号"].isin(data["bean_crops"]), "种植面积"].sum(),
        )
    for year in YEARS:
        for plot in data["land"]["地块名称"]:
            rows = plan[(plan["年份"] == year) & (plan["地块名称"] == plot)]
            first = set(rows.loc[rows["季次"] == "第一季", "作物编号"].astype(int))
            second = set(rows.loc[rows["季次"] == "第二季", "作物编号"].astype(int))
            sequence_violations += len(previous.get(plot, set()) & first)
            sequence_violations += len(first & second)
            previous[plot] = second if second else first
            bean_year[(plot, year)] = min(
                plot_area[plot],
                rows.loc[rows["作物编号"].isin(data["bean_crops"]), "种植面积"].sum(),
            )
    for plot in data["land"]["地块名称"]:
        for start in range(2023, 2029):
            coverage = sum(bean_year[(plot, year)] for year in range(start, start + 3))
            bean_deficiency = max(bean_deficiency, plot_area[plot] - coverage)

    audit = {
        "最大面积误差_亩": max_area_error,
        "最小种植面积违规数": min_area_violations,
        "单季作物数量违规数": crop_count_violations,
        "连续重茬违规数": sequence_violations,
        "三年豆类轮作最大缺口_亩": max(0.0, bean_deficiency),
        "适宜性组合数": len(candidate_set),
        "计划记录数": len(plan),
    }
    return pd.DataFrame(area_audit), audit


def write_result_template(plan: pd.DataFrame) -> Path:
    source = ROOT / "result2_模板.xlsx"
    target = OUT / "result2_均值CVaR.xlsx"
    shutil.copyfile(source, target)
    workbook = load_workbook(target)
    for year in YEARS:
        worksheet = workbook[str(year)]
        crop_columns = {
            str(worksheet.cell(1, column).value).strip(): column
            for column in range(3, 44)
        }
        first_rows = {
            worksheet.cell(row, 2).value: row
            for row in range(2, 56)
            if worksheet.cell(row, 2).value
        }
        second_rows = {
            worksheet.cell(row, 2).value: row
            for row in range(56, 84)
            if worksheet.cell(row, 2).value
        }
        for row in range(2, 84):
            for column in range(3, 44):
                worksheet.cell(row, column).value = 0
        for record in plan[plan["年份"] == year].itertuples():
            row_lookup = first_rows if record.季次 == "第一季" else second_rows
            if record.地块名称 not in row_lookup:
                continue
            crop_name = str(record.作物名称).strip()
            worksheet.cell(row_lookup[record.地块名称], crop_columns[crop_name]).value = round(
                float(record.种植面积), 4
            )
    workbook.save(target)
    return target


def setup_plot_style() -> None:
    cjk_font = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    if cjk_font.exists():
        font_manager.fontManager.addfont(cjk_font)
    sns.set_theme(style="whitegrid")
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Noto Sans CJK JP", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "axes.titleweight": "bold",
            "axes.titlesize": 15,
            "axes.labelsize": 11,
            "figure.facecolor": "#F7F9FC",
            "axes.facecolor": "#FFFFFF",
            "savefig.facecolor": "#F7F9FC",
        }
    )


def save_figure(path: Path) -> None:
    plt.tight_layout()
    plt.savefig(path, dpi=240, bbox_inches="tight")
    plt.close()


def make_figures(
    data: dict,
    scenarios: dict,
    frontier: pd.DataFrame,
    frontier_profits: dict[float, np.ndarray],
    frontier_annual: dict[float, np.ndarray],
    realized_profits: np.ndarray,
    plan: pd.DataFrame,
) -> None:
    setup_plot_style()
    years = np.array(YEARS)
    palette = {
        "navy": "#173F5F",
        "blue": "#20639B",
        "green": "#3CAEA3",
        "gold": "#F6D55C",
        "red": "#ED553B",
        "purple": "#7E57C2",
    }

    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5))
    feature_series = [
        (
            scenarios["demand"][
                :, :, [i for i, crop_id in enumerate(scenarios["market_keys"]) if crop_id in {6, 7}]
            ].mean(axis=2)
            / scenarios["base_demand"][
                [i for i, crop_id in enumerate(scenarios["market_keys"]) if crop_id in {6, 7}]
            ].mean(),
            "小麦、玉米需求指数",
            palette["blue"],
        ),
        (
            scenarios["yield"].mean(axis=2) / scenarios["base_yield"].mean(),
            "亩产量指数",
            palette["green"],
        ),
        (
            scenarios["cost"].mean(axis=2) / scenarios["base_cost"].mean(),
            "种植成本指数",
            palette["red"],
        ),
        (
            scenarios["price"][
                :,
                :,
                [
                    i
                    for i, crop_id in enumerate(scenarios["market_keys"])
                    if crop_category(data["crop_type"][crop_id], crop_id) == "蔬菜"
                ],
            ].mean(axis=2)
            / scenarios["base_price"][
                [
                    i
                    for i, crop_id in enumerate(scenarios["market_keys"])
                    if crop_category(data["crop_type"][crop_id], crop_id) == "蔬菜"
                ]
            ].mean(),
            "蔬菜价格指数",
            palette["purple"],
        ),
    ]
    for ax, (values, title, color) in zip(axes.flat, feature_series, strict=True):
        p05, p25, median, p75, p95 = np.quantile(values, [0.05, 0.25, 0.5, 0.75, 0.95], axis=0)
        ax.fill_between(years, p05, p95, color=color, alpha=0.12, label="5%—95%区间")
        ax.fill_between(years, p25, p75, color=color, alpha=0.25, label="25%—75%区间")
        ax.plot(years, median, color=color, linewidth=2.6, marker="o", label="中位数")
        ax.axhline(1, color="#9AA5B1", linewidth=1, linestyle="--")
        ax.set_title(title)
        ax.set_xlabel("年份")
        ax.set_ylabel("相对 2023 年指数")
        ax.legend(frameon=False, fontsize=9)
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("蒙特卡洛不确定参数路径（1,000 个场景）", fontsize=18, fontweight="bold")
    save_figure(FIG / "图1_不确定参数情景带.png")

    profits = realized_profits
    metrics = risk_metrics(profits)
    fig, ax = plt.subplots(figsize=(11.5, 6.8))
    sns.histplot(profits, bins=34, kde=True, color=palette["blue"], alpha=0.35, ax=ax)
    ax.axvline(metrics["VaR"], color=palette["red"], linewidth=2.2, linestyle="--", label=f"90% VaR = {metrics['VaR']:.1f}")
    ax.axvline(metrics["CVaR"], color=palette["purple"], linewidth=2.2, linestyle="-.", label=f"90% CVaR = {metrics['CVaR']:.1f}")
    ax.axvline(metrics["均值"], color=palette["green"], linewidth=2.2, label=f"均值 = {metrics['均值']:.1f}")
    ax.fill_betweenx(
        [0, ax.get_ylim()[1]],
        profits.min(),
        metrics["VaR"],
        color=palette["red"],
        alpha=0.08,
        label="最差 10% 尾部",
    )
    ax.set_title("均值-CVaR 方案的七年累计利润分布")
    ax.set_xlabel("2024—2030 年累计利润（万元）")
    ax.set_ylabel("场景频数")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    save_figure(FIG / "图2_利润分布与CVaR.png")

    fig, ax = plt.subplots(figsize=(10.5, 6.8))
    scatter = ax.scatter(
        frontier["CVaR"],
        frontier["均值"],
        c=frontier["风险权重"],
        s=150,
        cmap="viridis",
        edgecolor="white",
        linewidth=1.2,
    )
    ax.plot(frontier["CVaR"], frontier["均值"], color="#8795A1", linewidth=1.5, zorder=0)
    for row in frontier.itertuples():
        ax.annotate(
            f"ρ={row.风险权重:.2f}",
            (row.CVaR, row.均值),
            xytext=(7, 7),
            textcoords="offset points",
            fontsize=9,
        )
    cbar = fig.colorbar(scatter, ax=ax, pad=0.02)
    cbar.set_label("风险权重 ρ")
    ax.set_title("收益—下行风险有效前沿")
    ax.set_xlabel("90% CVaR（万元，越大越稳健）")
    ax.set_ylabel("期望累计利润（万元）")
    ax.spines[["top", "right"]].set_visible(False)
    save_figure(FIG / "图3_均值CVaR有效前沿.png")

    fig, ax = plt.subplots(figsize=(11.5, 6.5))
    width = 0.34
    neutral = frontier_annual[0.0].mean(axis=0)
    robust = frontier_annual[BASE_RISK_WEIGHT].mean(axis=0)
    x_values = np.arange(len(YEARS))
    ax.bar(x_values - width / 2, neutral, width, color=palette["blue"], label="风险中性（ρ=0）")
    ax.bar(x_values + width / 2, robust, width, color=palette["green"], label="均值-CVaR（ρ=0.35）")
    ax.set_xticks(x_values, YEARS)
    ax.set_title("风险中性方案与均值-CVaR 方案的年度期望利润")
    ax.set_xlabel("年份")
    ax.set_ylabel("期望利润（万元）")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    save_figure(FIG / "图4_年度期望利润对比.png")

    category_area = plan.copy()
    category_area["作物大类"] = [
        crop_category(row.作物类型, row.作物编号) for row in category_area.itertuples()
    ]
    category_area["作物大类"] = category_area["作物大类"].replace({"羊肚菌": "食用菌"})
    stacked = (
        category_area.groupby(["年份", "作物大类"])["种植面积"]
        .sum()
        .unstack(fill_value=0)
        .reindex(columns=["粮食", "蔬菜", "食用菌"], fill_value=0)
    )
    fig, ax = plt.subplots(figsize=(11.5, 6.5))
    stacked.plot(
        kind="bar",
        stacked=True,
        color=[palette["navy"], palette["green"], palette["gold"]],
        ax=ax,
        width=0.72,
    )
    ax.set_title("2024—2030 年种植面积结构")
    ax.set_xlabel("年份")
    ax.set_ylabel("种植面积（亩·季）")
    ax.legend(title=None, frameon=False, ncol=3, loc="upper left")
    ax.tick_params(axis="x", rotation=0)
    ax.spines[["top", "right"]].set_visible(False)
    save_figure(FIG / "图5_种植面积结构.png")

    crop_area = plan.groupby(["作物名称", "年份"])["种植面积"].sum().unstack(fill_value=0)
    top_crops = crop_area.sum(axis=1).nlargest(12).index
    heatmap_data = crop_area.loc[top_crops]
    fig, ax = plt.subplots(figsize=(11.5, 7.2))
    sns.heatmap(
        heatmap_data,
        cmap=sns.light_palette(palette["blue"], as_cmap=True),
        annot=True,
        fmt=".1f",
        linewidths=0.6,
        cbar_kws={"label": "面积（亩·季）"},
        ax=ax,
    )
    ax.set_title("核心作物年度种植面积热力图")
    ax.set_xlabel("年份")
    ax.set_ylabel("")
    save_figure(FIG / "图6_核心作物面积热力图.png")

    rep_rows = []
    for rank, (scenario_idx, probability) in enumerate(
        zip(scenarios["representatives"], scenarios["probabilities"], strict=True), start=1
    ):
        rep_rows.append(
            {
                "代表情景": f"S{rank}",
                "场景概率": probability,
                "平均亩产指数": scenarios["yield"][scenario_idx].mean()
                / scenarios["base_yield"].mean(),
                "平均需求指数": scenarios["demand"][scenario_idx].mean()
                / scenarios["base_demand"].mean(),
                "平均成本指数": scenarios["cost"][scenario_idx].mean()
                / scenarios["base_cost"].mean(),
                "平均价格指数": scenarios["price"][scenario_idx].mean()
                / scenarios["base_price"].mean(),
            }
        )
    rep_df = pd.DataFrame(rep_rows)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.5), gridspec_kw={"width_ratios": [1, 1.6]})
    axes[0].bar(rep_df["代表情景"], rep_df["场景概率"], color=[palette["red"], palette["gold"], palette["green"]])
    axes[0].set_title("代表情景概率")
    axes[0].set_ylabel("聚类概率")
    axes[0].yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:.0%}"))
    rep_melt = rep_df.melt(
        id_vars="代表情景",
        value_vars=["平均亩产指数", "平均需求指数", "平均成本指数", "平均价格指数"],
        var_name="指标",
        value_name="指数",
    )
    sns.barplot(
        data=rep_melt,
        x="代表情景",
        y="指数",
        hue="指标",
        palette=[palette["green"], palette["blue"], palette["red"], palette["purple"]],
        ax=axes[1],
    )
    axes[1].axhline(1, color="#9AA5B1", linestyle="--", linewidth=1)
    axes[1].set_title("代表情景相对指数")
    axes[1].set_ylabel("相对 2023 年均值")
    axes[1].legend(frameon=False, fontsize=8, ncol=2)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    save_figure(FIG / "图7_代表情景画像.png")


def export_outputs(
    data: dict,
    selected: pd.DataFrame,
    scenarios: dict,
    master_results: dict[float, dict],
    frontier_profits: dict[float, np.ndarray],
    frontier_annual: dict[float, np.ndarray],
    realized_profits: np.ndarray,
    realized_annual: np.ndarray,
    plan: pd.DataFrame,
    tracking: pd.DataFrame,
    area_audit: pd.DataFrame,
    audit: dict,
) -> None:
    rows = []
    for risk_weight in RISK_WEIGHTS:
        metrics = risk_metrics(frontier_profits[risk_weight])
        rows.append(
            {
                "风险权重": risk_weight,
                **metrics,
                "主模型目标值": master_results[risk_weight]["objective"],
                "主模型变量数": master_results[risk_weight]["variables"],
                "主模型约束数": master_results[risk_weight]["constraints"],
                "求解时间_秒": master_results[risk_weight]["runtime"],
                "MIPGap": master_results[risk_weight]["gap"],
            }
        )
    frontier = pd.DataFrame(rows)
    frontier.to_csv(OUT / "风险前沿.csv", index=False, encoding="utf-8-sig")

    scenario_profit = pd.DataFrame(
        {
            "场景编号": np.arange(1, N_SCENARIOS + 1),
            "七年累计利润_万元": realized_profits,
        }
    )
    for yi, year in enumerate(YEARS):
        scenario_profit[f"{year}利润_万元"] = realized_annual[:, yi]
    scenario_profit.to_csv(OUT / "情景利润.csv", index=False, encoding="utf-8-sig")

    annual_summary = pd.DataFrame(
        {
            "年份": YEARS,
            "期望利润_万元": realized_annual.mean(axis=0),
            "P05_万元": np.quantile(realized_annual, 0.05, axis=0),
            "P50_万元": np.quantile(realized_annual, 0.50, axis=0),
            "P95_万元": np.quantile(realized_annual, 0.95, axis=0),
        }
    )
    annual_summary.to_csv(OUT / "年度利润.csv", index=False, encoding="utf-8-sig")

    plan.to_csv(OUT / "种植方案明细.csv", index=False, encoding="utf-8-sig")
    tracking.to_csv(OUT / "主模型面积跟踪.csv", index=False, encoding="utf-8-sig")
    area_audit.to_csv(OUT / "地块年度审计.csv", index=False, encoding="utf-8-sig")
    crop_summary = (
        plan.groupby(["年份", "季次", "作物编号", "作物名称"], as_index=False)["种植面积"]
        .sum()
        .sort_values(["年份", "季次", "种植面积"], ascending=[True, True, False])
    )
    crop_summary.to_csv(OUT / "作物面积汇总.csv", index=False, encoding="utf-8-sig")
    selected[
        [
            "地块类型",
            "种植季次",
            "作物编号",
            "作物名称",
            "作物类型",
            "亩产量",
            "种植成本",
            "销售单价",
            "基准亩利润",
        ]
    ].to_csv(OUT / "候选作物集.csv", index=False, encoding="utf-8-sig")

    rep_rows = []
    for rank, (idx, probability) in enumerate(
        zip(scenarios["representatives"], scenarios["probabilities"], strict=True), start=1
    ):
        rep_rows.append(
            {
                "代表情景": f"S{rank}",
                "原始场景编号": idx + 1,
                "概率": probability,
                "平均亩产指数": scenarios["yield"][idx].mean()
                / scenarios["base_yield"].mean(),
                "平均需求指数": scenarios["demand"][idx].mean()
                / scenarios["base_demand"].mean(),
                "平均成本指数": scenarios["cost"][idx].mean()
                / scenarios["base_cost"].mean(),
                "平均价格指数": scenarios["price"][idx].mean()
                / scenarios["base_price"].mean(),
            }
        )
    pd.DataFrame(rep_rows).to_csv(OUT / "代表情景.csv", index=False, encoding="utf-8-sig")

    base_metrics = risk_metrics(realized_profits)
    audit.update(
        {
            "主模型变量数": master_results[BASE_RISK_WEIGHT]["variables"],
            "主模型约束数": master_results[BASE_RISK_WEIGHT]["constraints"],
            "主模型求解状态": master_results[BASE_RISK_WEIGHT]["status"],
            "主模型MIPGap": master_results[BASE_RISK_WEIGHT]["gap"],
            "主模型求解时间_秒": master_results[BASE_RISK_WEIGHT]["runtime"],
            "面积目标平均绝对偏差_亩": float(tracking["绝对偏差"].mean()),
            "面积目标最大绝对偏差_亩": float(tracking["绝对偏差"].max()),
            "利润指标_万元": base_metrics,
        }
    )
    (OUT / "模型审计.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    parameters = {
        "随机种子": SEED,
        "蒙特卡洛场景数": N_SCENARIOS,
        "代表情景数": N_REPRESENTATIVES,
        "CVaR置信水平": ALPHA,
        "基准风险权重": BASE_RISK_WEIGHT,
        "敏感性风险权重": RISK_WEIGHTS,
        "超额产量处理": "继承问题一情形（1）：超过情景销售上限部分不计收入",
        "小麦玉米需求": "逐年独立抽取5%—10%增长率并累乘",
        "其他作物需求": "各年相对2023年在[-5%,5%]内波动",
        "亩产量": "各年相对2023年在[-10%,10%]内波动",
        "种植成本": "逐年截断正态增长，均值5%、标准差1%、区间[3%,7%]",
        "粮食价格": "保持2023年中位价格不变",
        "蔬菜价格": "逐年截断正态增长，均值5%、标准差1%、区间[3%,7%]",
        "食用菌价格": "逐年下降1%—5%",
        "羊肚菌价格": "逐年固定下降5%",
    }
    (OUT / "参数设定.json").write_text(
        json.dumps(parameters, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    make_figures(
        data,
        scenarios,
        frontier,
        frontier_profits,
        frontier_annual,
        realized_profits,
        plan,
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    data = load_inputs()
    selected, _ = select_candidates(data)
    scenarios = build_scenarios(data, selected)

    master_results = {}
    frontier_profits = {}
    frontier_annual = {}
    for risk_weight in RISK_WEIGHTS:
        result = solve_master(data, selected, scenarios, risk_weight)
        profits, annual = evaluate_targets(result["targets"], scenarios)
        master_results[risk_weight] = result
        frontier_profits[risk_weight] = profits
        frontier_annual[risk_weight] = annual
        metrics = risk_metrics(profits)
        print(
            f"rho={risk_weight:.2f}: mean={metrics['均值']:.2f}, "
            f"CVaR={metrics['CVaR']:.2f}, vars={result['variables']}, "
            f"cons={result['constraints']}, runtime={result['runtime']:.2f}s"
        )

    baseline = master_results[BASE_RISK_WEIGHT]
    plan, tracking = disaggregate_plan_by_type(data, selected, baseline["targets"])
    realized_profits, realized_annual = evaluate_plan(plan, scenarios)
    area_audit, audit = audit_plan(data, plan)
    result_path = write_result_template(plan)
    export_outputs(
        data,
        selected,
        scenarios,
        master_results,
        frontier_profits,
        frontier_annual,
        realized_profits,
        realized_annual,
        plan,
        tracking,
        area_audit,
        audit,
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    print(f"Result workbook: {result_path}")


if __name__ == "__main__":
    main()
