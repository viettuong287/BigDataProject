"""Microservice tra cứu & tìm kiếm toàn sàn Olist (505.592 dòng Parquet trong bộ nhớ).

Chạy độc lập hoặc trong Docker service `web-api` (cổng 8091):
    python scripts/web_lookup_api.py

Chỉ dùng thư viện chuẩn của Python + pyarrow/pandas đã cài sẵn trong image `olist-tools:latest`.
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
import time
import unicodedata
from collections import OrderedDict, defaultdict
from datetime import date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
KPI_JSON = ROOT / "web" / "data" / "kpi.json"

HOST = os.environ.get("LOOKUP_HOST", "0.0.0.0")
PORT = int(os.environ.get("LOOKUP_PORT", "8091"))

# 27 bang Brazil & vùng địa lý (khớp sql/10_presentation_views.sql)
STATE_META: dict[str, tuple[str, str]] = {
    "AC": ("Acre", "Norte"),
    "AL": ("Alagoas", "Nordeste"),
    "AP": ("Amapá", "Norte"),
    "AM": ("Amazonas", "Norte"),
    "BA": ("Bahia", "Nordeste"),
    "CE": ("Ceará", "Nordeste"),
    "DF": ("Distrito Federal", "Centro-Oeste"),
    "ES": ("Espírito Santo", "Sudeste"),
    "GO": ("Goiás", "Centro-Oeste"),
    "MA": ("Maranhão", "Nordeste"),
    "MT": ("Mato Grosso", "Centro-Oeste"),
    "MS": ("Mato Grosso do Sul", "Centro-Oeste"),
    "MG": ("Minas Gerais", "Sudeste"),
    "PA": ("Pará", "Norte"),
    "PB": ("Paraíba", "Nordeste"),
    "PR": ("Paraná", "Sul"),
    "PE": ("Pernambuco", "Nordeste"),
    "PI": ("Piauí", "Nordeste"),
    "RJ": ("Rio de Janeiro", "Sudeste"),
    "RN": ("Rio Grande do Norte", "Nordeste"),
    "RS": ("Rio Grande do Sul", "Sul"),
    "RO": ("Rondônia", "Norte"),
    "RR": ("Roraima", "Norte"),
    "SC": ("Santa Catarina", "Sul"),
    "SP": ("São Paulo", "Sudeste"),
    "SE": ("Sergipe", "Nordeste"),
    "TO": ("Tocantins", "Norte"),
}

# Nhãn tiếng Việt cho toàn bộ 74 danh mục Olist
CATEGORY_VI: dict[str, str] = {
    "agro_industry_and_commerce": "Nông nghiệp & thương mại",
    "air_conditioning": "Điều hoà không khí",
    "art": "Nghệ thuật & tranh",
    "arts_and_craftmanship": "Thủ công mỹ nghệ",
    "audio": "Âm thanh & loa",
    "auto": "Ô tô & phụ tùng",
    "baby": "Mẹ & bé",
    "bed_bath_table": "Chăn ga gối & bàn ăn",
    "books_general_interest": "Sách tổng hợp",
    "books_imported": "Sách ngoại văn",
    "books_technical": "Sách chuyên ngành",
    "cds_dvds_musicals": "Đĩa CD/DVD ca nhạc",
    "christmas_supplies": "Đồ trang trí Giáng sinh",
    "cine_photo": "Máy ảnh & quay phim",
    "computers": "Máy tính & PC",
    "computers_accessories": "Máy tính & phụ kiện",
    "consoles_games": "Máy chơi game & console",
    "construction_tools_construction": "Dụng cụ xây dựng",
    "construction_tools_lights": "Đèn & chiếu sáng xây dựng",
    "construction_tools_safety": "Bảo hộ lao động",
    "cool_stuff": "Đồ độc lạ & sáng tạo",
    "costruction_tools_garden": "Dụng cụ sân vườn",
    "costruction_tools_tools": "Dụng cụ sửa chữa",
    "diapers_and_hygiene": "Tã bỉm & vệ sinh",
    "drinks": "Đồ uống",
    "dvds_blu_ray": "Đĩa DVD & Blu-ray",
    "electronics": "Thiết bị điện tử",
    "fashio_female_clothing": "Thời trang nữ",
    "fashion_bags_accessories": "Túi xách & phụ kiện",
    "fashion_childrens_clothes": "Thời trang trẻ em",
    "fashion_male_clothing": "Thời trang nam",
    "fashion_shoes": "Giày dép",
    "fashion_sport": "Thời trang thể thao",
    "fashion_underwear_beach": "Đồ lót & đồ bơi",
    "fixed_telephony": "Điện thoại cố định",
    "flowers": "Hoa tươi & cây cảnh",
    "food": "Thực phẩm",
    "food_drink": "Thực phẩm & đồ uống",
    "furniture_bedroom": "Nội thất phòng ngủ",
    "furniture_decor": "Nội thất & trang trí",
    "furniture_living_room": "Nội thất phòng khách",
    "furniture_mattress_and_upholstery": "Nệm & bọc ghế",
    "garden_tools": "Làm vườn & dụng cụ",
    "health_beauty": "Sức khoẻ & làm đẹp",
    "home_appliances": "Điện gia dụng",
    "home_appliances_2": "Điện gia dụng (nhóm 2)",
    "home_comfort_2": "Tiện nghi gia đình (nhóm 2)",
    "home_confort": "Tiện nghi gia đình",
    "home_construction": "Vật liệu xây dựng nhà ở",
    "housewares": "Đồ gia dụng nhà bếp",
    "industry_commerce_and_business": "Công nghiệp & kinh doanh",
    "kitchen_dining_laundry_garden_furniture": "Nội thất bếp & sân vườn",
    "la_cuisine": "Dụng cụ làm bếp cao cấp",
    "luggage_accessories": "Vali & phụ kiện du lịch",
    "market_place": "Bách hoá tổng hợp",
    "music": "Âm nhạc",
    "musical_instruments": "Nhạc cụ",
    "office_furniture": "Nội thất văn phòng",
    "party_supplies": "Đồ trang trí tiệc",
    "pc_gamer": "PC Gaming",
    "perfumery": "Nước hoa",
    "pet_shop": "Thú cưng & phụ kiện",
    "portable_kitchen_food_processors": "Máy xay & chế biến thực phẩm",
    "security_and_services": "An ninh & dịch vụ",
    "signaling_and_security": "Biển báo & thiết bị an ninh",
    "small_appliances": "Thiết bị gia dụng nhỏ",
    "small_appliances_home_oven_and_coffee": "Lò nướng & máy pha cà phê",
    "sports_leisure": "Thể thao & giải trí",
    "stationery": "Văn phòng phẩm",
    "tablets_printing_image": "Máy tính bảng & in ấn",
    "telephony": "Điện thoại di động",
    "toys": "Đồ chơi",
    "unknown": "Chưa phân loại",
    "watches_gifts": "Đồng hồ & quà tặng",
}

ORDER_STATUS_VI: dict[str, str] = {
    "delivered": "Đã giao",
    "shipped": "Đang vận chuyển",
    "canceled": "Đã huỷ",
    "unavailable": "Hết hàng",
    "invoiced": "Đã xuất HĐ",
    "processing": "Đang xử lý",
    "created": "Mới tạo",
    "approved": "Đã duyệt",
}

PAYMENT_VI: dict[str, str] = {
    "credit_card": "Thẻ tín dụng (credit_card)",
    "boleto": "Boleto (phiếu thanh toán)",
    "voucher": "Voucher",
    "debit_card": "Thẻ ghi nợ (debit_card)",
    "not_defined": "Chưa xác định",
    "unknown": "Chưa xác định",
}

CLUSTER_NAMES: dict[int, str] = {
    0: "C0 · One-shot giá trị thấp",
    1: "C1 · Khách mua lại",
    2: "C2 · One-shot chi cao",
    3: "C3 · One-shot lâu không mua",
}

CRM_ACTIONS: dict[str, str] = {
    "Champions": "Giữ chân bằng voucher/ưu đãi VIP",
    "Loyal": "Gợi ý mua bổ sung (nhà cửa, thể thao)",
    "At Risk": "Win-back có mục tiêu: đã mua ≥2 lần, >180 ngày chưa quay lại",
    "One-shot Recent": "Mời mua lần 2 trong 90 ngày",
    "One-shot Warm": "Nhắc nhẹ, chi phí thấp",
    "One-shot Lost": "Không ưu tiên ngân sách (chi phí chìm)",
}

TYPE_ALIASES: dict[str, str] = {
    "all": "all",
    "order": "orders",
    "orders": "orders",
    "customer": "customers",
    "customers": "customers",
    "seller": "sellers",
    "sellers": "sellers",
    "item": "items",
    "items": "items",
    "category": "categories",
    "categories": "categories",
    "state": "states",
    "states": "states",
    "month": "months",
    "months": "months",
    "hint": "hints",
    "hints": "hints",
}

ENTITY_TYPES = ("categories", "states", "months", "hints", "sellers", "customers", "orders", "items")
HEX_RE = re.compile(r"^[0-9a-f]+$")
TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9_\-]+")


def norm_text(s: Any) -> str:
    """Chuẩn hoá chuỗi: bỏ dấu tiếng Việt / Bồ Đào Nha (đ -> d), chữ thường, gộp khoảng trắng."""
    if not s:
        return " "
    txt = str(s)
    if not txt.isascii():
        txt = txt.replace("đ", "d").replace("Đ", "d")
        txt = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode("ascii")
    txt = txt.lower()
    tokens = [t for t in TOKEN_SPLIT_RE.split(txt) if t]
    if not tokens:
        return " "
    if "_" in txt:
        expanded: list[str] = []
        for t in tokens:
            expanded.append(t)
            if "_" in t:
                expanded.extend(p for p in t.split("_") if p)
        return " " + " ".join(expanded) + " "
    return " " + " ".join(tokens) + " "


def clean_val(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return None
        return round(v, 4)
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    return v


def read_parquet_rows(rel_path: str) -> list[dict[str, Any]]:
    """Đọc bảng Parquet (kể cả phân vùng Hive) nhanh bằng PyArrow C++ cast sang kiểu gốc Python."""
    table = pq.read_table(DATA_DIR / rel_path)
    cols: dict[str, list[Any]] = {}
    for field in table.schema:
        col = table.column(field.name)
        t = field.type
        if pa.types.is_dictionary(t):
            col = pc.cast(col, t.value_type)
            t = col.type
        if pa.types.is_decimal(t):
            col = pc.cast(col, pa.float64())
        elif pa.types.is_date(t):
            col = pc.strftime(col, format="%Y-%m-%d")
        elif pa.types.is_timestamp(t):
            col = pc.strftime(col, format="%Y-%m-%d %H:%M:%S")
        raw_list = col.to_pylist()
        if pa.types.is_floating(col.type):
            cols[field.name] = [None if (x is not None and (math.isnan(x) or math.isinf(x))) else (round(x, 2) if x is not None else None) for x in raw_list]
        else:
            cols[field.name] = raw_list
    names = list(cols.keys())
    if not names:
        return []
    n = len(cols[names[0]])
    return [{k: cols[k][i] for k in names} for i in range(n)]


def short_id(s: str | None, n: int = 8) -> str:
    if not s:
        return "–"
    return s[:n] + "…" if len(s) > n else s


class DataStore:
    """Kho dữ liệu toàn sàn giữ trong RAM, chỉ đọc sau khi khởi tạo xong (thread-safe)."""

    def __init__(self) -> None:
        t0 = time.perf_counter()
        self.kpi_payload: dict[str, Any] = {}
        if KPI_JSON.exists():
            self.kpi_payload = json.loads(KPI_JSON.read_text(encoding="utf-8"))

        # 1. Categories (74) + agg_category_monthly (1.282) + repeat_categories (70)
        cat_rows = read_parquet_rows("analytics/category_pareto")
        cat_rows.sort(key=lambda r: (r.get("revenue") or 0.0), reverse=True)
        rep_cat_rows = read_parquet_rows("analytics/repeat_categories")
        rep_cat_map = {r["category"]: r for r in rep_cat_rows if r.get("category")}

        cat_monthly_rows = read_parquet_rows("gold/agg_category_monthly")
        self.cat_monthly_by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.cat_monthly_by_ym: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in cat_monthly_rows:
            ym = f"{int(r['purchase_year']):04d}-{int(r['purchase_month']):02d}"
            r["month"] = ym
            r["category_vi"] = CATEGORY_VI.get(r["category"], r["category"])
            self.cat_monthly_by_cat[r["category"]].append(r)
            self.cat_monthly_by_ym[ym].append(r)
        for lst in self.cat_monthly_by_cat.values():
            lst.sort(key=lambda x: x["month"])
        for lst in self.cat_monthly_by_ym.values():
            lst.sort(key=lambda x: (x.get("revenue") or 0.0), reverse=True)

        self.categories: list[dict[str, Any]] = []
        self.categories_by_id: dict[str, dict[str, Any]] = {}
        for idx, r in enumerate(cat_rows, start=1):
            cat = r["category"]
            vi = CATEGORY_VI.get(cat, cat.replace("_", " ").title())
            cum = r.get("cumulative_share_pct") or 0.0
            pclass = "A (≤80% DT)" if cum <= 80 else ("B (80–95%)" if cum <= 95 else "C (đuôi dài)")
            rep = rep_cat_map.get(cat, {})
            rec = {
                **r,
                "category_vi": vi,
                "revenue_rank": idx,
                "pareto_class": pclass,
                "repeat_customers": rep.get("repeat_customers", 0),
            }
            self.categories.append(rec)
            self.categories_by_id[cat] = rec

        # 2. States (27) + repeat_states (27)
        state_rows = read_parquet_rows("analytics/state_logistics")
        state_rows.sort(key=lambda r: (r.get("revenue") or 0.0), reverse=True)
        rep_st_rows = read_parquet_rows("analytics/repeat_states")
        rep_st_map = {r["customer_state"]: r for r in rep_st_rows if r.get("customer_state")}

        self.states: list[dict[str, Any]] = []
        self.states_by_id: dict[str, dict[str, Any]] = {}
        for r in state_rows:
            st = r["customer_state"]
            sname, reg = STATE_META.get(st, (st, "Brazil"))
            rep = rep_st_map.get(st, {})
            rec = {
                **r,
                "state_name": sname,
                "region": reg,
                "iso_code": f"BR-{st}",
                "repeat_customers": rep.get("repeat_customers", 0),
                "repeat_avg_monetary": rep.get("avg_monetary"),
            }
            self.states.append(rec)
            self.states_by_id[st] = rec

        # 3. Months: agg_sales_monthly (24) + kpi_monthly (20)
        sales_m = read_parquet_rows("gold/agg_sales_monthly")
        kpi_m = read_parquet_rows("analytics/kpi_monthly")
        kpi_map = {f"{int(r['purchase_year']):04d}-{int(r['purchase_month']):02d}": r for r in kpi_m}

        self.months: list[dict[str, Any]] = []
        self.months_by_id: dict[str, dict[str, Any]] = {}
        all_ym_rows = []
        for r in sales_m:
            ym = f"{int(r['purchase_year']):04d}-{int(r['purchase_month']):02d}"
            km = kpi_map.get(ym)
            rec = {
                "month": ym,
                "purchase_year": int(r["purchase_year"]),
                "purchase_month": int(r["purchase_month"]),
                "in_kpi_window": km is not None,
                "orders": km["orders"] if km else r["orders"],
                "customers": km["customers"] if km else r["customers"],
                "items": km["items"] if km else r.get("items"),
                "revenue": km["revenue"] if km else r["revenue"],
                "freight": km["freight"] if km else r["freight"],
                "gmv": km["gmv"] if km else r["gmv"],
                "avg_order_value": km["avg_order_value"] if km else r["avg_order_value"],
                "avg_review_score": km["avg_review_score"] if km else r["avg_review_score"],
                "avg_delivery_days": km["avg_delivery_days"] if km else r["avg_delivery_days"],
                "late_delivery_pct": km["late_delivery_pct"] if km else r["late_delivery_pct"],
                "revenue_mom_pct": km.get("revenue_mom_pct") if km else None,
                "orders_mom_pct": km.get("orders_mom_pct") if km else None,
                "revenue_yoy_pct": km.get("revenue_yoy_pct") if km else None,
                "revenue_rank": km.get("revenue_rank") if km else None,
                "is_black_friday_month": bool(km.get("is_black_friday_month")) if km else False,
            }
            all_ym_rows.append(rec)
        # Sắp tháng trong khung KPI mới nhất -> cũ nhất, sau đó tới tháng ngoài khung KPI
        all_ym_rows.sort(key=lambda x: (1 if x["in_kpi_window"] else 0, x["month"]), reverse=True)
        for rec in all_ym_rows:
            self.months.append(rec)
            self.months_by_id[rec["month"]] = rec

        # 4. Sellers (3.053): agg_seller_performance + seller_pareto + seller_watchlist
        perf_rows = read_parquet_rows("gold/agg_seller_performance")
        perf_map = {r["seller_id"]: r for r in perf_rows}
        pareto_rows = read_parquet_rows("analytics/seller_pareto")
        pareto_rows.sort(key=lambda r: (r.get("revenue") or 0.0), reverse=True)
        wl_rows = read_parquet_rows("analytics/seller_watchlist")
        wl_map = {r["seller_id"]: r for r in wl_rows}

        self.sellers: list[dict[str, Any]] = []
        self.sellers_by_id: dict[str, dict[str, Any]] = {}
        for idx, p in enumerate(pareto_rows, start=1):
            sid = p["seller_id"]
            g = perf_map.get(sid, {})
            w = wl_map.get(sid)
            cum = p.get("cumulative_share_pct") or 0.0
            pgroup = "A · nhóm tạo 80% doanh thu" if cum <= 80 else ("B · 80–95%" if cum <= 95 else "C · đuôi dài")
            if w is not None:
                v_rev = 1 if (w.get("avg_review_score") or 5.0) < 4.0 else 0
                v_del = 1 if (w.get("avg_delivery_days") or 0.0) > 15.0 else 0
                v_late = 1 if (w.get("late_delivery_pct") or 0.0) > 10.0 else 0
                violations = v_rev + v_del + v_late
                reasons_list = []
                if v_rev:
                    reasons_list.append("review < 4")
                if v_del:
                    reasons_list.append("giao > 15 ngày")
                if v_late:
                    reasons_list.append("trễ > 10%")
                reasons = ", ".join(reasons_list)
                alert = "ĐỎ" if violations >= 2 else "VÀNG"
                rec_action = (
                    "Cảnh cáo + giảm hiển thị; yêu cầu kế hoạch SLA 30 ngày"
                    if violations >= 2
                    else "Nhắc nhở, theo dõi tháng kế tiếp"
                )
                rev_pctile = round(float(w.get("revenue_pctile") or 0.0), 4)
            else:
                violations = 0
                reasons = ""
                alert = "Bình thường"
                rec_action = "Duy trì vận hành chuẩn"
                rev_pctile = None

            st = p.get("seller_state") or g.get("seller_state") or ""
            sname, reg = STATE_META.get(st, (st, "Brazil"))
            rec = {
                "seller_id": sid,
                "seller_short": short_id(sid, 8),
                "seller_city": g.get("seller_city") or "",
                "seller_state": st,
                "state_name": sname,
                "region": reg,
                "orders": p.get("orders") or g.get("orders") or 0,
                "items": g.get("items") or 0,
                "customers": g.get("customers") or 0,
                "revenue": p.get("revenue") if p.get("revenue") is not None else g.get("revenue"),
                "avg_price": g.get("avg_price"),
                "avg_review_score": p.get("avg_review_score"),
                "avg_delivery_days": p.get("avg_delivery_days"),
                "late_delivery_pct": p.get("late_delivery_pct"),
                "avg_distance_km": p.get("avg_distance_km"),
                "first_sale_date": g.get("first_sale_date"),
                "last_sale_date": g.get("last_sale_date"),
                "active_months": p.get("active_months"),
                "revenue_share_pct": p.get("revenue_share_pct"),
                "cumulative_share_pct": cum,
                "revenue_rank": idx,
                "pareto_group": pgroup,
                "is_watchlist": w is not None,
                "alert_level": alert,
                "violations": violations,
                "reasons": reasons,
                "recommended_action": rec_action,
                "revenue_pctile": rev_pctile,
            }
            self.sellers.append(rec)
            self.sellers_by_id[sid] = rec

        # 5. Orders (99.441)
        order_rows = read_parquet_rows("gold/fact_orders")
        # Ưu tiên đơn hợp lệ mới nhất & giá trị cao lên đầu khi duyệt mặc định
        order_rows.sort(
            key=lambda r: (
                1 if r.get("is_valid_sale") else 0,
                r.get("purchase_date") or "",
                r.get("order_value") or 0.0,
            ),
            reverse=True,
        )
        self.orders: list[dict[str, Any]] = []
        self.orders_by_id: dict[str, dict[str, Any]] = {}
        self.orders_by_customer: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.orders_by_state: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.orders_by_month: dict[str, list[dict[str, Any]]] = defaultdict(list)
        cust_city_map: dict[str, str] = {}

        for r in order_rows:
            oid = r["order_id"]
            cuid = r.get("customer_unique_id") or ""
            st = r.get("customer_state") or ""
            sname, reg = STATE_META.get(st, (st, "Brazil"))
            pdate = r.get("purchase_date") or ""
            ym = pdate[:7] if len(pdate) >= 7 else f"{int(r['purchase_year']):04d}-{int(r['purchase_month']):02d}"
            r["month"] = ym
            r["state_name"] = sname
            r["region"] = reg
            r["status_vi"] = ORDER_STATUS_VI.get(r.get("order_status") or "", r.get("order_status") or "")
            self.orders.append(r)
            self.orders_by_id[oid] = r
            if cuid:
                self.orders_by_customer[cuid].append(r)
                if cuid not in cust_city_map and r.get("customer_city"):
                    cust_city_map[cuid] = r["customer_city"]
            if st and len(self.orders_by_state[st]) < 30:
                self.orders_by_state[st].append(r)
            if ym and len(self.orders_by_month[ym]) < 30:
                self.orders_by_month[ym].append(r)

        # 6. Order Items (112.650)
        item_rows = read_parquet_rows("gold/fact_order_items")
        item_rows.sort(
            key=lambda r: (
                1 if r.get("is_valid_sale") else 0,
                r.get("purchase_date") or "",
                r.get("item_total") or 0.0,
            ),
            reverse=True,
        )
        self.items: list[dict[str, Any]] = []
        self.items_by_order: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.items_by_seller: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.items_by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)

        for r in item_rows:
            cat = r.get("category") or "unknown"
            r["category_vi"] = CATEGORY_VI.get(cat, cat)
            pdate = r.get("purchase_date") or ""
            ym = pdate[:7] if len(pdate) >= 7 else f"{int(r['purchase_year']):04d}-{int(r['purchase_month']):02d}"
            r["month"] = ym
            r["item_key"] = f"{r['order_id']}:{r['order_item_id']}"
            self.items.append(r)
            self.items_by_order[r["order_id"]].append(r)
            if r.get("seller_id"):
                self.items_by_seller[r["seller_id"]].append(r)
            self.items_by_category[cat].append(r)

        for lst in self.items_by_order.values():
            lst.sort(key=lambda x: x.get("order_item_id") or 0)

        # 7. Customers (94.983): customer_segments + agg_customer_rfm (avg_review_score)
        rfm_gold = read_parquet_rows("gold/agg_customer_rfm")
        rfm_rev_map = {r["customer_unique_id"]: r.get("avg_review_score") for r in rfm_gold}
        cust_rows = read_parquet_rows("analytics/customer_segments")
        cust_rows.sort(key=lambda r: ((r.get("monetary") or 0.0), (r.get("frequency") or 0)), reverse=True)

        self.customers: list[dict[str, Any]] = []
        self.customers_by_id: dict[str, dict[str, Any]] = {}
        state_rfm_acc: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))

        for r in cust_rows:
            cuid = r["customer_unique_id"]
            st = r.get("customer_state") or ""
            sname, reg = STATE_META.get(st, (st, "Brazil"))
            seg = r.get("rfm_segment") or "One-shot Lost"
            cl = int(r.get("cluster") or 0)
            freq = int(r.get("frequency") or 1)
            mon = float(r.get("monetary") or 0.0)
            rec = {
                **r,
                "customer_city": cust_city_map.get(cuid, ""),
                "state_name": sname,
                "region": reg,
                "cohort": "repeat" if freq >= 2 else "one_shot",
                "cluster_name": CLUSTER_NAMES.get(cl, f"C{cl}"),
                "crm_action": CRM_ACTIONS.get(seg, ""),
                "avg_review_score": rfm_rev_map.get(cuid),
            }
            self.customers.append(rec)
            self.customers_by_id[cuid] = rec
            if st:
                acc = state_rfm_acc[st][seg]
                acc[0] += 1
                acc[1] += mon

        seg_order = ["Champions", "Loyal", "At Risk", "One-shot Recent", "One-shot Warm", "One-shot Lost"]
        self.rfm_by_state: dict[str, list[dict[str, Any]]] = {}
        for st, seg_dict in state_rfm_acc.items():
            total_c = sum(v[0] for v in seg_dict.values()) or 1.0
            out = []
            for sname in seg_order:
                cnt, mon_sum = seg_dict.get(sname, [0.0, 0.0])
                if cnt > 0:
                    out.append({
                        "rfm_segment": sname,
                        "customers": int(cnt),
                        "pct_customers": round(100.0 * cnt / total_c, 2),
                        "avg_monetary": round(mon_sum / cnt, 2),
                        "crm_action": CRM_ACTIONS.get(sname, ""),
                    })
            self.rfm_by_state[st] = out

        # 8. Decision Hints (7 luật từ kpi.json + tính bổ sung ngữ cảnh liên kết)
        raw_hints = self.kpi_payload.get("decision_hints") or []
        hint_drill_map: dict[int, dict[str, str]] = {
            1: {"filter_type": "sellers", "filter_q": "ĐỎ", "threshold": "review < 4 | giao > 15 ngày | trễ > 10% (≥2 điều kiện)"},
            2: {"filter_type": "orders", "filter_q": "giao trễ", "threshold": "Chênh lệch review đúng hạn vs giao trễ > 1 sao"},
            3: {"filter_type": "months", "filter_q": "trễ > 15%", "threshold": "late_delivery_pct > 15%"},
            4: {"filter_type": "states", "filter_q": "cảnh báo bang", "threshold": "late_delivery_pct > 10% và avg_review_score < 4"},
            5: {"filter_type": "categories", "filter_q": "ship cao", "threshold": "freight_to_revenue_pct > 20% và doanh thu > 100k BRL"},
            6: {"filter_type": "customers", "filter_q": "At Risk", "threshold": "frequency ≥ 2 và recency > 180 ngày"},
            7: {"filter_type": "sellers", "filter_q": "nhóm A", "threshold": "Top seller tạo 80% tổng doanh thu"},
        }
        self.hints: list[dict[str, Any]] = []
        self.hints_by_id: dict[str, dict[str, Any]] = {}
        for h in raw_hints:
            pr = int(h["priority"])
            extra = hint_drill_map.get(pr, {})
            rec = {
                "id": str(pr),
                **h,
                "threshold": h.get("threshold") or extra.get("threshold", ""),
                "filter_type": extra.get("filter_type", "all"),
                "filter_q": extra.get("filter_q", ""),
            }
            self.hints.append(rec)
            self.hints_by_id[str(pr)] = rec

        # 9. Xây chỉ mục chuỗi tiền xử lý cho tìm kiếm tức thì (<15ms trên 310k bản ghi)
        self._index_entities()
        self._featured_refs = self._build_featured_refs()

        self.parquet_rows = int((self.kpi_payload.get("load") or {}).get("rows") or 505592)
        self.loaded_in_ms = round((time.perf_counter() - t0) * 1000, 1)
        self._cache: OrderedDict[tuple[str, str], dict[str, list[int]]] = OrderedDict()
        self._cache_lock = threading.Lock()

    def _build_featured_refs(self) -> list[tuple[str, int]]:
        refs: list[tuple[str, int]] = []
        for i in range(min(4, len(self.categories))):
            refs.append(("categories", i))
        for i in range(min(4, len(self.states))):
            refs.append(("states", i))
        for i in [i for i, s in enumerate(self.sellers) if s["alert_level"] == "ĐỎ"][:4]:
            refs.append(("sellers", i))
        champ = [i for i, c in enumerate(self.customers) if c["rfm_segment"] == "Champions"][:2]
        risk = [i for i, c in enumerate(self.customers) if c["rfm_segment"] == "At Risk"][:2]
        for i in champ + risk:
            refs.append(("customers", i))
        bf = [i for i, m in enumerate(self.months) if m["is_black_friday_month"]]
        other_m = [i for i in range(min(4, len(self.months))) if i not in bf][:3]
        for i in bf[:1] + other_m:
            refs.append(("months", i))
        for i in range(min(6, len(self.orders))):
            refs.append(("orders", i))
        for i in range(min(4, len(self.hints))):
            refs.append(("hints", i))
        return refs

    def _index_entities(self) -> None:
        """Tạo mảng chuỗi chuẩn hoá (meta, raw_lower, ids) cho mỗi tập thực thể."""
        self.idx_meta: dict[str, list[str]] = {}
        self.idx_raw: dict[str, list[str]] = {}
        self.idx_ids: dict[str, list[str]] = {}
        self.idx_exact: dict[str, list[set[str]]] = {}

        # Categories
        m_cat, r_cat, id_cat, ex_cat = [], [], [], []
        for c in self.categories:
            ship_tag = "ship cao phi ship > 20%" if (c.get("freight_to_revenue_pct") or 0) > 20 and (c.get("revenue") or 0) > 100000 else ""
            raw = f"{c['category']} {c['category_vi']} {c['pareto_class']} {ship_tag}".lower()
            m_cat.append(norm_text(raw))
            r_cat.append(" " + raw + " ")
            id_cat.append("")
            ex_cat.append({c["category"].lower(), norm_text(c["category_vi"]).strip()})
        self.idx_meta["categories"], self.idx_raw["categories"], self.idx_ids["categories"], self.idx_exact["categories"] = m_cat, r_cat, id_cat, ex_cat

        # States
        m_st, r_st, id_st, ex_st = [], [], [], []
        for s in self.states:
            warn_tag = "giao trễ cảnh báo bang trễ > 10%" if (s.get("late_delivery_pct") or 0) > 10 and (s.get("avg_review_score") or 5) < 4 else (
                "giao trễ" if (s.get("late_delivery_pct") or 0) > 10 else ""
            )
            raw = f"{s['customer_state']} {s['state_name']} {s['region']} {s['iso_code']} {warn_tag}".lower()
            m_st.append(norm_text(raw))
            r_st.append(" " + raw + " ")
            id_st.append("")
            ex_st.append({s["customer_state"].lower(), norm_text(s["state_name"]).strip(), s["iso_code"].lower()})
        self.idx_meta["states"], self.idx_raw["states"], self.idx_ids["states"], self.idx_exact["states"] = m_st, r_st, id_st, ex_st

        # Months
        m_mo, r_mo, id_mo, ex_mo = [], [], [], []
        for m in self.months:
            bf = "black friday cao điểm" if m["is_black_friday_month"] else ""
            late_tag = "giao trễ trễ > 15% quá tải" if (m.get("late_delivery_pct") or 0) > 15 else ""
            yr, mo_num = m["purchase_year"], m["purchase_month"]
            raw = f"{m['month']} tháng {mo_num}/{yr} {mo_num:02d}/{yr} {bf} {late_tag}".lower()
            m_mo.append(norm_text(raw))
            r_mo.append(" " + raw + " ")
            id_mo.append("")
            ex_mo.append({m["month"], f"{mo_num}/{yr}", f"{mo_num:02d}/{yr}"})
        self.idx_meta["months"], self.idx_raw["months"], self.idx_ids["months"], self.idx_exact["months"] = m_mo, r_mo, id_mo, ex_mo

        # Hints
        m_hi, r_hi, id_hi, ex_hi = [], [], [], []
        for h in self.hints:
            raw = f"luật {h['priority']} {h['severity']} {h['topic']} {h['signal']} {h['action']} {h.get('threshold', '')} {h.get('filter_q', '')}".lower()
            m_hi.append(norm_text(raw))
            r_hi.append(" " + raw + " ")
            id_hi.append("")
            ex_hi.append({str(h["priority"]), h["severity"].lower(), norm_text(h["topic"]).strip()})
        self.idx_meta["hints"], self.idx_raw["hints"], self.idx_ids["hints"], self.idx_exact["hints"] = m_hi, r_hi, id_hi, ex_hi

        # Sellers
        m_se, r_se, id_se, ex_se = [], [], [], []
        for s in self.sellers:
            wl_tag = "watchlist cảnh báo giao trễ" if s["is_watchlist"] else ""
            p_short = "nhóm a pareto a" if s["pareto_group"].startswith("A") else ("nhóm b" if s["pareto_group"].startswith("B") else "nhóm c")
            raw = f"{s['seller_city']} {s['seller_state']} {s['state_name']} {s['region']} {s['alert_level']} {s['reasons']} {p_short} {wl_tag}".lower()
            m_se.append(norm_text(raw))
            r_se.append(" " + raw + " ")
            id_se.append(" " + s["seller_id"].lower())
            ex = {s["seller_id"].lower(), s["alert_level"].lower(), norm_text(s["alert_level"]).strip()}
            ex_se.append(ex)
        self.idx_meta["sellers"], self.idx_raw["sellers"], self.idx_ids["sellers"], self.idx_exact["sellers"] = m_se, r_se, id_se, ex_se

        # Customers
        m_cu, r_cu, id_cu, ex_cu = [], [], [], []
        for c in self.customers:
            rep_tag = "mua lại repeat" if c["cohort"] == "repeat" else "one shot mua 1 lần"
            raw = f"{c['customer_city']} {c['customer_state']} {c['state_name']} {c['region']} {c['rfm_segment']} {c['cluster_name']} {rep_tag}".lower()
            m_cu.append(norm_text(raw))
            r_cu.append(" " + raw + " ")
            id_cu.append(" " + c["customer_unique_id"].lower())
            ex_cu.append({c["customer_unique_id"].lower(), c["rfm_segment"].lower()})
        self.idx_meta["customers"], self.idx_raw["customers"], self.idx_ids["customers"], self.idx_exact["customers"] = m_cu, r_cu, id_cu, ex_cu

        # Orders
        m_or, r_or, id_or, ex_or = [], [], [], []
        for o in self.orders:
            late_tag = "giao trễ late" if o.get("is_late") else ("đúng hạn on time" if o.get("is_late") is False else "")
            pay = o.get("main_payment_type") or ""
            pay_vi = "thẻ tín dụng" if pay == "credit_card" else ("thẻ ghi nợ" if pay == "debit_card" else "")
            raw = f"{o.get('customer_city') or ''} {o.get('customer_state') or ''} {o['state_name']} {o['region']} {o.get('order_status') or ''} {o['status_vi']} {pay} {pay_vi} {o['month']} {o.get('purchase_date') or ''} {late_tag}".lower()
            m_or.append(norm_text(raw))
            r_or.append(" " + raw + " ")
            ids = f" {(o.get('order_id') or '').lower()} {(o.get('customer_unique_id') or '').lower()} {(o.get('customer_id') or '').lower()}"
            id_or.append(ids)
            ex_or.append({(o.get("order_id") or "").lower()})
        self.idx_meta["orders"], self.idx_raw["orders"], self.idx_ids["orders"], self.idx_exact["orders"] = m_or, r_or, id_or, ex_or

        # Items
        m_it, r_it, id_it, ex_it = [], [], [], []
        for it in self.items:
            late_tag = "giao trễ late" if it.get("is_late") else ""
            raw = f"{it.get('category') or ''} {it['category_vi']} {it.get('customer_city') or ''} {it.get('customer_state') or ''} {it.get('seller_city') or ''} {it.get('seller_state') or ''} {it.get('main_payment_type') or ''} {it['month']} {late_tag}".lower()
            m_it.append(norm_text(raw))
            r_it.append(" " + raw + " ")
            ids = f" {(it.get('order_id') or '').lower()} {(it.get('product_id') or '').lower()} {(it.get('seller_id') or '').lower()} {(it.get('customer_unique_id') or '').lower()}"
            id_it.append(ids)
            ex_it.append({(it.get("product_id") or "").lower()})
        self.idx_meta["items"], self.idx_raw["items"], self.idx_ids["items"], self.idx_exact["items"] = m_it, r_it, id_it, ex_it

    def totals(self) -> dict[str, int]:
        return {
            "orders": len(self.orders),
            "items": len(self.items),
            "customers": len(self.customers),
            "sellers": len(self.sellers),
            "categories": len(self.categories),
            "states": len(self.states),
            "months": len(self.months),
            "kpi_months": sum(1 for m in self.months if m["in_kpi_window"]),
            "hints": len(self.hints),
            "parquet_rows": self.parquet_rows,
        }

    def _match_all_types(self, q_raw: str) -> dict[str, list[int]]:
        q_clean = q_raw.strip()
        q_lower = q_clean.lower()
        q_norm = norm_text(q_clean).strip()
        cache_key = (q_lower, q_norm)

        with self._cache_lock:
            if cache_key in self._cache:
                self._cache.move_to_end(cache_key)
                return self._cache[cache_key]

        has_diacritics = any(ord(ch) > 127 for ch in q_lower)
        tokens = [t for t in q_norm.split(" ") if t]
        if not tokens:
            return {et: [] for et in ENTITY_TYPES}

        # Phân loại token để khớp chính xác từ ngắn (AC, SP, do, art) và mã hex ID (≥4 ký tự)
        tok_specs: list[tuple[str, str, bool]] = []
        for tok in tokens:
            L = len(tok)
            is_hex = L >= 4 and bool(HEX_RE.match(tok))
            if L <= 2:
                tok_specs.append(("word", f" {tok} ", False))
            elif L == 3:
                tok_specs.append(("prefix", f" {tok}", False))
            else:
                tok_specs.append(("sub", tok, is_hex))

        res: dict[str, list[int]] = {}
        # Nếu từ khoá có dấu (VD: "ĐỎ", "giao trễ", "São Paulo"), kiểm tra khớp có dấu trên toàn sàn trước.
        # Chỉ khi toàn sàn không có bản ghi nào khớp có dấu mới fallback sang khớp không dấu.
        diacritic_map: dict[str, list[int]] = {}
        has_any_diacritic_hit = False
        if has_diacritics:
            raw_needle = f" {q_lower} " if len(q_lower) <= 2 else q_lower
            for et in ENTITY_TYPES:
                raws = self.idx_raw[et]
                dh = [i for i in range(len(raws)) if raw_needle in raws[i]]
                diacritic_map[et] = dh
                if dh:
                    has_any_diacritic_hit = True

        for et in ENTITY_TYPES:
            metas = self.idx_meta[et]
            ids_list = self.idx_ids[et]
            exacts = self.idx_exact[et]
            n_rows = len(metas)

            if has_any_diacritic_hit:
                matched = diacritic_map[et]
            else:
                matched = []
                for i in range(n_rows):
                    m = metas[i]
                    id_s = ids_list[i]
                    ok = True
                    for mode, pat, is_hex in tok_specs:
                        if mode == "word" or mode == "prefix":
                            if pat not in m:
                                ok = False
                                break
                        else:
                            if pat in m:
                                continue
                            if is_hex and id_s:
                                if (len(pat) >= 6 and pat in id_s) or (f" {pat}" in id_s):
                                    continue
                            ok = False
                            break
                    if ok:
                        matched.append(i)

            # Đưa bản ghi khớp chính xác mã/tên (exact match) lên đầu danh sách
            if len(matched) > 1 and len(matched) <= 5000:
                exact_top = []
                rest = []
                for i in matched:
                    ex = exacts[i]
                    if q_lower in ex or q_norm in ex:
                        exact_top.append(i)
                    else:
                        rest.append(i)
                if exact_top:
                    matched = exact_top + rest

            res[et] = matched

        with self._cache_lock:
            self._cache[cache_key] = res
            if len(self._cache) > 64:
                self._cache.popitem(last=False)
        return res

    # ---------- Chuẩn hoá dòng kết quả hiển thị trên bảng Tra cứu ----------
    def _card(self, et: str, idx: int) -> dict[str, Any]:
        if et == "categories":
            c = self.categories[idx]
            return {
                "entity_type": "category",
                "id": c["category"],
                "title": c["category_vi"],
                "subtitle": f"{c['category']} · Hạng #{c['revenue_rank']}/74",
                "badge": c["pareto_class"],
                "badge_tone": "green" if c["pareto_class"].startswith("A") else ("indigo" if c["pareto_class"].startswith("B") else "muted"),
                "metric_main": c["revenue"],
                "metric_unit": "BRL",
                "metric_sub": f"{c['orders']:,} đơn · {c['revenue_share_pct']}% DT · ship {c['freight_to_revenue_pct']}%",
                "can_detail": True,
            }
        if et == "states":
            s = self.states[idx]
            late = s.get("late_delivery_pct") or 0.0
            rv = s.get("avg_review_score") or 0.0
            warn = late > 10 and rv < 4
            return {
                "entity_type": "state",
                "id": s["customer_state"],
                "title": f"{s['customer_state']} · {s['state_name']}",
                "subtitle": f"Vùng {s['region']} · Hạng #{s['revenue_rank']}/27",
                "badge": f"Trễ {late:.2f}% · ★ {rv:.2f}",
                "badge_tone": "red" if warn else ("amber" if late > 10 else "green"),
                "metric_main": s["revenue"],
                "metric_unit": "BRL",
                "metric_sub": f"{s['orders']:,} đơn · {s['customers']:,} khách · {s['revenue_share_pct']}% DT",
                "can_detail": True,
            }
        if et == "months":
            m = self.months[idx]
            late = m.get("late_delivery_pct") or 0.0
            bf_txt = "Black Friday" if m["is_black_friday_month"] else (f"Trễ {late:.2f}%" if m["in_kpi_window"] else "Ngoài khung KPI")
            tone = "amber" if m["is_black_friday_month"] else ("red" if late > 15 else ("green" if m["in_kpi_window"] else "muted"))
            mom = m.get("revenue_mom_pct")
            mom_str = f" · MoM {mom:+.2f}%" if mom is not None else ""
            return {
                "entity_type": "month",
                "id": m["month"],
                "title": f"Tháng {m['purchase_month']:02d}/{m['purchase_year']} ({m['month']})",
                "subtitle": f"★ {m.get('avg_review_score') or 0:.2f} · Giao TB {m.get('avg_delivery_days') or 0:.1f} ngày{mom_str}",
                "badge": bf_txt,
                "badge_tone": tone,
                "metric_main": m["revenue"],
                "metric_unit": "BRL",
                "metric_sub": f"{m['orders']:,} đơn · {m['customers']:,} khách · AOV R$ {m.get('avg_order_value') or 0:,.2f}",
                "can_detail": True,
            }
        if et == "hints":
            h = self.hints[idx]
            sev = h["severity"]
            return {
                "entity_type": "hint",
                "id": h["id"],
                "title": f"[Ưu tiên #{h['priority']}] {h['topic']}: {h['signal']}",
                "subtitle": f"Hành động: {h['action']}",
                "badge": f"Mức {sev}",
                "badge_tone": "red" if sev == "CAO" else ("amber" if sev == "TRUNG BÌNH" else "indigo"),
                "metric_main": None,
                "metric_unit": "",
                "metric_sub": f"Ngưỡng: {h.get('threshold') or '–'}",
                "filter_type": h.get("filter_type"),
                "filter_q": h.get("filter_q"),
                "can_detail": True,
            }
        if et == "sellers":
            s = self.sellers[idx]
            al = s["alert_level"]
            tone = "red" if al == "ĐỎ" else ("amber" if al == "VÀNG" else "green")
            badge_lbl = f"SLA {al}" + (f" ({s['violations']} lỗi)" if s["violations"] else "") if s["is_watchlist"] else s["pareto_group"].split("·")[0].strip()
            city_st = f"{s['seller_city'].title()}, {s['seller_state']}" if s["seller_city"] else s["seller_state"]
            return {
                "entity_type": "seller",
                "id": s["seller_id"],
                "title": f"Seller {s['seller_short']} · {city_st}",
                "subtitle": f"ID: {s['seller_id']}" + (f" · Vi phạm: {s['reasons']}" if s["reasons"] else f" · {s['pareto_group']}"),
                "badge": badge_lbl,
                "badge_tone": tone,
                "metric_main": s["revenue"],
                "metric_unit": "BRL",
                "metric_sub": f"{s['orders']:,} đơn · Trễ {s.get('late_delivery_pct') or 0:.1f}% · ★ {s.get('avg_review_score') or 0:.2f}",
                "can_detail": True,
            }
        if et == "customers":
            c = self.customers[idx]
            seg = c["rfm_segment"]
            tone = "green" if seg in ("Champions", "Loyal") else ("red" if seg == "At Risk" else ("indigo" if seg == "One-shot Recent" else "muted"))
            loc = f"{c['customer_city'].title()}, {c['customer_state']}" if c["customer_city"] else f"{c['customer_state']} ({c['state_name']})"
            return {
                "entity_type": "customer",
                "id": c["customer_unique_id"],
                "title": f"Khách {short_id(c['customer_unique_id'], 10)} · {loc}",
                "subtitle": f"ID: {c['customer_unique_id']} · {c['cluster_name']}",
                "badge": seg,
                "badge_tone": tone,
                "metric_main": c["monetary"],
                "metric_unit": "BRL",
                "metric_sub": f"{c['frequency']} đơn · Recency {c['recency_days']} ngày · RFM {c['r_score']}-{c['f_score']}-{c['m_score']}",
                "can_detail": True,
            }
        if et == "orders":
            o = self.orders[idx]
            is_late = o.get("is_late")
            st_code = o.get("order_status") or ""
            if is_late:
                badge = f"Giao trễ (+{o.get('delivery_delay_days') or 0}d)"
                tone = "red"
            elif st_code == "delivered":
                badge = "Đúng hạn"
                tone = "green"
            elif st_code in ("canceled", "unavailable"):
                badge = o["status_vi"]
                tone = "red"
            else:
                badge = o["status_vi"]
                tone = "amber"
            loc = f"{(o.get('customer_city') or '').title()}, {o.get('customer_state') or ''}".strip(", ")
            rv_txt = f" · ★ {o['review_score']}" if o.get("review_score") is not None else ""
            return {
                "entity_type": "order",
                "id": o["order_id"],
                "title": f"Đơn {short_id(o['order_id'], 10)} · {loc}",
                "subtitle": f"ID: {o['order_id']} · Ngày {o.get('purchase_date') or '–'} · {o.get('main_payment_type') or 'unknown'}",
                "badge": badge,
                "badge_tone": tone,
                "metric_main": o.get("order_value") if o.get("order_value") is not None else o.get("items_value"),
                "metric_unit": "BRL",
                "metric_sub": f"{o.get('items') or 0} SP · Ship R$ {o.get('freight_value') or 0:.2f}{rv_txt}",
                "can_detail": True,
            }
        # items
        it = self.items[idx]
        is_late = it.get("is_late")
        return {
            "entity_type": "item",
            "id": it["order_id"],
            "item_key": it["item_key"],
            "product_id": it.get("product_id"),
            "seller_id": it.get("seller_id"),
            "category": it.get("category"),
            "title": f"SP #{it.get('order_item_id')} ({it['category_vi']})",
            "subtitle": f"Đơn: {short_id(it['order_id'], 10)} · SP: {short_id(it.get('product_id'), 10)} · Seller: {short_id(it.get('seller_id'), 8)}",
            "badge": "Giao trễ" if is_late else f"{it.get('seller_state') or ''} → {it.get('customer_state') or ''}",
            "badge_tone": "red" if is_late else "indigo",
            "metric_main": it.get("item_total") if it.get("item_total") is not None else it.get("price"),
            "metric_unit": "BRL",
            "metric_sub": f"Giá R$ {it.get('price') or 0:.2f} + Ship R$ {it.get('freight_value') or 0:.2f} · {it.get('purchase_date') or ''}",
            "can_detail": True,
        }

    def search(self, q: str, entity_type: str, limit: int = 30, offset: int = 0) -> dict[str, Any]:
        t0 = time.perf_counter()
        et = TYPE_ALIASES.get((entity_type or "all").lower().strip(), "all")
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))
        q_clean = (q or "").strip()

        # Trường hợp q rỗng: luôn trả dữ liệu nổi bật / đầy đủ theo tab
        if not q_clean:
            counts = {
                "orders": len(self.orders),
                "customers": len(self.customers),
                "sellers": len(self.sellers),
                "items": len(self.items),
                "categories": len(self.categories),
                "states": len(self.states),
                "months": len(self.months),
                "hints": len(self.hints),
            }
            counts["all"] = sum(counts.values())

            if et == "all":
                featured_refs = self._featured_refs
                page_refs = featured_refs[offset : offset + limit]
                return {
                    "ok": True,
                    "q": "",
                    "type": "all",
                    "featured": True,
                    "total": len(featured_refs),
                    "universe_total": counts["all"],
                    "offset": offset,
                    "limit": limit,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "counts_by_type": counts,
                    "items": [self._card(k, idx) for k, idx in page_refs],
                }

            # Tab cụ thể khi q rỗng (ví dụ bấm "Đơn hàng" thấy ngay 99.441 đơn có phân trang)
            total_n = counts[et]
            # Với tab Người bán khi chưa lọc, ưu tiên seller doanh thu cao (đã sắp theo revenue DESC)
            page_indices = range(offset, min(offset + limit, total_n))
            return {
                "ok": True,
                "q": "",
                "type": et,
                "featured": False,
                "total": total_n,
                "offset": offset,
                "limit": limit,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
                "counts_by_type": counts,
                "items": [self._card(et, idx) for idx in page_indices],
            }

        # Trường hợp có từ khoá tìm kiếm q
        matched_map = self._match_all_types(q_clean)
        counts = {k: len(v) for k, v in matched_map.items()}
        counts["all"] = sum(counts.values())

        if et == "all":
            # Sắp xếp kết quả tổng hợp thông minh:
            # 1) Khớp exact mã ID / mã bang / tên danh mục / tháng lên đầu tiên
            # 2) Tiếp theo hiển thị các thực thể danh mục/bang/tháng/luật/seller/khách hàng/đơn hàng
            q_low = q_clean.lower()
            q_nrm = norm_text(q_clean).strip()
            exact_refs: list[tuple[str, int]] = []
            primary_refs: list[tuple[str, int]] = []
            bulk_refs: list[tuple[str, int]] = []

            for k in ("orders", "customers", "sellers", "categories", "states", "months", "hints", "items"):
                ex_list = self.idx_exact[k]
                hits = matched_map[k]
                # Chỉ kiểm tra exact trên tập đầu để luôn tức thì
                for idx in hits[:200]:
                    if q_low in ex_list[idx] or q_nrm in ex_list[idx]:
                        exact_refs.append((k, idx))
            exact_set = set(exact_refs)

            # Đưa tối đa 5 kết quả hàng đầu của mỗi nhóm tóm tắt lên trước phần danh sách lớn
            for k in ("categories", "states", "months", "hints"):
                for idx in matched_map[k]:
                    if (k, idx) not in exact_set:
                        primary_refs.append((k, idx))
            for k in ("sellers", "customers", "orders", "items"):
                for idx in matched_map[k][:6]:
                    if (k, idx) not in exact_set:
                        primary_refs.append((k, idx))
            shown_set = exact_set | set(primary_refs)

            # Phần còn lại hỗ trợ phân trang đầy đủ qua toàn bộ kết quả khớp
            for k in ("sellers", "customers", "orders", "items"):
                for idx in matched_map[k]:
                    if (k, idx) not in shown_set:
                        bulk_refs.append((k, idx))

            combined = exact_refs + primary_refs + bulk_refs
            total_n = len(combined)
            page_refs = combined[offset : offset + limit]
            return {
                "ok": True,
                "q": q_clean,
                "type": "all",
                "featured": False,
                "total": total_n,
                "offset": offset,
                "limit": limit,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
                "counts_by_type": counts,
                "items": [self._card(k, idx) for k, idx in page_refs],
            }

        hits = matched_map[et]
        total_n = len(hits)
        page_hits = hits[offset : offset + limit]
        return {
            "ok": True,
            "q": q_clean,
            "type": et,
            "featured": False,
            "total": total_n,
            "offset": offset,
            "limit": limit,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
            "counts_by_type": counts,
            "items": [self._card(et, idx) for idx in page_hits],
        }

    # ---------- Chi tiết thực thể & bản ghi liên quan (Drill-down) ----------
    def detail(self, entity_type: str, entity_id: str) -> dict[str, Any] | None:
        et = (entity_type or "").lower().strip()
        eid = (entity_id or "").strip()
        if not eid:
            return None

        if et in ("order", "orders", "item", "items"):
            oid = eid.split(":")[0]
            order = self.orders_by_id.get(oid)
            if not order:
                return None
            items = self.items_by_order.get(oid, [])
            enriched_items = []
            for it in items:
                sel = self.sellers_by_id.get(it.get("seller_id") or "", {})
                enriched_items.append({
                    **it,
                    "seller_alert_level": sel.get("alert_level", "Bình thường"),
                })
            cust = self.customers_by_id.get(order.get("customer_unique_id") or "")
            return {
                "ok": True,
                "entity_type": "order",
                "entity": order,
                "items": enriched_items,
                "customer_profile": cust,
            }

        if et in ("customer", "customers"):
            cust = self.customers_by_id.get(eid)
            cust_orders = self.orders_by_customer.get(eid, [])
            if not cust and not cust_orders:
                return None
            if not cust:
                f0 = cust_orders[0]
                cust = {
                    "customer_unique_id": eid,
                    "customer_city": f0.get("customer_city") or "",
                    "customer_state": f0.get("customer_state") or "",
                    "state_name": f0.get("state_name") or "",
                    "region": f0.get("region") or "",
                    "rfm_segment": "Ngoài tập RFM (đơn chưa hoàn tất)",
                    "frequency": len(cust_orders),
                    "monetary": round(sum((o.get("order_value") or 0.0) for o in cust_orders), 2),
                }
            # Đính kèm danh mục đã mua của khách
            cust_items = []
            for o in cust_orders[:25]:
                cust_items.extend(self.items_by_order.get(o["order_id"], []))
            return {
                "ok": True,
                "entity_type": "customer",
                "entity": cust,
                "orders": cust_orders[:50],
                "items": cust_items[:30],
            }

        if et in ("seller", "sellers"):
            sel = self.sellers_by_id.get(eid)
            if not sel:
                return None
            s_items = self.items_by_seller.get(eid, [])
            cat_agg: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
            for it in s_items:
                if it.get("is_valid_sale"):
                    cat = it.get("category") or "unknown"
                    cat_agg[cat][0] += 1
                    cat_agg[cat][1] += float(it.get("price") or 0.0)
            top_cats = [
                {
                    "category": cat,
                    "category_vi": CATEGORY_VI.get(cat, cat),
                    "items": int(vals[0]),
                    "revenue": round(vals[1], 2),
                }
                for cat, vals in sorted(cat_agg.items(), key=lambda kv: kv[1][1], reverse=True)[:10]
            ]
            return {
                "ok": True,
                "entity_type": "seller",
                "entity": sel,
                "top_categories": top_cats,
                "recent_items": s_items[:20],
            }

        if et in ("category", "categories"):
            cat = self.categories_by_id.get(eid) or self.categories_by_id.get(eid.lower())
            if not cat:
                return None
            cid = cat["category"]
            c_items = self.items_by_category.get(cid, [])
            sel_agg: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
            for it in c_items:
                if it.get("is_valid_sale") and it.get("seller_id"):
                    sid = it["seller_id"]
                    sel_agg[sid][0] += 1
                    sel_agg[sid][1] += float(it.get("price") or 0.0)
            top_sellers = []
            for sid, vals in sorted(sel_agg.items(), key=lambda kv: kv[1][1], reverse=True)[:10]:
                s_info = self.sellers_by_id.get(sid, {})
                top_sellers.append({
                    "seller_id": sid,
                    "seller_short": short_id(sid, 8),
                    "seller_city": s_info.get("seller_city", ""),
                    "seller_state": s_info.get("seller_state", ""),
                    "alert_level": s_info.get("alert_level", "Bình thường"),
                    "avg_review_score": s_info.get("avg_review_score"),
                    "items": int(vals[0]),
                    "revenue": round(vals[1], 2),
                })
            return {
                "ok": True,
                "entity_type": "category",
                "entity": cat,
                "monthly_series": self.cat_monthly_by_cat.get(cid, []),
                "top_sellers": top_sellers,
                "sample_items": c_items[:15],
            }

        if et in ("state", "states"):
            st = self.states_by_id.get(eid.upper())
            if not st:
                return None
            scode = st["customer_state"]
            # Top seller đặt tại bang này
            state_sellers = [s for s in self.sellers if s["seller_state"] == scode][:10]
            return {
                "ok": True,
                "entity_type": "state",
                "entity": st,
                "rfm_breakdown": self.rfm_by_state.get(scode, []),
                "top_sellers": state_sellers,
                "top_orders": self.orders_by_state.get(scode, [])[:15],
            }

        if et in ("month", "months"):
            mo = self.months_by_id.get(eid)
            if not mo:
                return None
            ym = mo["month"]
            return {
                "ok": True,
                "entity_type": "month",
                "entity": mo,
                "top_categories": self.cat_monthly_by_ym.get(ym, [])[:12],
                "sample_orders": self.orders_by_month.get(ym, [])[:15],
            }

        if et in ("hint", "hints"):
            hi = self.hints_by_id.get(eid)
            if not hi:
                return None
            pr = int(hi["priority"])
            related: list[dict[str, Any]] = []
            if pr in (1, 7):
                # Seller mức ĐỎ hoặc nhóm A
                target_s = [i for i, s in enumerate(self.sellers) if (s["alert_level"] == "ĐỎ" if pr == 1 else s["pareto_group"].startswith("A"))][:15]
                related = [self._card("sellers", i) for i in target_s]
            elif pr == 2:
                late_o = [i for i, o in enumerate(self.orders) if o.get("is_late")][:15]
                related = [self._card("orders", i) for i in late_o]
            elif pr == 3:
                hot_m = [i for i, m in enumerate(self.months) if (m.get("late_delivery_pct") or 0) > 15]
                related = [self._card("months", i) for i in hot_m]
            elif pr == 4:
                bad_s = [i for i, s in enumerate(self.states) if (s.get("late_delivery_pct") or 0) > 10 and (s.get("avg_review_score") or 5) < 4]
                related = [self._card("states", i) for i in bad_s]
            elif pr == 5:
                high_f = [i for i, c in enumerate(self.categories) if (c.get("freight_to_revenue_pct") or 0) > 20 and (c.get("revenue") or 0) > 100000]
                related = [self._card("categories", i) for i in high_f]
            elif pr == 6:
                risk_c = [i for i, c in enumerate(self.customers) if c["rfm_segment"] == "At Risk"][:15]
                related = [self._card("customers", i) for i in risk_c]
            return {
                "ok": True,
                "entity_type": "hint",
                "entity": hi,
                "related_items": related,
            }

        return None


STORE: DataStore | None = None


class LookupHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        # Giữ log gọn, chỉ in lỗi HTTP >= 400
        if len(args) >= 2 and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        assert STORE is not None
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query, keep_blank_values=True)

        try:
            if path == "/api/health":
                self._send_json(200, {
                    "ok": True,
                    "loaded_in_ms": STORE.loaded_in_ms,
                    "totals": STORE.totals(),
                })
                return

            if path == "/api/search":
                q = (qs.get("q") or [""])[0]
                et = (qs.get("type") or ["all"])[0]
                try:
                    limit = int((qs.get("limit") or ["30"])[0])
                except ValueError:
                    limit = 30
                try:
                    offset = int((qs.get("offset") or ["0"])[0])
                except ValueError:
                    offset = 0
                self._send_json(200, STORE.search(q=q, entity_type=et, limit=limit, offset=offset))
                return

            if path == "/api/detail":
                et = (qs.get("type") or [""])[0]
                eid = (qs.get("id") or [""])[0]
                res = STORE.detail(entity_type=et, entity_id=eid)
                if res is None:
                    self._send_json(200, {"ok": False, "error": f"Không tìm thấy {et}={eid!r}"})
                else:
                    self._send_json(200, res)
                return

            self._send_json(404, {"ok": False, "error": "Endpoint không tồn tại"})
        except Exception as exc:  # noqa: BLE001
            self._send_json(500, {"ok": False, "error": str(exc)})


def main() -> None:
    global STORE  # noqa: PLW0603
    print("[web-api] Đang nạp dữ liệu Parquet toàn sàn vào bộ nhớ…", flush=True)
    STORE = DataStore()
    tot = STORE.totals()
    print(
        f"[web-api] Sẵn sàng sau {STORE.loaded_in_ms} ms | "
        f"orders={tot['orders']:,}, items={tot['items']:,}, customers={tot['customers']:,}, "
        f"sellers={tot['sellers']:,}, categories={tot['categories']}, states={tot['states']}, months={tot['months']}",
        flush=True,
    )
    server = ThreadingHTTPServer((HOST, PORT), LookupHandler)
    print(f"[web-api] Lắng nghe tại http://{HOST}:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
