# 7. Kết quả demo

## 7.1. Luồng demo từ đầu vào đến đầu ra

1. **Đầu vào:** `data/analytics/` ({{var:n_tables}} bảng) và `data/gold/` (7 bảng) — Parquet do nhóm Analytics bàn giao.
2. **Nạp:** `docker compose run --rm tools python loader/load_to_neon.py` — log từng bảng, dòng tổng, `analytics.load_log` có `run_id` mới; các view được tạo lại.
3. **Kiểm chứng:** `validate.py` — {{var:val_rows_ok}} bảng khớp số dòng, {{var:val_anchor_ok}} số neo "ĐẠT".
4. **Dashboard & SQL Lab:** `docker compose up -d superset-db superset` rồi `build_dashboard.py` — mở `http://localhost:8088/superset/dashboard/olist-presentation/`, đi qua **8 tab (50 biểu đồ)**, áp dụng **8 bộ lọc native** (gồm `Tháng (chọn nhanh)` và cascading `Vùng → Bang`), kiểm tra cross-filter và mở 6 truy vấn mẫu trong SQL Lab.
5. **Đầu ra cho Decision/Action:** truy vấn `v_decision_hints` và `v_seller_watchlist` (Mục 7.4).
6. **Cổng Web & Tra cứu toàn sàn:** `docker compose up -d web-api web` — mở `http://localhost:8090` và khu vực `#tra-cuu` (Mục 7.5).

Các ảnh dưới đây được Playwright chụp tự động từ hệ thống đang chạy với giao diện Superset tiếng Việt và theme Olist Insight (toàn bộ 7 tab phân tích và 6 kịch bản lọc ở `evidence/`; một số tab ở Phụ lục E); để dễ đọc, báo cáo cắt phần chính của mỗi ảnh. Các tính năng mở rộng ở Tab 8, SQL Lab và cổng tra cứu toàn sàn được trình bày ở Mục 7.5–7.6.

## 7.2. Dashboard và nội dung phân tích

{{shot:evidence/dashboard_tab1_tong_quan_xu_huong.png|270,170,1590,1200|Tab 1 "Tổng quan & xu hướng": 6 thẻ KPI khung 2017-01 → 2018-08, doanh thu tháng gần nhất, doanh thu & số đơn theo tháng, % trễ vs review, MoM|h=10}}

**Tổng quan.** Sáu thẻ KPI tính trên `v_orders`: doanh thu 13.449.530 BRL, 97.905 đơn hợp lệ, 94.703 khách, AOV 160,19 BRL, tỷ lệ trễ 8,13%, review 4,12. Doanh thu tăng từ ~120 nghìn BRL (01/2017) lên đỉnh **1.003.862 BRL vào 11/2017** (Black Friday, MoM +52,06%). Thông điệp cho ban điều hành: **bán nhiều không đồng nghĩa vận hành tốt** — 11/2017 trễ 14,31%, review 3,95; 03/2018 trễ 21,36%, review 3,76; trong khi 04–05/2018 doanh thu gần bằng đỉnh mà trễ chỉ 5–8%.

**Danh mục & người bán (Tab 2, Tab 5) và tra cứu toàn sàn (Tab 8).** Ở Tab 2, `health_beauty` chiếm 9,30%, `watches_gifts` 8,88%, `bed_bath_table` 7,70% doanh thu; 17 danh mục lớn nhất chiếm 79,7% — "đuôi dài" của sàn đa ngành; mọi ngành lớn đạt đỉnh tháng 11 nên tồn kho và quảng cáo cần dồn vào quý IV. Nhờ gỡ bỏ bẫy lọc cứng `revenue_rank <= N` và bổ sung bảng tra cứu đầy đủ **74 danh mục** cùng fallback 2018 cho heatmap, người dùng lọc được cả những danh mục ngách. Tương tự, Tab 5 bổ sung bảng `server_table` tra cứu toàn bộ **3.053 người bán** (tìm theo `seller_id`, thành phố, bang) bên cạnh danh sách cảnh báo 153 người bán. Trên **Tab 8 (Tra cứu dữ liệu)**, ba bảng phân trang phía máy chủ (`server_table`, mỗi trang 15 dòng) cho phép tra cứu trực tiếp 100% bản ghi trên Neon Postgres: **99.441 đơn hàng** (`v_all_orders`, gồm cả đơn huỷ/chưa giao), **111.752 dòng sản phẩm** (`v_sales_items`) và **94.983 khách hàng RFM** (`v_rfm_customers`), đồng bộ với thanh bộ lọc native và 6 truy vấn mẫu trong SQL Lab.

{{shot:evidence/dashboard_tab3_dia_ly_logistics.png|270,170,1590,760|Tab 3 "Địa lý & logistics": bản đồ doanh thu theo bang và quan hệ ngày giao – review (kích thước = doanh thu)|h=7}}

**Địa lý.** SP chiếm 38,27% doanh thu, giao 8,7 ngày, trễ 5,89%, review 4,21 — góc "nhanh và hài lòng" vì gần người bán; BA (19,3 ngày, trễ 14,04%, review 3,88) và RJ (15,2 ngày, 13,47%, 3,91) ở góc ngược lại dù giá trị đơn cao hơn. Từ 0–200 km lên trên 1.000 km, phí ship tăng 12,66 → 31,65 BRL, ngày giao 7,0 → 19,0, tỷ lệ trễ 6,34% → 11,69% — ưu tiên kho/người bán theo vùng.

**Khách hàng (tab 4).** 96,96% khách chỉ mua một lần; 2.887 khách (3,04%) mua lại, chi trọn đời 308 so với 161 BRL. Phân khúc theo luật: 251 Champions, 675 Loyal, 1.961 At Risk; K-Means tự tách đúng 2.887 khách mua lại thành một cụm. **Giao trễ (tab 6).** Đơn trễ 2,56 sao so với 4,29; trễ 1–3 ngày còn 3,29 sao, trễ 4–7 ngày còn 2,10 sao với 58,6% một sao — căn cứ cho luật "can thiệp trước mốc 4 ngày".

{{shot:evidence/filter_tab1_thoi_gian_2018_bang_SP.png|0,50,1600,790|Bộ lọc native: khoảng thời gian 2018 + bang SP — thẻ KPI và biểu đồ tháng chỉ còn 8 tháng 2018 của bang SP (doanh thu 2.960.326 BRL, 23.598 đơn, trễ 6,82%)|h=7}}

## 7.3. Cảnh báo người bán và gợi ý quyết định

{{shot:evidence/watchlist_seller_canh_bao.png||Tab 5 "Người bán": bảng "Người bán cần theo dõi (watchlist)" – 153 người bán (số vi phạm, lý do, mức ĐỎ/VÀNG, hành động đề xuất)|h=6.5}}

Chỉ 539/3.053 người bán (17,65%) tạo 80% doanh thu. Bảng watchlist liệt kê 153 người bán thuộc top 10% doanh thu nhưng vận hành kém; 75 người ở mức ĐỎ (vi phạm ≥ 2 tiêu chí) kèm hành động "cảnh cáo + giảm hiển thị; yêu cầu kế hoạch SLA 30 ngày". Ví dụ người bán `b1b39487…` (SP): review 1,81, giao 23,4 ngày, trễ 64,29%.

{{shot:evidence/watchlist_goi_y_quyet_dinh.png||Tab 7: bảng "Gợi ý quyết định (luật + ngưỡng + hành động)" — luật, giá trị hiện tại, ngưỡng và hành động (nguồn v_decision_hints)|h=6.5}}

## 7.4. Đầu ra cho giai đoạn Decision/Action

Giai đoạn sau chỉ cần hai truy vấn để lấy toàn bộ đầu vào:

```sql
SELECT priority, severity, topic, signal, metric_value, threshold, action, source
FROM   presentation.v_decision_hints ORDER BY priority;          -- 7 luật

SELECT seller_id, seller_state, revenue, violations, reasons, recommended_action
FROM   presentation.v_seller_watchlist
WHERE  alert_level = 'ĐỎ' ORDER BY revenue DESC;   -- 75 người bán
```

Kết quả là dữ liệu có cấu trúc mà một rule engine có thể chuyển thành email/Telegram cảnh báo hoặc kích hoạt chăm sóc khách hàng khi đơn có nguy cơ trễ ≥ 4 ngày. Dashboard phục vụ con người, view phục vụ máy — hai kênh dùng chung một tầng ngữ nghĩa nên không mâu thuẫn số liệu.

## 7.5. Cổng Web & Tra cứu toàn sàn (`:8090/#tra-cuu`)

Cổng thông tin tại `http://localhost:8090` (service `web` + `web-api`) được nâng cấp từ trang giới thiệu tĩnh thành **Cổng Trình bày & Tra cứu Dữ liệu Toàn sàn Olist Insight**:

- **Phần giới thiệu & *live replay*:** giữ nguyên biểu đồ phát lại doanh thu và số đơn 20 tháng (2017-01 → 2018-08) từ `v_kpi_monthly` kèm 5 thẻ KPI cập nhật theo tháng, huy hiệu kiểm chứng (19/19 số neo, 23/23 bảng), insight thật (top danh mục, bang, phân khúc RFM, cảnh báo từ `v_decision_hints` có thể bấm để tra cứu ngay) và nút mở dashboard Superset — đọc từ `web/data/kpi.json` do `export_landing_kpi.py` xuất từ Neon.
- **Công cụ tra cứu toàn sàn (`#tra-cuu`) qua `web-api`:** khi khởi động, `scripts/web_lookup_api.py` (cổng nội bộ 8091, reverse proxy `/api/` qua nginx) nạp và lập chỉ mục **505.592 dòng Parquet** trong RAM, cung cấp tìm kiếm không phân biệt dấu tiếng Việt/Anh (`sức khoẻ`, `sao paulo`, `ĐỎ`, `giao trễ`, `2017-11`, `boleto`, mã đơn/khách/seller/sản phẩm) trên 9 nhóm tab (Tất cả, Đơn hàng, Khách hàng RFM, Người bán, Sản phẩm, 74 Danh mục, 27 Bang, KPI Tháng, 7 Luật cảnh báo) kèm phân trang máy chủ.
- **Hộp thoại đào sâu đa cấp (*multi-level drill-down modal*):** khi bấm "Chi tiết" ở bất kỳ kết quả nào (hoặc bấm vào thẻ insight phía trên), API `/api/detail` trả về hồ sơ đầy đủ và các thực thể liên quan để người dùng bấm liên kết qua lại (Đơn hàng ↔ Khách hàng RFM ↔ Sản phẩm ↔ Người bán ↔ Danh mục ↔ Bang) kèm nút quay lại lịch sử xem (*breadcrumb*) và liên kết mở Superset.

{{shot:evidence/landing_page_desktop.png|0,0,1440,1000|Cổng web Olist Insight tại cổng 8090 (1440 px): hero với biểu đồ live replay doanh thu/đơn hàng và thẻ KPI từ web/data/kpi.json|h=9}}

## 7.6. Kịch bản Demo & Kiểm chứng

Để trình diễn và kiểm chứng toàn bộ hệ thống sau khi nâng cấp, nhóm thực hiện kịch bản bốn bước trong thời gian ~5 phút:

1. **Kiểm chứng dữ liệu & QA tự động:** chạy `docker compose run --rm tools python loader/validate.py` xác nhận **23/23 bảng** khớp số dòng Parquet ↔ Neon và **19/19 số neo** đạt; chạy `scripts\qa_run.ps1` xác nhận **{{var:qa_pass}}/{{var:qa_total}} ca QA PASS** (không lỗi console, không chồng chữ KPI ở 1440/1280 px, kiểm tra đủ 8 tab và 50 chart trong gói export).
2. **Demo lọc động, cascading & tra cứu trên Superset (`:8088`):** tại Tab 1 dùng `Tháng (chọn nhanh)` (`month_label`) hoặc `Khoảng thời gian = 2018` + `Vùng = Sudeste` → bộ lọc `Bang khách hàng` tự thu hẹp còn 4 bang Sudeste (*cascading*), chọn `SP`: cả 6 thẻ KPI và 3 biểu đồ xu hướng Tab 1 (`v_orders`) cập nhật đồng bộ (doanh thu 2.960.326 BRL / 23.598 đơn); khi chọn thử các mốc tương đối như *Ngày qua*, *Tuần qua*, *Tháng qua*, *Quý qua*, *Năm qua* trong `Khoảng thời gian`, cơ chế *Data-Anchored Time Range* tự neo về cuối tập dữ liệu (`2018-08-30`, ví dụ *Tuần qua* → `2018-08-23..30`, *Ngày qua* → `2018-08-29..30`) và căn `month_date` về đầu tháng nên cả biểu đồ đơn lẫn biểu đồ tháng (`v_kpi_monthly`, `v_category_monthly`) đều hiển thị đúng số liệu thay vì `"Không có dữ liệu"`; sang Tab 4 các thẻ KPI và bảng RFM/cụm (`v_rfm_customers`) cập nhật theo bang/phân khúc; sang Tab 6 toàn bộ 5 biểu đồ giao trễ & PTTT (`v_orders`) cập nhật theo SP; sang Tab 2 tìm thử một danh mục nhỏ trong bảng 74 danh mục và xem heatmap không bị rỗng; sang Tab 5 lọc bảng 3.053 người bán và kiểm watchlist mức ĐỎ; sang **Tab 8** gõ mã đơn hoặc `boleto` vào ô tìm kiếm của bảng 99.441 đơn (`v_all_orders`).
3. **Demo quản trị & SQL Lab:** mở danh sách tập dữ liệu xác nhận đủ **47 dataset** (`presentation.*`, `gold.*`, `analytics.*`); mở SQL Lab chạy một trong **6 truy vấn mẫu đã lưu** (ví dụ tra cứu 153 người bán vi phạm SLA hoặc 7 gợi ý quyết định) và thử tính năng `DRILL_BY` / `ALLOW_FULL_CSV_EXPORT`.
4. **Demo tra cứu tức thì trên Cổng Web (`:8090/#tra-cuu`):** nhập từ khoá tiếng Việt không dấu hoặc có dấu (như `ĐỎ`, `giao tre`, `health_beauty`, `SP`), chuyển giữa các tab thực thể và bấm mở **drill-down modal** để lần theo chuỗi *Luật cảnh báo → Người bán mức ĐỎ → Đơn hàng giao trễ → Khách hàng RFM*.
