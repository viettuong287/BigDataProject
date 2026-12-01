# 4. Thiết kế hệ thống

## 4.1. Kiến trúc tổng thể

Hệ thống gồm bốn khối, mỗi khối một trách nhiệm và giao tiếp qua định dạng/giao thức chuẩn (Hình 4.1):

1. **Data Lake (đầu vào):** {{var:n_tables}} bảng Parquet Analytics (8 MB) và {{var:n_gold}} bảng gold (35 MB, fact phân vùng năm/tháng).
2. **Loader (Python trong container `tools`):** pyarrow đọc Parquet → CSV trong bộ nhớ → `COPY FROM STDIN` (psycopg 3) qua endpoint *direct*, tạo khoá chính/chỉ mục, `ANALYZE`, ghi `load_log`, rồi áp dụng tầng ngữ nghĩa; `validate.py` kiểm 19 số neo.
3. **Tầng phục vụ (Neon Postgres 18, aws-ap-southeast-1):** schema `analytics` (16 bảng + `load_log`), `gold` (7 bảng), `presentation` ({{var:n_views}} view + `dim_state`).
4. **Tầng trình bày (Apache Superset 4.1.2 trong Docker, 4 worker Gunicorn):** kết nối Neon qua SQLAlchemy + psycopg2 (endpoint *pooled*); **47 tập dữ liệu** (23 view `presentation.*` + 7 bảng `gold.*` + 17 bảng `analytics.*`), **50 biểu đồ**, dashboard **8 tab** (trạng thái `Published`), **8 bộ lọc native** (bổ sung `Tháng (chọn nhanh)` `month_label` 2017-01 → 2018-08, lọc phân cấp `Vùng → Bang`, đồng bộ động biểu đồ Tab 1/4/6 qua `v_orders`/`v_rfm_customers`, lọc chéo an toàn qua `chart_configuration` và neo khoảng thời gian tương đối về biên dữ liệu `[2017-01-01, 2018-08-30)`), **6 truy vấn mẫu đã lưu** trong SQL Lab; bật `ALLOW_ADHOC_SUBQUERY`, `DRILL_BY`, `DRILL_TO_DETAIL` và `ALLOW_FULL_CSV_EXPORT`; metadata lưu trong container Postgres 16 (`superset-db`); cache kết quả 600 s; giao diện tiếng Việt. Toàn bộ được dựng bằng `build_dashboard.py` qua REST API.

Người dùng nghiệp vụ mở dashboard qua trình duyệt (cổng 8088); giai đoạn Decision/Action đọc trực tiếp view `v_decision_hints` trên Neon. Ngoài bốn khối chính, **Cổng Web & Tra cứu toàn sàn Olist Insight** (`http://localhost:8090/#tra-cuu`) gồm service `web` (nginx, cổng 8090) kết hợp microservice **`web-api`** (`scripts/web_lookup_api.py`, cổng nội bộ 8091, reverse proxy `/api/`): `scripts/export_landing_kpi.py` xuất `web/data/kpi.json` từ Neon cho phần giới thiệu và *live replay*, còn `web-api` lập chỉ mục toàn bộ **505.592 dòng Parquet** trong RAM để tìm kiếm không phân biệt dấu tiếng Việt/Anh và đào sâu đa cấp (drill-down modal) tức thì mà không giữ thông tin kết nối Neon ở frontend.

{{image:PROJECT:docs/architecture.png|Sơ đồ data-flow của hệ thống: Parquet → Loader (COPY, TLS 5432 direct) → Neon (gold, analytics → presentation) → Superset (SQLAlchemy, endpoint pooled) → người dùng; nhánh v_decision_hints → Decision/Action|h=11.5}}

## 4.2. Luồng dữ liệu, định dạng và giao thức

Bảng: Các bước của luồng dữ liệu
| Bước | Từ → Đến | Định dạng / giao thức | Nơi xử lý | Mô tả |
|---|---|---|---|---|
| 1 | Spark → Data Lake | Parquet + Snappy | Cụm Spark (nhóm trước) | 16 bảng Analytics; gold phân vùng Hive năm/tháng |
| 2 | Data Lake → Loader | Arrow (cột) → CSV trong RAM | Container `tools` | `pyarrow.dataset` đọc cả bảng phân vùng; ép timestamp ns → µs |
| 3 | Loader → Neon | Postgres v3, `COPY … FROM STDIN (FORMAT csv)`, TLS, cổng 5432, endpoint direct | Neon compute | DROP/CREATE/COPY trong một giao dịch; PK, index, `ANALYZE`, `load_log` |
| 4 | `analytics`, `gold` → `presentation` | SQL view | Neon compute | Tạo lại schema `presentation` trong một giao dịch |
| 5 | Neon → Superset | SQLAlchemy + psycopg2, TLS, endpoint pooled (PgBouncer) | Superset | Mỗi chart một truy vấn đẩy xuống Neon; cache 600 s |
| 6 | Superset & Web → người dùng | HTTP 8088, JSON + React/ECharts; HTTP 8090 + `/api/` (`web-api:8091`) | Trình duyệt & `web-api` | 8 tab, 50 biểu đồ, native filter, cross-filter an toàn; cổng tra cứu 505.592 dòng |
| 7 | Neon → Decision/Action | SQL (`v_decision_hints`, `v_seller_watchlist`), CSV, Chart Data API | Giai đoạn sau | Luật, ngưỡng, danh sách người bán cần xử lý |

Nguyên tắc chung là **"tính một lần, đọc nhiều lần"**: phép tính nặng (join fact, window toàn cục, K-Means) đã làm ở Spark; tầng phục vụ chỉ lọc và tổng hợp nhẹ, nên độ trễ chủ yếu do mạng và kết nối (Chương 6).

## 4.3. Thiết kế tầng lưu trữ trên Neon

Bảng: Cấu hình tầng phục vụ Neon (theo `evidence/neon_project.json`)
| Thuộc tính | Giá trị | Lý do |
|---|---|---|
| Project | `bigdata-olist-presentation` ({{var:neon_project_id}}), gói {{var:neon_plan}} | Một project riêng cho giai đoạn Presentation |
| Vùng / phiên bản | `aws-ap-southeast-1` (Singapore), PostgreSQL 18.6 | Vùng gần Việt Nam nhất |
| Compute | {{var:neon_cu}} CU, scale-to-zero khi không hoạt động | Giới hạn gói miễn phí; không tốn compute khi không ai xem |
| Dung lượng | 146 MB (25 bảng + {{var:n_views}} view + `dim_state`), giới hạn {{var:neon_branch_gib}} GiB/nhánh | Đủ cho dữ liệu đồ án và thí nghiệm ×10 |
| Database / schema | `olist_analytics`: `analytics`, `gold`, `presentation` | Phân tầng vật lý – ngữ nghĩa |
| Kết nối | Loader: endpoint *direct*; Superset và đo độ trễ: endpoint *pooled* | `COPY`/DDL cần phiên ổn định; BI cần nhiều kết nối ngắn |

Tách ba schema thể hiện nguyên tắc **phân tầng**: `analytics` và `gold` phản ánh cấu trúc do nhóm trước quyết định, còn `presentation` là giao diện ổn định cho người dùng và nhóm sau; khi nhóm trước đổi tên cột, chỉ cần sửa view.

**DDL tự sinh và ánh xạ kiểu.** Loader không chứa `CREATE TABLE` viết tay: DDL được sinh từ schema Arrow; kiểu chưa ánh xạ gây lỗi ngay. **Tiền tệ giữ `NUMERIC(p,s)`** để tổng 13.494.400,74 BRL khớp đến từng xu; **timestamp nano giây ép về micro giây**; **chuỗi rỗng và NULL được phân biệt** bằng cách đặt mọi giá trị hợp lệ trong dấu nháy khi ghi CSV. Mỗi bảng có `COMMENT ON TABLE` ghi grain và nguồn.

**Nạp idempotent, nhật ký, chỉ mục.** Mỗi lần chạy có một `run_id`; với từng bảng, `DROP … CASCADE`, `CREATE`, `COPY` (khối 1 MiB) và `COMMENT` nằm trong **một giao dịch**, nên người dùng luôn thấy bản cũ hoặc bản mới hoàn chỉnh. Sau đó loader tạo khoá chính theo grain của data contract (vi phạm thì lùi về chỉ mục thường), chỉ mục phụ trên cột bộ lọc của bảng lớn (`rfm_segment`, `customer_state`, `cluster`, `seller_state`, `purchase_date`, `category`, `seller_id`, `main_payment_type`), `ANALYZE`, rồi so `count(*)` với Parquet; lệch thì kết thúc với mã lỗi. `analytics.load_log` lưu mỗi bảng mỗi lần nạp một dòng; view `v_load_log` hiển thị độ tươi và nguồn gốc dữ liệu trên dashboard.

## 4.4. Thiết kế tầng ngữ nghĩa

Tầng ngữ nghĩa (`sql/10_presentation_views.sql`) bắt đầu bằng `DROP SCHEMA IF EXISTS presentation CASCADE` rồi tạo lại toàn bộ, nên luôn nhất quán với dữ liệu vừa nạp. Bốn quy tắc: (1) **không tính lại** những gì Spark đã tính (Pareto, NTILE, K-Means), chỉ gắn nhãn và thêm cột dẫn xuất nhẹ; (2) **thêm cột phục vụ trình bày** — `month_date` kiểu DATE cho bộ lọc thời gian, `dim_state` với tên bang, vùng và `iso_code = 'BR-' || customer_state` cho Country Map, nhãn tiếng Việt, tên nghiệp vụ cho 4 cụm K-Means; (3) **giữ quy tắc bàn giao** — khung 2017-01 → 2018-08, đơn hợp lệ, đếm `customer_unique_id`, review chỉ ở cấp đơn; (4) **mã hoá gợi ý quyết định** thành dữ liệu (số vi phạm, lý do, mức ĐỎ/VÀNG, hành động).

Các view được nhóm theo chủ đề: **xu hướng & tra cứu đơn** (`v_kpi_monthly`, `v_kpi_overview`, `v_orders`, `v_all_orders` gồm toàn bộ 99.441 đơn mọi trạng thái), **danh mục** (`v_category_pareto`, `v_category_seasonality` có fallback 2018 cho đủ 74 danh mục, `v_category_monthly`, `v_sales_items` 111.752 dòng), **địa lý** (`v_state_logistics`, `v_insight_distance`), **khách hàng** (`v_rfm_customers` 94.983 khách, `v_rfm_segments`, `v_cluster_profile`, `v_repeat_*`), **người bán** (`v_seller_pareto`, `v_seller_watchlist`), **giao hàng – thanh toán** (`v_late_vs_review`, `v_delay_vs_review`, `v_payment_mix`), **quyết định** (`v_decision_hints`) và **nguồn gốc dữ liệu** (`v_load_log`). Danh mục đầy đủ ở Phụ lục D.

**Hai lớp dữ liệu cho bộ lọc.** Bảng Analytics có grain cố định (`category_pareto` không có tháng, `kpi_monthly` không có bang) nên không lọc chéo được. Lớp **cấp đơn/sản phẩm** (`v_orders`, `v_sales_items`, `v_category_monthly` từ gold) phục vụ thẻ KPI và xu hướng cần lọc tự do theo tháng × bang × danh mục × PTTT; lớp **insight** (view trên `analytics.*`) phục vụ kết quả phân tích toàn kỳ như Pareto, RFM, watchlist. Ví dụ: `AVG(late_flag)` trên `v_orders` cho tỷ lệ trễ đúng định nghĩa trên mọi tổ hợp bộ lọc, thay vì trung bình các tỷ lệ tháng.

## 4.5. Thiết kế dashboard và giao diện với Decision/Action

Dashboard "Thương mại điện tử Olist · Phân tích → Trình bày" (trạng thái `Published`) gồm **tám tab** (**50 biểu đồ**, 53 thành phần kể cả 3 khối markdown) theo sáu chủ đề của Analytics, một tab quyết định và một tab tra cứu chi tiết toàn sàn; mỗi tab theo mẫu "tổng quan → chi tiết" (thẻ KPI → biểu đồ → bảng). Toàn bộ tên tab, chart, bộ lọc, nhãn cột và metric là tiếng Việt (đặt trong `build_dashboard.py`); số hiển thị theo định dạng Việt Nam (13.494.400,74).

Bảng: Thiết kế dashboard 8 tab (50 biểu đồ) theo nhóm người dùng
| Tab | Người dùng chính | Câu hỏi nghiệp vụ | Thành phần chính |
|---|---|---|---|
| 1 · Tổng quan & xu hướng (11) | Ban điều hành | Doanh thu tăng thế nào? Vận hành có theo kịp? | 6 thẻ KPI và 3 biểu đồ xu hướng lọc động (`v_orders`), MoM, bảng KPI tô màu |
| 2 · Danh mục & mùa vụ (5) | Quản lý ngành hàng | Ngành nào tạo 80% doanh thu? Mùa vụ? | Pareto top 25, heatmap mùa vụ 2017 (đủ 74 ngành), ship/doanh thu, xu hướng 6 ngành lớn, bảng tra cứu 74 danh mục |
| 3 · Địa lý & logistics (5) | Vận hành – logistics | Bang nào giao chậm, trễ nhiều, review thấp? | Country Map Brazil, bubble ngày giao vs review, % trễ theo bang, band khoảng cách, bảng 27 bang |
| 4 · Khách hàng & RFM (10) | CRM – marketing | Bao nhiêu khách quay lại? Chăm sóc phân khúc nào? | 4 thẻ, donut RFM, cụm K-Means và 2 bảng hồ sơ RFM/cụm lọc động (`v_rfm_customers`), top 10 danh mục/bang lặp |
| 5 · Người bán (8) | Quản lý người bán | Ai tạo 80% doanh thu? Ai lớn nhưng vận hành kém? | 4 thẻ KPI, Pareto A/B/C, bubble top 300, bảng tra cứu toàn bộ 3.053 người bán (`server_table`), bảng watchlist (153) |
| 6 · Giao trễ & thanh toán (6) | Vận hành, CSKH, tài chính | Trễ bao nhiêu ngày thì review sụt? PTTT ra sao? | 5 biểu đồ lọc động (`v_orders`: review trễ vs đúng hạn, ngưỡng trễ, PTTT × kỳ góp, AOV theo kỳ, donut PTTT) & bảng cơ cấu |
| 7 · Gợi ý & nguồn dữ liệu (4) | Ban điều hành, nhóm Decision | Cần làm gì trước? Dữ liệu nạp lúc nào? | Bảng 7 luật (`v_decision_hints`), nhật ký nạp (`v_load_log`) kèm 2 khối markdown giải thích |
| 8 · Tra cứu dữ liệu (4) | Quản trị, vận hành, CSKH | Chi tiết đơn hàng, dòng sản phẩm hay khách hàng cụ thể? | 3 bảng `server_table` phân trang máy chủ: 99.441 đơn (`v_all_orders`), 111.752 dòng hàng (`v_sales_items`), 94.983 khách RFM (`v_rfm_customers`) |

**Bộ lọc native, đồng bộ động và lọc chéo an toàn.** Dashboard cấu hình **8 bộ lọc native** — Khoảng thời gian (`month_date` / `purchase_date`), Bang khách hàng (`customer_state`, lọc phân cấp *cascading* `Vùng → Bang` qua `cascadeParentIds`), Vùng (`region`), Danh mục (`category`), Phân khúc RFM (`rfm_segment`), Phương thức thanh toán (`main_payment_type`), Bang người bán (`seller_state`) và **`Tháng (chọn nhanh)`** (`NATIVE_FILTER-08monthlabel` trên cột `v_kpi_monthly.month_label`, 2017-01 → 2018-08, phủ 19 biểu đồ thuộc 4 tab để người dùng chọn nhanh theo tháng). Phạm vi từng bộ lọc được `build_filters()` tính tự động theo cột hiện diện trong dataset; kết hợp việc chuyển các biểu đồ xu hướng Tab 1 (`trend_big`, `trend_rev_orders`, `trend_late_review`), bảng hồ sơ Tab 4 (`rfm_seg_table`, `cluster_table`) và các biểu đồ giao trễ – thanh toán Tab 6 (`rev_late`, `rev_delay`, `pay_mix`, `pay_aov`, `pay_pie`) sang truy vấn động trên `v_orders` và `v_rfm_customers`, giúp thẻ KPI và biểu đồ cập nhật đồng bộ khi lọc theo Bang, Vùng, PTTT hay Tháng. Đồng thời, `build_chart_configuration()` sinh `chart_configuration` cho từng biểu đồ để thực hiện **cross-filter an toàn**: chỉ cho phép lọc chéo tới các biểu đồ đích có cùng cột chiều phân tích và tắt phát cross-filter ở thẻ KPI, `country_map` và bảng `raw`, loại bỏ lỗi thiếu cột khi bấm chọn trực tiếp trên biểu đồ. Các biểu đồ danh mục ở Tab 2 đã gỡ bỏ bẫy lọc cứng `revenue_rank <= N` (vốn làm rỗng kết quả khi lọc danh mục hạng thấp) và bổ sung fallback 2018 cho `v_category_seasonality` để toàn bộ 74 danh mục đều tra cứu được.

**Neo khoảng thời gian theo dữ liệu (Data-Anchored Time Range).** Vì dữ liệu giao dịch Olist chỉ nằm trong giai đoạn **`2017-01-01 → 2018-08-29`** (`OLIST_DATA_MIN = 2017-01-01`, `OLIST_DATA_MAX = 2018-08-30` loại trừ cận trên), các tùy chọn tương đối mặc định của bộ lọc `Khoảng thời gian` trong Superset (*Ngày qua* / `Last day`, *Tuần qua* / `Last week`, *Tháng qua* / `Last month`, *Quý qua* / `Last quarter`, *Năm qua* / `Last year`) hoặc các mốc ngày ngoài phạm vi trước đây đều giải nghĩa quanh năm đồng hồ hiện tại (`2026`), dẫn tới thông báo `"Không có dữ liệu"` / `"Truy vấn không trả về kết quả nào"`. Để khắc phục ở mức cấu hình nền tảng, `FLASK_APP_MUTATOR` trong `superset/superset_config.py` vá `get_since_until` (trên `superset.utils.date_parser` và các module gọi lại khi chạy) để mọi khoảng thời gian nằm hoàn toàn ngoài `[2017-01-01, 2018-08-30)` được neo về cuối tập dữ liệu (`2018-08-30`) và giữ nguyên độ dài cửa sổ (ví dụ *Ngày qua* → `2018-08-29..30`, *Tuần qua* → `2018-08-23..30`, *Tháng qua* giữ trọn 1 tháng tới `2018-08-30`), trong khi các khoảng có giao với `[2017-01-01, 2018-08-30)` vẫn giữ nguyên. Song song, `ExploreMixin.get_time_filter` căn `start_dttm` về ngày đầu tháng (`day=1`) khi lọc cột tổng hợp tháng (`month_date` trên `v_kpi_monthly` / `v_category_monthly`) để các cửa sổ ngắn hơn một tháng (*Ngày qua*, *Tuần qua*) vẫn khớp bản ghi tháng thay vì trả về biểu đồ trống.

**Quản trị Superset & SQL Lab.** Ngoài dashboard chính, `build_dashboard.py` đăng ký đầy đủ **47 tập dữ liệu** (23 view `presentation.*`, 7 bảng `gold.*`, 17 bảng `analytics.*`) và đồng bộ **6 truy vấn mẫu đã lưu (`SAVED_QUERIES`)** trong SQL Lab (tra cứu đơn hàng `v_all_orders`, khách hàng VIP/At Risk `v_rfm_customers`, watchlist người bán `v_seller_watchlist`, dòng sản phẩm & khoảng cách `v_sales_items`, tổng hợp 27 bang `v_state_logistics`, 7 gợi ý quyết định `v_decision_hints`). Trong `superset_config.py`, nhóm bật các cờ `ALLOW_ADHOC_SUBQUERY`, `DRILL_BY`, `DRILL_TO_DETAIL` và `ALLOW_FULL_CSV_EXPORT` để người dùng phân tích đào sâu và xuất CSV đầy đủ khi cần. Màu nổi bật chỉ dành cho ngoại lệ (tháng Black Friday, ô review < 4, trễ > 10%); không dùng biểu đồ tròn cho 74 danh mục hay 27 bang.

**Giao diện với Decision/Action.** View `v_decision_hints` có mỗi dòng là một luật: ưu tiên, mức độ, chủ đề, tín hiệu, giá trị hiện tại, ngưỡng, hành động và view nguồn. Giá trị được tính lại mỗi lần truy vấn nên luật tự cập nhật khi dữ liệu được nạp lại.

Bảng: Bảy luật gợi ý quyết định trong v_decision_hints
| # | Mức | Chủ đề | Tín hiệu / ngưỡng | Hành động khuyến nghị |
|---|---|---|---|---|
| 1 | CAO | Người bán | Top 10% doanh thu vi phạm ≥ 2 tiêu chí (review < 4, giao > 15 ngày, trễ > 10%): 75/153 | Cảnh cáo, giảm hiển thị, kế hoạch SLA 30 ngày |
| 2 | CAO | Giao hàng | Review đúng hạn 4,29 vs trễ 2,56 (chênh > 1 sao) | Cảnh báo người bán khi đơn trễ 1–3 ngày |
| 3 | CAO | Vận hành | Tháng trễ > 15%: 03/2018 (21,36%), 02/2018 (15,99%) | Tăng năng lực vận chuyển trước cao điểm |
| 4 | TRUNG BÌNH | Địa lý | 9 bang trễ > 10% và review < 4 | Kho/người bán vùng; báo ngày giao thực tế |
| 5 | TRUNG BÌNH | Danh mục | Ngành > 100k BRL có phí ship > 20% doanh thu | Không free-ship đại trà |
| 6 | TRUNG BÌNH | Khách hàng | 1.961 khách At Risk | Win-back có mục tiêu |
| 7 | THẤP | Người bán | 17,65% người bán tạo 80% doanh thu | Account manager cho nhóm A |

## 4.6. Lựa chọn công nghệ và lý do

Bảng: Công nghệ sử dụng, vai trò và lý do lựa chọn
| Công nghệ | Vai trò trong kiến trúc | Lý do chọn |
|---|---|---|
| Parquet + pyarrow | Định dạng nhận từ Analytics; đọc cả thư mục phân vùng Hive | Giữ kiểu Spark (decimal, date); không cần Spark để đọc bảng đã cô đọng |
| Python loader + psycopg 3 (`COPY`) trong `python:3.12-slim` | Tạo bảng đúng kiểu, nạp hàng loạt, PK/index, `load_log` | `COPY` nhanh hơn INSERT nhiều lần; máy Windows không cần cài Python; chạy lại được |
| Neon Postgres 18 (serverless) | Serving layer: `analytics`, `gold`, `presentation` | SQL chuẩn, tách compute/storage, scale-to-zero, chia sẻ qua Internet + TLS, không phải tự vận hành |
| View SQL | Semantic layer, luật cảnh báo | KPI định nghĩa một nơi, có version control, dùng chung cho dashboard và Decision |
| Apache Superset 4.1.2 (Docker, 4 worker) | Dashboard, chart, native filter, cache | Mã nguồn mở, REST API để dựng dashboard bằng mã, Country Map Brazil |
| Postgres 16 (`superset-db`) | Metadata của Superset | SQLite khoá ghi toàn cục khiến chart tải song song phải xếp hàng |
| Playwright (Chromium headless) | Chụp ảnh, đo thời gian tải dashboard và từng chart | Tự động, nhất quán, chạy lại được |
| nginx 1.27 & `web-api` (`scripts/web_lookup_api.py`) | Cổng thông tin & Tra cứu toàn sàn (`:8090/#tra-cuu`, proxy `/api/` → `:8091`) | Giao diện nhẹ, `web-api` lập chỉ mục 505.592 dòng Parquet trong RAM để tìm không dấu và drill-down tức thì |

**Vì sao Superset?** So với Power BI/Tableau (thương mại, tệp nhị phân khó quản lý phiên bản), Grafana (mạnh về chuỗi thời gian giám sát, yếu với Pareto/xếp hạng) và Metabase (ít loại biểu đồ), Superset chạy bằng Docker, kết nối thẳng Postgres và cho phép **dựng dashboard bằng mã** — then chốt cho yêu cầu tái lập. **Vì sao Neon?** Postgres cục bộ không chia sẻ được cho nhóm, giảng viên và giai đoạn sau; ClickHouse chỉ phát huy ở hàng tỷ dòng chi tiết; DuckDB không có máy chủ phục vụ đồng thời. Neon cho Postgres chuẩn, được quản lý, khớp tải không đều của dashboard. Cấu hình chi tiết (Compose, `superset_config.py`) ở Phụ lục F.
