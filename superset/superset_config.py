"""Cấu hình Superset cho môi trường demo cục bộ (docker compose)."""
import os

SECRET_KEY = os.environ.get("SUPERSET_SECRET_KEY", "change-me-in-.env")

# Metadata (dashboard, chart, user, log) nằm trong container superset-db (Postgres cục bộ).
# SQLite chỉ là phương án dự phòng: nó khoá ghi toàn cục nên các chart tải song song bị xếp hàng.
# Dữ liệu nghiệp vụ nằm ở Neon Postgres, đăng ký qua REST API (superset/build_dashboard.py).
SQLALCHEMY_DATABASE_URI = os.environ.get(
    "SUPERSET_METADATA_URI", "sqlite:////app/superset_home/superset.db?check_same_thread=false"
)

FEATURE_FLAGS = {
    "DASHBOARD_NATIVE_FILTERS": True,
    "DASHBOARD_CROSS_FILTERS": True,
    "ENABLE_TEMPLATE_PROCESSING": True,
    "ALLOW_ADHOC_SUBQUERY": True,
    "DRILL_BY": True,
    "DRILL_TO_DETAIL": True,
    "ALLOW_FULL_CSV_EXPORT": True,
}

# Cache kết quả truy vấn chart 10 phút: lần mở dashboard thứ 2 không phải hỏi lại Neon.
DATA_CACHE_CONFIG = {
    "CACHE_TYPE": "FileSystemCache",
    "CACHE_DIR": "/app/superset_home/cache",
    "CACHE_DEFAULT_TIMEOUT": 600,
}

TALISMAN_ENABLED = False
WTF_CSRF_TIME_LIMIT = None
ROW_LIMIT = 50000
DEFAULT_SQLLAB_LIMIT = 5000
DISPLAY_MAX_ROW = 50000
SQL_MAX_ROW = 200000

# Giao diện tiếng Việt mặc định; bản dịch "vi" do superset/i18n/build_catalog.py biên dịch lúc build image.
# Giữ English trong bộ chọn ngôn ngữ (cờ ở góc phải thanh menu).
# BABEL_DEFAULT_LOCALE phải là "en": Superset dịch nhãn menu trái (Bảng điều khiển, Biểu đồ...) một lần lúc khởi động
# theo locale mặc định rồi chỉ dịch lại theo msgid; mặc định "vi" làm nhãn kẹt tiếng Việt khi người dùng chọn English.
# Tiếng Việt mặc định được gán cho từng phiên trong FLASK_APP_MUTATOR bên dưới.
BABEL_DEFAULT_LOCALE = "en"
DEFAULT_UI_LOCALE = "vi"


def FLASK_APP_MUTATOR(app):  # noqa: N802
    from datetime import datetime, timedelta
    import importlib
    import logging
    import urllib.parse
    from flask import has_request_context, request, session

    _logger = logging.getLogger("olist.table_search")

    @app.before_request
    def _default_ui_locale():
        if "locale" not in session and not request.path.startswith(("/static/", "/health")):
            session["locale"] = DEFAULT_UI_LOCALE

    # Dữ liệu Olist nằm trong khung 2017-01-01 → 2018-08-29 (mốc trên loại trừ: 2018-08-30).
    # Khi người dùng chọn preset tương đối (Ngày qua, Tuần qua, Tháng qua, Quý qua, Năm qua...)
    # vốn tính theo đồng hồ hiện tại (2026) hoặc chọn ngoài khung, neo khoảng thời gian về cuối tập
    # dữ liệu (giữ nguyên độ dài khoảng) để truy vấn luôn trả về dữ liệu thật thay vì trống.
    olist_min = datetime(2017, 1, 1)
    olist_max = datetime(2018, 8, 30)

    import superset.utils.date_parser as dp

    if not getattr(dp.get_since_until, "_olist_patched", False):
        _orig_get_since_until = dp.get_since_until

        def _olist_get_since_until(*args, **kwargs):
            since, until = _orig_get_since_until(*args, **kwargs)
            if since is None and until is None:
                return None, None
            out_high = since is not None and since >= olist_max
            out_low = until is not None and until <= olist_min
            if out_high or out_low:
                if since is not None and until is not None:
                    span = max(until - since, timedelta(days=1))
                    new_until = olist_max
                    new_since = max(olist_min, olist_max - span)
                    if new_since >= new_until:
                        new_since = olist_max - timedelta(days=1)
                    return new_since, new_until
                if out_high:
                    return olist_max - timedelta(days=30), olist_max
                return olist_min, olist_min + timedelta(days=30)
            return since, until

        _olist_get_since_until._olist_patched = True  # type: ignore[attr-defined]
        dp.get_since_until = _olist_get_since_until
        for mod_name in (
            "superset.common.utils.time_range_utils",
            "superset.common.query_object_factory",
            "superset.common.query_context_processor",
            "superset.models.helpers",
            "superset.viz",
            "superset.views.api",
        ):
            try:
                mod = importlib.import_module(mod_name)
                if hasattr(mod, "get_since_until"):
                    setattr(mod, "get_since_until", _olist_get_since_until)
            except Exception:  # noqa: BLE001
                pass

    from superset.models.helpers import ExploreMixin

    if not getattr(ExploreMixin.get_time_filter, "_olist_patched", False):
        _orig_get_time_filter = ExploreMixin.get_time_filter

        def _olist_get_time_filter(self, time_col, start_dttm, end_dttm, *args, **kwargs):
            # View tổng hợp theo tháng (month_date = ngày 01) cần nới start_dttm về mùng 1
            # khi lọc khung ngắn ngày (Ngày qua / Tuần qua) để vẫn khớp dòng tháng tương ứng.
            if getattr(time_col, "column_name", None) == "month_date" and start_dttm is not None and start_dttm.day > 1:
                start_dttm = start_dttm.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                if end_dttm is not None and end_dttm <= start_dttm:
                    end_dttm = start_dttm + timedelta(days=1)
            return _orig_get_time_filter(self, time_col, start_dttm, end_dttm, *args, **kwargs)

        _olist_get_time_filter._olist_patched = True  # type: ignore[attr-defined]
        ExploreMixin.get_time_filter = _olist_get_time_filter

    from superset.common.query_context_factory import QueryContextFactory

    if not getattr(QueryContextFactory.create, "_olist_patched", False):
        _orig_qc_create = QueryContextFactory.create

        def _olist_qc_create(self, *, datasource, queries, form_data=None, **kwargs):
            try:
                if has_request_context():
                    raw_q = request.headers.get("X-Olist-Table-Search", "")
                    target_slice = request.headers.get("X-Olist-Table-Slice", "").strip()
                    search_q = urllib.parse.unquote(raw_q).strip()
                    if (
                        search_q
                        and datasource
                        and isinstance(form_data, dict)
                        and form_data.get("viz_type") == "table"
                        and (not target_slice or str(form_data.get("slice_id", "")) == target_slice)
                    ):
                        clean_q = search_q.replace("\x00", "")[:120]
                        if clean_q:
                            ds = self._convert_to_model(datasource)
                            valid_cols = {c.column_name for c in ds.columns}
                            raw_cols = (
                                (queries[0].get("columns") if queries and isinstance(queries[0], dict) else None)
                                or form_data.get("all_columns")
                                or []
                            )
                            search_cols = [c for c in raw_cols if isinstance(c, str) and c in valid_cols]
                            if not search_cols:
                                search_cols = sorted(valid_cols)
                            if search_cols:
                                safe = (
                                    clean_q.replace("\\", "\\\\")
                                    .replace("%", "\\%")
                                    .replace("_", "\\_")
                                    .replace("'", "''")
                                )
                                pred = "(" + " OR ".join(
                                    f'CAST("{col}" AS TEXT) ILIKE \'%{safe}%\' ESCAPE \'\\\''
                                    for col in search_cols
                                ) + ")"
                                new_queries = []
                                for q in queries:
                                    if isinstance(q, dict):
                                        q_copy = dict(q)
                                        extras = dict(q_copy.get("extras") or {})
                                        existing_where = (extras.get("where") or "").strip()
                                        extras["where"] = (
                                            f"({existing_where}) AND {pred}" if existing_where else pred
                                        )
                                        q_copy["extras"] = extras
                                        new_queries.append(q_copy)
                                    else:
                                        new_queries.append(q)
                                queries = new_queries
            except Exception as exc:  # noqa: BLE001
                _logger.warning("Failed to inject Olist table search predicate: %s", exc)
            qc = _orig_qc_create(self, datasource=datasource, queries=queries, form_data=form_data, **kwargs)
            for qo in getattr(qc, "queries", ()) or ():
                if getattr(qo, "is_rowcount", False):
                    qo.row_limit = None
            return qc

        _olist_qc_create._olist_patched = True  # type: ignore[attr-defined]
        QueryContextFactory.create = _olist_qc_create


LANGUAGES = {
    "vi": {"flag": "vn", "name": "Tiếng Việt"},
    "en": {"flag": "us", "name": "English"},
}

# Định dạng số/ngày kiểu Việt Nam cho chart: 13.494.400,74 thay vì 13,494,400.74.
D3_FORMAT = {"decimal": ",", "thousands": ".", "grouping": [3], "currency": ["R$ ", ""]}
D3_TIME_FORMAT = {
    "dateTime": "%X %A, %e/%m/%Y",
    "date": "%d/%m/%Y",
    "time": "%H:%M:%S",
    "periods": ["SA", "CH"],
    "days": ["Chủ nhật", "Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy"],
    "shortDays": ["CN", "T2", "T3", "T4", "T5", "T6", "T7"],
    "months": [f"Tháng {i}" for i in range(1, 13)],
    "shortMonths": [f"Th{i}" for i in range(1, 13)],
}

# ---------------------------------------------------------------------------------------------
# Nhận diện thương hiệu "Olist Insight" – đồng bộ với landing page (web/, http://localhost:8090).
# Logo/favicon nằm trong superset/branding/, Dockerfile chép vào /app/superset/static/assets/images/olist/.
# ---------------------------------------------------------------------------------------------
LANDING_URL = os.environ.get("LANDING_URL", "http://localhost:8090/")

APP_NAME = "Olist Insight"
APP_ICON = "/static/assets/images/olist/olist-insight-logo.svg"
FAVICONS = [
    {"href": "/static/assets/images/olist/olist-insight-favicon.svg", "type": "image/svg+xml"},
    {"href": "/static/assets/images/olist/olist-insight-favicon.png", "sizes": "64x64", "type": "image/png"},
]
LOGO_TARGET_PATH = LANDING_URL
LOGO_TOOLTIP = "Về trang giới thiệu Olist Insight"
LOGO_RIGHT_TEXT = "Phân tích → Trình bày"
# Superset chỉ vẽ link này thành icon ở thanh menu phải; nhãn chữ thêm bằng CSS trong tail_js_custom_extra.html.
DOCUMENTATION_URL = LANDING_URL
DOCUMENTATION_TEXT = "Trang giới thiệu"
DOCUMENTATION_ICON = "fa fa-home"

# Bảng màu giống landing page (web/assets/style.css): xanh ngọc #10b981/#34d399, chàm #6366f1/#818cf8,
# hồng #f472b6, hổ phách #fbbf24, nền xanh đen #0b1024, chữ phụ xám xanh.
THEME_OVERRIDES = {
    "borderRadius": 8,
    "brandIconMaxWidth": 46,  # x gridUnit 4px = 184px, vừa logo ngang 180x36

    "colors": {
        "primary": {"base": "#6366f1", "dark1": "#4f46e5", "dark2": "#4338ca", "light1": "#818cf8",
                    "light2": "#a5b4fc", "light3": "#c7d2fe", "light4": "#e0e7ff", "light5": "#eef2ff"},
        "secondary": {"base": "#10b981", "dark1": "#059669", "dark2": "#047857", "dark3": "#065f46",
                      "light1": "#34d399", "light2": "#6ee7b7", "light3": "#a7f3d0", "light4": "#d1fae5",
                      "light5": "#ecfdf5"},
        "grayscale": {"base": "#64748b", "dark1": "#334155", "dark2": "#0b1024", "light1": "#94a3b8",
                      "light2": "#e2e8f0", "light3": "#f1f5f9", "light4": "#f8fafc", "light5": "#ffffff"},
        "success": {"base": "#10b981"},
        "warning": {"base": "#f59e0b"},
        "error": {"base": "#ef4444"},
    },
    "typography": {
        "families": {"sansSerif": "'Be Vietnam Pro', Inter, 'Segoe UI', Helvetica, Arial, sans-serif"},
    },
}

# Màu phân loại mặc định cho mọi chart: thứ tự giống biểu đồ hero của landing (doanh thu xanh ngọc,
# số đơn chàm), rồi tới màu chú giải RFM (hồng, hổ phách, xanh lơ, tím...).
EXTRA_CATEGORICAL_COLOR_SCHEMES = [{
    "id": "olistInsight",
    "label": "Olist Insight (landing)",
    "description": "Bảng màu của landing page Olist Insight",
    "isDefault": True,
    "colors": ["#10b981", "#6366f1", "#f472b6", "#fbbf24", "#22d3ee", "#a78bfa", "#f87171", "#475569",
               "#34d399", "#818cf8", "#db2777", "#d97706", "#0891b2", "#7c3aed", "#059669", "#94a3b8"],
}]
# Thang liên tục cho bản đồ Brazil và heatmap mùa vụ: xanh ngọc nhạt -> chàm.
EXTRA_SEQUENTIAL_COLOR_SCHEMES = [{
    "id": "olistInsightSeq",
    "label": "Olist Insight · xanh ngọc → chàm",
    "description": "Thang liên tục theo gradient của landing page",
    "isDiverging": False,
    "isDefault": True,
    "colors": ["#ecfdf5", "#a7f3d0", "#34d399", "#10b981", "#0d9488", "#4f46e5", "#3730a3"],
}]
