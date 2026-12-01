(() => {
  "use strict";

  const MS_PER_MONTH = 850;
  const HOLD_MS = 3500;
  const NS = "http://www.w3.org/2000/svg";
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const $ = (id) => document.getElementById(id);
  const nf = (d = 0) => new Intl.NumberFormat("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const fmtInt = (v) => (v == null || !isFinite(v) ? "–" : nf(0).format(Math.round(v)));
  const fmtBrl = (v) => (v == null || !isFinite(v) ? "–" : "R$ " + nf(2).format(v));
  const fmtMoney = (v) => {
    if (v == null || !isFinite(v)) return "–";
    if (Math.abs(v) >= 1e6) return "R$ " + nf(2).format(v / 1e6) + " tr";
    if (Math.abs(v) >= 1e3) return "R$ " + nf(1).format(v / 1e3) + " N";
    return "R$ " + nf(2).format(v);
  };
  const monthVi = (m) => {
    if (!m || !m.includes("-")) return String(m || "–");
    const [y, mm] = m.split("-");
    return `Tháng ${Number(mm)}/${y}`;
  };
  const monthShort = (m) => {
    const [y, mm] = m.split("-");
    return `${mm}/${y.slice(2)}`;
  };
  const shortId = (s, n = 8) => (!s ? "–" : s.length > n ? s.slice(0, n) + "…" : s);
  const el = (tag, attrs = {}, parent) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (parent) parent.appendChild(n);
    return n;
  };
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  const normStr = (s) =>
    String(s ?? "")
      .replace(/đ/g, "d")
      .replace(/Đ/g, "d")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();

  const ENTITY_LABELS = {
    order: "Đơn hàng",
    customer: "Khách RFM",
    seller: "Người bán",
    item: "Sản phẩm",
    category: "Danh mục",
    state: "Bang",
    month: "KPI Tháng",
    hint: "Luật cảnh báo",
  };

  const CATEGORY_VI = {
    health_beauty: "Sức khoẻ & làm đẹp",
    watches_gifts: "Đồng hồ & quà tặng",
    bed_bath_table: "Chăn ga gối & bàn ăn",
    sports_leisure: "Thể thao & giải trí",
    computers_accessories: "Máy tính & phụ kiện",
    furniture_decor: "Nội thất & trang trí",
    housewares: "Đồ gia dụng nhà bếp",
    auto: "Ô tô & phụ tùng",
    garden_tools: "Làm vườn & dụng cụ",
    cool_stuff: "Đồ độc lạ & sáng tạo",
    telephony: "Điện thoại di động",
    toys: "Đồ chơi",
    baby: "Mẹ & bé",
    perfumery: "Nước hoa",
    art: "Nghệ thuật & tranh",
    electronics: "Thiết bị điện tử",
    stationery: "Văn phòng phẩm",
    pet_shop: "Thú cưng & phụ kiện",
    office_furniture: "Nội thất văn phòng",
    consoles_games: "Máy chơi game & console",
    luggage_accessories: "Vali & phụ kiện du lịch",
    small_appliances: "Thiết bị gia dụng nhỏ",
    musical_instruments: "Nhạc cụ",
    books_general_interest: "Sách tổng hợp",
    fashion_bags_accessories: "Túi xách & phụ kiện",
  };
  const catVi = (c) => CATEGORY_VI[c] || String(c || "").replace(/_/g, " ");

  const HINT_DRILL = {
    1: { type: "sellers", q: "ĐỎ" },
    2: { type: "orders", q: "giao trễ" },
    3: { type: "months", q: "trễ > 15%" },
    4: { type: "states", q: "cảnh báo bang" },
    5: { type: "categories", q: "ship cao" },
    6: { type: "customers", q: "At Risk" },
    7: { type: "sellers", q: "nhóm A" },
  };

  let kpiData = null;

  fetch("data/kpi.json", { cache: "no-cache" })
    .then((r) => {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    })
    .then(init)
    .catch((e) => {
      $("ticker").textContent =
        "Không tải được data/kpi.json (" + e.message + "). Chạy scripts/export_landing_kpi.py rồi tải lại.";
    });

  function init(d) {
    kpiData = d;
    fillStatic(d);
    fillInsights(d);
    startReplay(d.monthly);
    initLookup(d);
  }

  /* ---------- Số liệu tĩnh: hero, badge, feature ---------- */
  function fillStatic(d) {
    const q = d.quality,
      p = d.performance,
      load = d.load || {},
      inv = d.inventory;
    const facts = $("hero-facts");
    facts.querySelector('[data-k="rows"]').textContent = fmtInt(load.rows || 0);
    facts.querySelector('[data-k="anchors"]').textContent = `${q.anchors_passed}/${q.anchors_total}`;
    facts.querySelector('[data-k="server_ms"]').textContent = nf(2).format(p.query_server_median_ms) + " ms";
    if ($("lookup-total-rows") && load.rows) $("lookup-total-rows").textContent = fmtInt(load.rows);
    $("b-anchors").textContent = `${q.anchors_passed}/${q.anchors_total}`;
    $("b-tables").textContent = `${q.tables_matched}/${q.tables_total}`;
    $("f-load").textContent = `${load.tables} bảng · ${fmtInt(load.rows)} dòng · ${nf(1).format(load.parquet_bytes / 1048576)} MB Parquet`;
    $("f-inv").textContent = `${inv.tables} bảng · ${inv.views} view trên Neon`;
    $("f-hints").textContent = `${d.decision_hints.length} luật · ${d.watchlist.red}/${d.watchlist.sellers} seller mức ĐỎ`;
    const s = p.scale,
      first = s[0],
      last = s[s.length - 1];
    if (first && last) {
      $("f-scale").textContent = `×${last.factor}: ${nf(0).format(first.raw_month_category_ms)} → ${nf(0).format(last.raw_month_category_ms)} ms thô · ${nf(1).format(last.preaggregated_view_ms)} ms view`;
    }
    if ($("v-tables")) $("v-tables").textContent = `${q.tables_matched}/${q.tables_total} bảng khớp Parquet`;
    if ($("v-anchors")) $("v-anchors").textContent = `${q.anchors_passed}/${q.anchors_total} số neo ĐẠT`;
    if ($("v-scale") && first && last) {
      $("v-scale").textContent = `${nf(0).format(first.raw_month_category_ms)} → ${nf(0).format(last.raw_month_category_ms)} ms thô · ${nf(1).format(last.preaggregated_view_ms)} ms view`;
    }
    if ($("v-latency") && p.query_server_median_ms != null) {
      $("v-latency").textContent = `${nf(2).format(p.query_server_median_ms)} ms server · ${nf(1).format(p.query_client_median_ms)} ms client`;
    }
    const gen = new Date(d.generated_at).toLocaleString("vi-VN", { dateStyle: "medium", timeStyle: "short" });
    $("gen-at").textContent = gen;
    $("foot-gen").textContent = gen;
    const m = d.monthly;
    $("range").textContent = `${m[0].month} → ${m[m.length - 1].month}`;
  }

  /* ---------- Insight (Tương tác bấm để tra cứu) ---------- */
  function fillInsights(d) {
    const cats = d.top_categories,
      maxC = cats[0].revenue;
    $("ins-cat").innerHTML = cats
      .map(
        (c) =>
          `<li data-q="${esc(c.category)}" data-type="all" title="Bấm để tra cứu danh mục ${esc(c.category)}">
            <span class="lbl">${esc(catVi(c.category))} <small style="color:var(--muted)">(${esc(c.category)})</small></span>
            <span class="val">${fmtMoney(c.revenue)} · ${nf(1).format(c.revenue_share_pct)}%</span>
            <span class="trk"><span class="fill" data-w="${((100 * c.revenue) / maxC).toFixed(1)}"></span></span>
          </li>`
      )
      .join("");

    const st = d.top_states,
      maxS = st[0].revenue;
    $("ins-state").innerHTML = st
      .map((s) => {
        const warn = s.late_delivery_pct > 10 ? " warn" : "";
        return `<li data-q="${esc(s.customer_state)}" data-type="all" title="Bấm để tra cứu bang ${esc(s.state_name)}">
          <span class="lbl">${esc(s.customer_state)} · ${esc(s.state_name)}</span>
          <span class="val">${nf(1).format(s.revenue_share_pct)}% DT · trễ ${nf(1).format(s.late_delivery_pct)}% · ★ ${nf(2).format(s.avg_review_score)}</span>
          <span class="trk"><span class="fill${warn}" data-w="${((100 * s.revenue) / maxS).toFixed(1)}"></span></span>
        </li>`;
      })
      .join("");

    const colors = ["#34d399", "#22d3ee", "#f472b6", "#818cf8", "#a78bfa", "#475569"];
    const seg = d.rfm_segments;
    $("ins-rfm").innerHTML = seg
      .map(
        (s, i) =>
          `<span data-q="${esc(s.rfm_segment)}" data-type="customers" style="width:${Math.max(s.pct_customers, 0.6)}%;background:${colors[i % colors.length]}" title="Bấm lọc phân khúc ${esc(s.rfm_segment)} (${fmtInt(s.customers)} khách)"></span>`
      )
      .join("");
    $("ins-rfm-l").innerHTML = seg
      .map(
        (s, i) =>
          `<li data-q="${esc(s.rfm_segment)}" data-type="customers" title="Bấm xem danh sách khách ${esc(s.rfm_segment)}">
            <i style="background:${colors[i % colors.length]}"></i>
            <div><b>${esc(s.rfm_segment)}</b> · ${fmtInt(s.customers)} (${nf(2).format(s.pct_customers)}%)<small>${esc(s.crm_action)}</small></div>
          </li>`
      )
      .join("");

    // Hiển thị đầy đủ tất cả 7 luật cảnh báo trong decision_hints
    const hints = d.decision_hints.slice().sort((a, b) => (a.priority || 99) - (b.priority || 99));
    $("ins-hints").innerHTML = hints
      .map((h) => {
        const sevCls = h.severity === "CAO" ? "cao" : h.severity === "TRUNG BÌNH" ? "tb" : "thap";
        const drill = HINT_DRILL[h.priority] || { type: "hints", q: String(h.topic || "") };
        return `<li data-q="${esc(drill.q)}" data-type="${esc(drill.type)}" data-hint-id="${esc(h.priority)}" title="Bấm xem các bản ghi thuộc luật ưu tiên #${esc(h.priority)}">
          <span class="sev ${sevCls}">${esc(h.severity)}</span><b>${esc(h.topic)}:</b> ${esc(h.signal)}<small>→ ${esc(h.action)}</small>
        </li>`;
      })
      .join("");

    // Gắn sự kiện click cho tất cả mục trong phần Insight -> cuộn mượt tới #tra-cuu & lọc ngay
    const bindJump = (container) => {
      if (!container) return;
      container.addEventListener("click", (ev) => {
        const item = ev.target.closest("[data-q]");
        if (!item) return;
        triggerLookup({ q: item.dataset.q, type: item.dataset.type || "all", scroll: true });
      });
    };
    bindJump($("ins-cat"));
    bindJump($("ins-state"));
    bindJump($("ins-rfm"));
    bindJump($("ins-rfm-l"));
    bindJump($("ins-hints"));

    // Sửa triệt để lỗi thanh tiến trình bị kẹt width: 0%
    const fills = document.querySelectorAll(".bars .fill");
    let shown = false;
    const show = () => {
      if (shown) return;
      shown = true;
      fills.forEach((f) => {
        f.style.width = f.dataset.w + "%";
      });
    };
    if ("IntersectionObserver" in window && !reduceMotion) {
      const io = new IntersectionObserver(
        (es) => {
          if (es.some((e) => e.isIntersecting)) {
            show();
            io.disconnect();
          }
        },
        { threshold: 0.05 }
      );
      io.observe($("insight"));
      setTimeout(show, 600);
    } else {
      show();
    }
  }

  /* ---------- Live replay chart (Không còn vùng chết hover/click) ---------- */
  function startReplay(months) {
    const svg = $("chart"),
      wrap = svg.parentElement,
      tip = $("chart-tip"),
      panel = $("live");
    const N = months.length;
    const maxRev = Math.max(...months.map((m) => m.revenue)) * 1.12;
    const maxOrd = Math.max(...months.map((m) => m.orders)) * 1.12;
    const cumRev = [],
      cumOrd = [];
    months.reduce((a, m, i) => (cumRev[i] = a + m.revenue), 0);
    months.reduce((a, m, i) => (cumOrd[i] = a + m.orders), 0);

    let W = 0,
      H = 0,
      pad,
      bw,
      bars = [],
      line,
      area,
      cursor,
      head;
    let progress = reduceMotion ? N : 0,
      playing = !reduceMotion,
      last = 0,
      holdUntil = 0,
      lastShown = -1;

    const x = (i) => pad.l + (i + 0.5) * ((W - pad.l - pad.r) / N);
    const yRev = (v) => H - pad.b - (v / maxRev) * (H - pad.t - pad.b);
    const yOrd = (v) => H - pad.b - (v / maxOrd) * (H - pad.t - pad.b);

    function build() {
      W = Math.max(wrap.clientWidth, 280);
      H = wrap.clientHeight;
      const narrow = W < 460;
      pad = { l: narrow ? 34 : 44, r: narrow ? 30 : 40, t: 10, b: 22 };
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
      svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
      svg.innerHTML = "";
      const defs = el("defs", {}, svg);
      const grad = (id, c1, c2, o2) => {
        const g = el("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
        el("stop", { offset: 0, "stop-color": c1 }, g);
        el("stop", { offset: 1, "stop-color": c2, "stop-opacity": o2 }, g);
      };
      grad("gBar", "#34d399", "#34d399", 0.15);
      grad("gBf", "#fbbf24", "#fbbf24", 0.2);
      grad("gArea", "#818cf8", "#818cf8", 0);

      for (let k = 0; k <= 4; k++) {
        const v = (maxRev / 1.12) * (k / 4);
        const yy = yRev(v);
        el("line", { class: "grid-l", x1: pad.l, x2: W - pad.r, y1: yy, y2: yy }, svg);
        el("text", { class: "ax", x: pad.l - 6, y: yy + 3, "text-anchor": "end" }, svg).textContent =
          nf(1).format(v / 1e6) + "tr";
        const o = (maxOrd / 1.12) * (k / 4);
        el("text", { class: "ax", x: W - pad.r + 6, y: yOrd(o) + 3 }, svg).textContent =
          o >= 1000 ? nf(1).format(o / 1000) + "N" : "0";
      }
      const step = narrow ? 4 : 3;
      months.forEach((m, i) => {
        if ((N - 1 - i) % step === 0)
          el("text", { class: "ax", x: x(i), y: H - 6, "text-anchor": "middle" }, svg).textContent = monthShort(
            m.month
          );
      });

      bw = ((W - pad.l - pad.r) / N) * 0.62;
      bars = months.map((m) =>
        el(
          "rect",
          { class: "bar" + (m.is_black_friday_month ? " bf" : ""), x: 0, y: H - pad.b, width: bw, height: 0, rx: 3 },
          svg
        )
      );
      area = el("path", { class: "area" }, svg);
      line = el("path", { class: "line" }, svg);
      cursor = el("line", { class: "cursor", y1: pad.t, y2: H - pad.b }, svg);
      head = el("circle", { class: "head", r: 4.5 }, svg);
      const cw = (W - pad.l - pad.r) / N;
      months.forEach((m, i) => {
        const r = el("rect", { class: "hit", x: pad.l + i * cw, y: pad.t, width: cw, height: H - pad.t - pad.b }, svg);
        r.addEventListener("pointerenter", () => {
          bars[i].classList.add("hovered");
          showTip(i);
        });
        r.addEventListener("pointerleave", () => {
          bars[i].classList.remove("hovered");
          tip.hidden = true;
        });
        r.addEventListener("click", () => {
          openDetail("month", m.month);
        });
      });
      lastShown = -1;
      draw();
    }

    function showTip(i) {
      const m = months[i];
      tip.innerHTML = `<b>${monthVi(m.month)}</b>${m.is_black_friday_month ? " · Black Friday" : ""}<br>Doanh thu ${fmtMoney(m.revenue)} · ${fmtInt(m.orders)} đơn<br>Trễ ${nf(2).format(m.late_delivery_pct)}% · ★ ${nf(2).format(m.avg_review_score)} · <span style="color:#a5b4fc">Bấm xem chi tiết</span>`;
      const pctX = Math.min(Math.max((x(i) / W) * 100, 14), 86);
      const pctY = Math.min(Math.max((yRev(m.revenue) / H) * 100, 26), 84);
      tip.style.left = `${pctX}%`;
      tip.style.top = `${pctY}%`;
      tip.hidden = false;
    }

    function draw() {
      const p = Math.min(progress, N);
      const full = Math.floor(p),
        frac = p - full;
      bars.forEach((b, i) => {
        const k = i < full ? 1 : i === full ? easeOut(frac) : 0;
        const h = (yRev(0) - yRev(months[i].revenue)) * k;
        b.setAttribute("x", x(i) - bw / 2);
        b.setAttribute("y", yRev(0) - h);
        b.setAttribute("height", Math.max(h, 0));
      });
      const pts = [];
      for (let i = 0; i < Math.min(full + 1, N); i++) pts.push([x(i), yOrd(months[i].orders)]);
      if (full < N - 1 && full >= 0 && frac > 0) {
        const a = months[full].orders,
          b = months[full + 1].orders;
        pts.push([x(full) + (x(full + 1) - x(full)) * frac, yOrd(a + (b - a) * frac)]);
      }
      const dPath = pts.map((q, i) => (i ? "L" : "M") + q[0].toFixed(1) + "," + q[1].toFixed(1)).join("");
      line.setAttribute("d", dPath);
      area.setAttribute(
        "d",
        pts.length ? dPath + `L${pts[pts.length - 1][0].toFixed(1)},${yOrd(0)}L${pts[0][0].toFixed(1)},${yOrd(0)}Z` : ""
      );
      const hp = pts[pts.length - 1] || [x(0), yOrd(0)];
      cursor.setAttribute("x1", hp[0]);
      cursor.setAttribute("x2", hp[0]);
      head.setAttribute("cx", hp[0]);
      head.setAttribute("cy", hp[1]);
      updateKpis(Math.min(full, N - 1), frac, p >= N);
    }

    function updateKpis(i, frac, done) {
      const lerp = (arr) =>
        done || i >= N - 1
          ? arr[N - 1]
          : (i > 0 ? arr[i - 1] : 0) + (arr[i] - (i > 0 ? arr[i - 1] : 0)) * easeOut(frac);
      $("k-rev").textContent = fmtMoney(lerp(cumRev));
      $("k-ord").textContent = fmtInt(lerp(cumOrd));
      if (i === lastShown) return;
      lastShown = i;
      const m = months[i],
        prev = months[i - 1];
      $("k-aov").textContent = "R$ " + nf(2).format(m.avg_order_value);
      $("k-late").textContent = nf(2).format(m.late_delivery_pct) + "%";
      $("k-rv").textContent = "★ " + nf(2).format(m.avg_review_score);
      setAdded("k-rev-d", "+" + fmtMoney(m.revenue) + " trong tháng");
      setAdded("k-ord-d", "+" + fmtInt(m.orders) + " đơn trong tháng");
      setDelta("k-aov-d", prev ? m.avg_order_value - prev.avg_order_value : null, " R$", false);
      setDelta("k-late-d", prev ? m.late_delivery_pct - prev.late_delivery_pct : null, " điểm %", true);
      setDelta("k-rv-d", prev ? m.avg_review_score - prev.avg_review_score : null, "", false);

      const mom = m.revenue_mom_pct;
      let t = `<b>${monthVi(m.month)}</b> · doanh thu <b>${fmtMoney(m.revenue)}</b>`;
      if (mom != null)
        t += ` <span class="${mom >= 0 ? "up" : "down"}">(${mom >= 0 ? "+" : ""}${nf(2).format(mom)}% MoM)</span>`;
      t += ` · ${fmtInt(m.orders)} đơn`;
      if (m.is_black_friday_month) t += ` · <span class="bf">Black Friday</span>`;
      if (m.late_delivery_pct > 15)
        t += ` · <span class="down">giao trễ ${nf(2).format(m.late_delivery_pct)}% vượt ngưỡng 15%</span>`;
      $("ticker").innerHTML = t;
    }

    function setAdded(id, text) {
      const n = $(id);
      n.textContent = text;
      n.className = "kpi-d up";
    }

    function setDelta(id, v, unit, lowerIsBetter) {
      const n = $(id);
      if (v == null || !isFinite(v)) {
        n.textContent = "tháng đầu kỳ";
        n.className = "kpi-d flat";
        return;
      }
      const good = lowerIsBetter ? v < 0 : v > 0;
      n.textContent = (v > 0 ? "▲ +" : v < 0 ? "▼ " : "") + nf(2).format(v) + unit;
      n.className = "kpi-d " + (Math.abs(v) < 0.005 ? "flat" : good ? "up" : "down");
    }

    function easeOut(t) {
      return 1 - Math.pow(1 - t, 3);
    }

    function frame(ts) {
      if (!last) last = ts;
      const dt = Math.min(ts - last, 100);
      last = ts;
      if (playing) {
        if (progress < N) {
          progress = Math.min(N, progress + dt / MS_PER_MONTH);
          if (progress >= N) holdUntil = ts + HOLD_MS;
          draw();
        } else if (ts > holdUntil) {
          progress = 0;
          lastShown = -1;
          draw();
        }
      }
      requestAnimationFrame(frame);
    }

    function setPlaying(v) {
      playing = v;
      panel.classList.toggle("paused", !v);
      $("btn-play").setAttribute("aria-label", v ? "Tạm dừng" : "Phát tiếp");
    }

    $("btn-play").addEventListener("click", () => {
      if (!playing && progress >= N) {
        progress = 0;
        lastShown = -1;
      }
      setPlaying(!playing);
    });
    $("btn-replay").addEventListener("click", () => {
      progress = 0;
      lastShown = -1;
      holdUntil = 0;
      setPlaying(true);
      draw();
    });

    let rz;
    window.addEventListener("resize", () => {
      clearTimeout(rz);
      rz = setTimeout(build, 120);
    });
    build();
    setPlaying(playing);
    requestAnimationFrame(frame);
  }

  /* =====================================================================
   * UNIVERSAL SEARCH & ENTITY DRILL-DOWN (#tra-cuu & #lookup-modal)
   * ===================================================================== */
  const lookupState = {
    q: "",
    type: "all",
    limit: 25,
    offset: 0,
    total: 0,
    reqSeq: 0,
    modalStack: [],
    currentModal: null,
  };

  function initLookup() {
    const form = $("lookup-form");
    const input = $("lookup-q");
    const clearBtn = $("lookup-clear");
    const tabs = $("lookup-tabs");
    const prevBtn = $("lookup-prev");
    const nextBtn = $("lookup-next");

    let debounceTimer = null;
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      clearTimeout(debounceTimer);
      lookupState.q = input.value.trim();
      lookupState.offset = 0;
      syncChipHighlight();
      runLookup();
    });

    input.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        lookupState.q = input.value.trim();
        lookupState.offset = 0;
        syncChipHighlight();
        runLookup();
      }, 220);
    });

    clearBtn.addEventListener("click", () => {
      input.value = "";
      lookupState.q = "";
      lookupState.type = "all";
      lookupState.offset = 0;
      syncTabUI();
      syncChipHighlight();
      runLookup();
    });

    document.querySelectorAll(".lookup-chips .chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        triggerLookup({ q: chip.dataset.q || "", type: chip.dataset.type || "all", scroll: false });
      });
    });

    document.querySelectorAll("[data-demo-q]").forEach((btn) => {
      btn.addEventListener("click", () => {
        triggerLookup({ q: btn.dataset.demoQ || "", type: btn.dataset.demoType || "all", scroll: true });
      });
    });

    tabs.addEventListener("click", (e) => {
      const btn = e.target.closest(".ltab");
      if (!btn) return;
      lookupState.type = btn.dataset.type || "all";
      lookupState.offset = 0;
      syncTabUI();
      runLookup();
    });

    prevBtn.addEventListener("click", () => {
      if (lookupState.offset <= 0) return;
      lookupState.offset = Math.max(0, lookupState.offset - lookupState.limit);
      runLookup();
    });

    nextBtn.addEventListener("click", () => {
      if (lookupState.offset + lookupState.limit >= lookupState.total) return;
      lookupState.offset += lookupState.limit;
      runLookup();
    });

    $("lookup-tbody").addEventListener("click", (e) => {
      const row = e.target.closest("tr[data-etype]");
      if (!row) return;
      openDetail(row.dataset.etype, row.dataset.eid);
    });

    // Modal events
    const modal = $("lookup-modal");
    $("modal-close").addEventListener("click", closeModal);
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !modal.hidden) closeModal();
    });
    $("modal-back").addEventListener("click", () => {
      const prev = lookupState.modalStack.pop();
      if (prev) openDetail(prev.type, prev.id, true);
    });
    $("modal-body").addEventListener("click", (e) => {
      const drill = e.target.closest("[data-drill-type]");
      if (drill) {
        openDetail(drill.dataset.drillType, drill.dataset.drillId);
        return;
      }
      const filterJump = e.target.closest("[data-jump-q]");
      if (filterJump) {
        closeModal();
        triggerLookup({ q: filterJump.dataset.jumpQ, type: filterJump.dataset.jumpType || "all", scroll: true });
      }
    });

    // Tự động tải dữ liệu mặc định ngay khi mở trang
    runLookup();
  }

  function triggerLookup({ q = "", type = "all", scroll = false }) {
    lookupState.q = q;
    lookupState.type = type;
    lookupState.offset = 0;
    $("lookup-q").value = q;
    syncTabUI();
    syncChipHighlight();
    if (scroll && $("tra-cuu")) {
      $("tra-cuu").scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
    }
    runLookup();
  }

  function syncTabUI() {
    document.querySelectorAll("#lookup-tabs .ltab").forEach((b) => {
      const on = b.dataset.type === lookupState.type;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
  }

  function syncChipHighlight() {
    document.querySelectorAll(".lookup-chips .chip").forEach((c) => {
      c.classList.toggle("active", c.dataset.q === lookupState.q && lookupState.q !== "");
    });
  }

  function runLookup() {
    const seq = ++lookupState.reqSeq;
    const { q, type, limit, offset } = lookupState;
    const url = `api/search?q=${encodeURIComponent(q)}&type=${encodeURIComponent(type)}&limit=${limit}&offset=${offset}`;

    fetch(url, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : { ok: false, offline: true }))
      .then((res) => {
        if (seq !== lookupState.reqSeq) return;
        if (res && res.ok) {
          renderLookupResult(res, false);
        } else {
          renderLookupResult(fallbackSearch(q, type, limit, offset), true);
        }
      })
      .catch(() => {
        if (seq !== lookupState.reqSeq) return;
        renderLookupResult(fallbackSearch(q, type, limit, offset), true);
      });
  }

  function renderLookupResult(res, isFallback) {
    const counts = res.counts_by_type || {};
    Object.entries(counts).forEach(([k, v]) => {
      const node = document.querySelector(`[data-cnt="${k}"]`);
      if (node) node.textContent = fmtInt(v);
    });

    const eng = $("lookup-engine");
    if (isFallback) {
      eng.textContent = "Dự phòng tĩnh · kpi.json";
      eng.classList.add("fallback");
    } else {
      eng.textContent = `Trực tiếp · 505.592 dòng Parquet · ${nf(1).format(res.elapsed_ms || 0)} ms`;
      eng.classList.remove("fallback");
    }

    const total = res.total || 0;
    lookupState.total = total;
    const items = res.items || [];

    if (res.featured && !lookupState.q) {
      $("lookup-status").innerHTML =
        `Đang hiển thị <b>${items.length}</b> bản ghi tiêu biểu toàn sàn (tổng kho <b>${fmtInt(res.universe_total || 310255)}</b> thực thể). Chọn tab hoặc nhập từ khoá để lọc sâu.`;
    } else if (lookupState.q) {
      $("lookup-status").innerHTML =
        `Tìm thấy <b>${fmtInt(total)}</b> kết quả khớp với từ khoá <code>${esc(lookupState.q)}</code>`;
    } else {
      $("lookup-status").innerHTML = `Danh sách <b>${fmtInt(total)}</b> bản ghi trong nhóm đã chọn`;
    }

    const tbody = $("lookup-tbody");
    if (!items.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="lookup-empty">Không có bản ghi nào khớp với <b>${esc(lookupState.q)}</b>. Hãy thử từ khoá khác hoặc bấm nút <b>Xoá</b>.</td></tr>`;
    } else {
      tbody.innerHTML = items
        .map((it) => {
          const tone = "b-" + (it.badge_tone || "muted");
          const valTxt =
            it.metric_main == null
              ? "–"
              : it.metric_unit === "BRL"
                ? fmtBrl(it.metric_main)
                : fmtInt(it.metric_main);
          return `<tr data-etype="${esc(it.entity_type)}" data-eid="${esc(it.id)}">
            <td><span class="etype-pill">${esc(ENTITY_LABELS[it.entity_type] || it.entity_type)}</span></td>
            <td>
              <span class="row-title">${esc(it.title)}</span>
              <span class="row-sub" title="${esc(it.subtitle)}">${esc(it.subtitle)}</span>
            </td>
            <td><span class="sbadge ${esc(tone)}">${esc(it.badge || "–")}</span></td>
            <td class="num">${esc(valTxt)}</td>
            <td><span class="row-op">${esc(it.metric_sub || "")}</span></td>
            <td class="act"><button type="button" class="detail-link">Xem chi tiết →</button></td>
          </tr>`;
        })
        .join("");
    }

    const start = total === 0 ? 0 : res.offset + 1;
    const end = Math.min(res.offset + items.length, total);
    $("lookup-range").textContent =
      total === 0 ? "Hiển thị 0 kết quả" : `Hiển thị ${fmtInt(start)}–${fmtInt(end)} / ${fmtInt(total)} kết quả`;
    const curPage = total === 0 ? 1 : Math.floor(res.offset / lookupState.limit) + 1;
    const maxPage = Math.max(1, Math.ceil(total / lookupState.limit));
    $("lookup-page").textContent = `${fmtInt(curPage)} / ${fmtInt(maxPage)}`;
    $("lookup-prev").disabled = res.offset <= 0;
    $("lookup-next").disabled = res.offset + lookupState.limit >= total;
  }

  /* ---------- Bộ tìm kiếm dự phòng phía trình duyệt (từ data/kpi.json) ---------- */
  function fallbackSearch(q, type, limit, offset) {
    if (!kpiData) return { ok: true, total: 0, offset: 0, limit, counts_by_type: {}, items: [] };
    const cats = (kpiData.all_categories || kpiData.top_categories || []).map((c, idx) => ({
      entity_type: "category",
      id: c.category,
      title: catVi(c.category),
      subtitle: `${c.category} · Hạng #${c.revenue_rank || idx + 1}`,
      badge: c.pareto_class || (c.cumulative_share_pct <= 80 ? "A (≤80% DT)" : "B/C"),
      badge_tone: (c.cumulative_share_pct || 0) <= 80 ? "green" : "indigo",
      metric_main: c.revenue,
      metric_unit: "BRL",
      metric_sub: `${fmtInt(c.orders)} đơn · ${nf(1).format(c.revenue_share_pct || 0)}% DT`,
      _s: normStr(`${c.category} ${catVi(c.category)} ${(c.freight_to_revenue_pct || 0) > 20 ? "ship cao" : ""}`),
    }));
    const states = (kpiData.all_states || kpiData.top_states || []).map((s, idx) => ({
      entity_type: "state",
      id: s.customer_state,
      title: `${s.customer_state} · ${s.state_name}`,
      subtitle: `Vùng ${s.region || ""} · Hạng #${s.revenue_rank || idx + 1}`,
      badge: `Trễ ${nf(2).format(s.late_delivery_pct)}% · ★ ${nf(2).format(s.avg_review_score)}`,
      badge_tone: s.late_delivery_pct > 10 && s.avg_review_score < 4 ? "red" : "green",
      metric_main: s.revenue,
      metric_unit: "BRL",
      metric_sub: `${fmtInt(s.orders)} đơn · ${nf(1).format(s.revenue_share_pct)}% DT`,
      _s: normStr(`${s.customer_state} ${s.state_name} ${s.region} ${s.late_delivery_pct > 10 ? "giao tre canh bao bang" : ""}`),
    }));
    const sellers = (kpiData.watchlist_top || []).map((s) => ({
      entity_type: "seller",
      id: s.seller_id,
      title: `Seller ${s.seller_short || shortId(s.seller_id)} · ${s.seller_city || s.seller_state}`,
      subtitle: `ID: ${s.seller_id} · ${s.reasons || ""}`,
      badge: `SLA ${s.alert_level}`,
      badge_tone: s.alert_level === "ĐỎ" ? "red" : "amber",
      metric_main: s.revenue,
      metric_unit: "BRL",
      metric_sub: `${fmtInt(s.orders)} đơn · Trễ ${nf(1).format(s.late_delivery_pct)}% · ★ ${nf(2).format(s.avg_review_score)}`,
      _s: normStr(`${s.seller_id} ${s.seller_city} ${s.seller_state} ${s.alert_level} ${s.reasons} giao tre`),
    }));
    const orders = (kpiData.sample_orders || []).map((o) => ({
      entity_type: "order",
      id: o.order_id,
      title: `Đơn ${shortId(o.order_id, 10)} · ${o.customer_city || ""}, ${o.customer_state || ""}`,
      subtitle: `ID: ${o.order_id} · Ngày ${o.purchase_date} · ${o.main_payment_type || ""}`,
      badge: o.is_late ? "Giao trễ" : "Đúng hạn",
      badge_tone: o.is_late ? "red" : "green",
      metric_main: o.order_value,
      metric_unit: "BRL",
      metric_sub: `${fmtInt(o.items)} SP · Ship ${fmtBrl(o.freight_value)}`,
      _s: normStr(`${o.order_id} ${o.customer_unique_id} ${o.customer_city} ${o.customer_state} ${o.main_payment_type} ${o.purchase_date} ${o.is_late ? "giao tre" : ""}`),
    }));
    const customers = (kpiData.sample_customers || []).map((c) => ({
      entity_type: "customer",
      id: c.customer_unique_id,
      title: `Khách ${shortId(c.customer_unique_id, 10)} · ${c.customer_state}`,
      subtitle: `ID: ${c.customer_unique_id} · ${c.cluster_name || ""}`,
      badge: c.rfm_segment,
      badge_tone: c.rfm_segment === "Champions" || c.rfm_segment === "Loyal" ? "green" : c.rfm_segment === "At Risk" ? "red" : "indigo",
      metric_main: c.monetary,
      metric_unit: "BRL",
      metric_sub: `${fmtInt(c.frequency)} đơn · Recency ${fmtInt(c.recency_days)} ngày`,
      _s: normStr(`${c.customer_unique_id} ${c.customer_state} ${c.rfm_segment} ${c.cluster_name}`),
    }));
    const months = (kpiData.monthly || []).slice().reverse().map((m) => ({
      entity_type: "month",
      id: m.month,
      title: `${monthVi(m.month)} (${m.month})`,
      subtitle: `★ ${nf(2).format(m.avg_review_score)} · Giao TB ${nf(1).format(m.avg_delivery_days)} ngày`,
      badge: m.is_black_friday_month ? "Black Friday" : `Trễ ${nf(2).format(m.late_delivery_pct)}%`,
      badge_tone: m.is_black_friday_month ? "amber" : m.late_delivery_pct > 15 ? "red" : "green",
      metric_main: m.revenue,
      metric_unit: "BRL",
      metric_sub: `${fmtInt(m.orders)} đơn · AOV ${fmtBrl(m.avg_order_value)}`,
      _s: normStr(`${m.month} ${monthVi(m.month)} ${m.is_black_friday_month ? "black friday" : ""} ${m.late_delivery_pct > 15 ? "tre > 15% giao tre" : ""}`),
    }));
    const hints = (kpiData.decision_hints || []).map((h) => ({
      entity_type: "hint",
      id: String(h.priority),
      title: `[Ưu tiên #${h.priority}] ${h.topic}: ${h.signal}`,
      subtitle: `Hành động: ${h.action}`,
      badge: `Mức ${h.severity}`,
      badge_tone: h.severity === "CAO" ? "red" : h.severity === "TRUNG BÌNH" ? "amber" : "indigo",
      metric_main: null,
      metric_unit: "",
      metric_sub: h.threshold ? `Ngưỡng: ${h.threshold}` : "",
      _s: normStr(`${h.priority} ${h.severity} ${h.topic} ${h.signal} ${h.action}`),
    }));

    const buckets = { categories: cats, states, sellers, orders, customers, months, hints, items: [] };
    const nq = normStr(q).trim();
    const filtered = {};
    Object.entries(buckets).forEach(([k, arr]) => {
      filtered[k] = nq ? arr.filter((x) => x._s.includes(nq)) : arr;
    });
    const counts = {};
    Object.keys(filtered).forEach((k) => {
      counts[k] = filtered[k].length;
    });
    counts.all = Object.values(counts).reduce((a, b) => a + b, 0);

    const list =
      type === "all"
        ? [].concat(filtered.categories, filtered.states, filtered.months, filtered.hints, filtered.sellers, filtered.customers, filtered.orders)
        : filtered[type] || [];
    return {
      ok: true,
      featured: !nq && type === "all",
      universe_total: counts.all,
      total: list.length,
      offset,
      limit,
      counts_by_type: counts,
      items: list.slice(offset, offset + limit),
    };
  }

  /* ---------- Hộp thoại chi tiết thực thể (Modal Drill-down) ---------- */
  function openDetail(entityType, entityId, isBack = false) {
    if (!entityType || !entityId) return;
    const modal = $("lookup-modal");
    if (!isBack && lookupState.currentModal) {
      const cur = lookupState.currentModal;
      if (cur.type !== entityType || cur.id !== entityId) {
        lookupState.modalStack.push(cur);
      }
    }
    lookupState.currentModal = { type: entityType, id: entityId };
    $("modal-back").hidden = lookupState.modalStack.length === 0;
    $("modal-type").textContent = ENTITY_LABELS[entityType] || entityType;
    $("modal-title").textContent = "Đang tải chi tiết…";
    $("modal-body").innerHTML = `<p style="color:var(--muted);margin:0">Đang truy xuất dữ liệu liên kết…</p>`;
    modal.hidden = false;
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("modal-open");

    fetch(`api/detail?type=${encodeURIComponent(entityType)}&id=${encodeURIComponent(entityId)}`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : { ok: false }))
      .then((res) => {
        if (res && res.ok) {
          renderModalContent(res);
        } else {
          renderFallbackModal(entityType, entityId);
        }
      })
      .catch(() => renderFallbackModal(entityType, entityId));
  }

  function closeModal() {
    const modal = $("lookup-modal");
    modal.hidden = true;
    modal.setAttribute("aria-hidden", "true");
    document.body.classList.remove("modal-open");
    lookupState.modalStack = [];
    lookupState.currentModal = null;
  }

  const drillBtn = (type, id, label) =>
    `<button type="button" class="drill-btn" data-drill-type="${esc(type)}" data-drill-id="${esc(id)}">${esc(label || id)}</button>`;

  const kpiBox = (label, val) => `<div class="dkpi"><span>${esc(label)}</span><b>${val}</b></div>`;

  function renderModalContent(d) {
    const t = d.entity_type;
    const e = d.entity || {};
    $("modal-type").textContent = ENTITY_LABELS[t] || t;

    if (t === "order") {
      $("modal-title").textContent = `Đơn hàng ${shortId(e.order_id, 12)} · ${(e.customer_city || "").toUpperCase()}, ${e.customer_state || ""}`;
      const cust = d.customer_profile;
      const items = d.items || [];
      $("modal-body").innerHTML = `
        <div class="detail-id-bar">
          <span>Mã đơn gốc: <code>${esc(e.order_id)}</code></span>
          <span class="sbadge ${e.is_late ? "b-red" : "b-green"}">${e.is_late ? `Giao trễ (+${fmtInt(e.delivery_delay_days)} ngày)` : esc(e.status_vi || e.order_status)}</span>
          <span>Khách hàng: ${drillBtn("customer", e.customer_unique_id, shortId(e.customer_unique_id, 14))}</span>
          <span>Bang: ${drillBtn("state", e.customer_state, `${e.customer_state} · ${e.state_name || ""}`)}</span>
          <span>Tháng: ${drillBtn("month", e.month, e.month)}</span>
        </div>
        <div class="detail-kpis">
          ${kpiBox("Tổng giá trị đơn", esc(fmtBrl(e.order_value)))}
          ${kpiBox("Tiền hàng", esc(fmtBrl(e.items_value)))}
          ${kpiBox("Phí vận chuyển", esc(fmtBrl(e.freight_value)))}
          ${kpiBox("Thanh toán", esc(`${e.main_payment_type || "–"} (${fmtInt(e.max_installments)} kỳ)`))}
          ${kpiBox("Thời điểm mua", esc(e.order_purchase_timestamp || e.purchase_date || "–"))}
          ${kpiBox("Số ngày giao", e.delivery_days != null ? `${fmtInt(e.delivery_days)} ngày` : "–")}
          ${kpiBox("Điểm review", e.review_score != null ? `★ ${e.review_score}/5` : "Chưa đánh giá")}
          ${kpiBox("Số sản phẩm / Seller", `${fmtInt(e.items)} SP · ${fmtInt(e.sellers)} seller`)}
        </div>
        ${
          cust
            ? `<div class="detail-sec">
                <h4>Hồ sơ RFM khách hàng của đơn này</h4>
                <div class="detail-id-bar">
                  <span>Phân khúc: <b style="color:var(--green)">${esc(cust.rfm_segment)}</b> (${esc(cust.cluster_name || "")})</span>
                  <span>· Tổng chi: <b>${esc(fmtBrl(cust.monetary))}</b> (${fmtInt(cust.frequency)} đơn, Recency ${fmtInt(cust.recency_days)} ngày)</span>
                  <span>· Gợi ý CRM: <i>${esc(cust.crm_action || "")}</i></span>
                </div>
              </div>`
            : ""
        }
        <div class="detail-sec">
          <h4>Chi tiết dòng sản phẩm trong đơn (${items.length})</h4>
          <div class="detail-subtable-wrap">
            <table class="detail-subtable">
              <thead><tr><th>#</th><th>Danh mục</th><th>Seller</th><th>Giá SP</th><th>Phí ship</th><th>Khoảng cách</th></tr></thead>
              <tbody>
                ${items
                  .map(
                    (it) => `<tr>
                    <td>${fmtInt(it.order_item_id)}</td>
                    <td>${drillBtn("category", it.category, `${it.category_vi} (${it.category})`)}</td>
                    <td>${drillBtn("seller", it.seller_id, `${shortId(it.seller_id, 10)} · ${it.seller_state || ""}`)}</td>
                    <td>${esc(fmtBrl(it.price))}</td>
                    <td>${esc(fmtBrl(it.freight_value))}</td>
                    <td>${it.distance_km != null ? nf(1).format(it.distance_km) + " km" : "–"}</td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>`;
      return;
    }

    if (t === "customer") {
      $("modal-title").textContent = `Khách hàng ${shortId(e.customer_unique_id, 12)} · ${e.rfm_segment || ""}`;
      const orders = d.orders || [];
      $("modal-body").innerHTML = `
        <div class="detail-id-bar">
          <span>Customer Unique ID: <code>${esc(e.customer_unique_id)}</code></span>
          <span class="sbadge ${e.rfm_segment === "Champions" || e.rfm_segment === "Loyal" ? "b-green" : e.rfm_segment === "At Risk" ? "b-red" : "b-indigo"}">${esc(e.rfm_segment)}</span>
          ${e.customer_state ? `<span>Bang: ${drillBtn("state", e.customer_state, `${e.customer_state} · ${e.state_name || ""}`)}</span>` : ""}
        </div>
        ${e.crm_action ? `<div class="detail-id-bar" style="border-color:rgba(52,211,153,.35)"><span>Hành động CRM đề xuất: <b style="color:#a7f3d0">${esc(e.crm_action)}</b></span></div>` : ""}
        <div class="detail-kpis">
          ${kpiBox("Tổng chi tiêu (Monetary)", esc(fmtBrl(e.monetary)))}
          ${kpiBox("Số đơn (Frequency)", fmtInt(e.frequency))}
          ${kpiBox("Recency", e.recency_days != null ? `${fmtInt(e.recency_days)} ngày` : "–")}
          ${kpiBox("Giá trị đơn TB", esc(fmtBrl(e.avg_order_value)))}
          ${kpiBox("Điểm R - F - M", e.r_score != null ? `${e.r_score} - ${e.f_score} - ${e.m_score}` : "–")}
          ${kpiBox("Cụm K-Means", esc(e.cluster_name || "–"))}
          ${kpiBox("Điểm review TB", e.avg_review_score != null ? `★ ${nf(2).format(e.avg_review_score)}` : "–")}
          ${kpiBox("Mua đầu → cuối", esc(`${e.first_purchase_date || "–"} → ${e.last_purchase_date || "–"}`))}
        </div>
        <div class="detail-sec">
          <h4>Lịch sử đơn hàng của khách (${orders.length})</h4>
          <div class="detail-subtable-wrap">
            <table class="detail-subtable">
              <thead><tr><th>Mã đơn</th><th>Ngày mua</th><th>Trạng thái</th><th>Thanh toán</th><th>Giá trị</th><th>Review</th></tr></thead>
              <tbody>
                ${orders
                  .map(
                    (o) => `<tr>
                    <td>${drillBtn("order", o.order_id, shortId(o.order_id, 12))}</td>
                    <td>${drillBtn("month", o.month, o.purchase_date || o.month)}</td>
                    <td><span class="sbadge ${o.is_late ? "b-red" : "b-green"}">${o.is_late ? "Giao trễ" : esc(o.status_vi || o.order_status)}</span></td>
                    <td>${esc(o.main_payment_type || "–")}</td>
                    <td>${esc(fmtBrl(o.order_value))}</td>
                    <td>${o.review_score != null ? `★ ${o.review_score}` : "–"}</td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>`;
      return;
    }

    if (t === "seller") {
      $("modal-title").textContent = `Người bán ${e.seller_short || shortId(e.seller_id)} · ${(e.seller_city || "").toUpperCase()}, ${e.seller_state || ""}`;
      const cats = d.top_categories || [];
      const items = d.recent_items || [];
      const alTone = e.alert_level === "ĐỎ" ? "b-red" : e.alert_level === "VÀNG" ? "b-amber" : "b-green";
      $("modal-body").innerHTML = `
        <div class="detail-id-bar">
          <span>Seller ID: <code>${esc(e.seller_id)}</code></span>
          <span class="sbadge ${alTone}">SLA: ${esc(e.alert_level)}</span>
          <span>${esc(e.pareto_group || "")}</span>
          ${e.seller_state ? `<span>Bang seller: ${drillBtn("state", e.seller_state, `${e.seller_state} · ${e.state_name || ""}`)}</span>` : ""}
        </div>
        ${
          e.is_watchlist
            ? `<div class="detail-id-bar" style="border-color:rgba(248,113,113,.45);background:rgba(248,113,113,.08)">
                <span>Vi phạm (${fmtInt(e.violations)} tiêu chí): <b style="color:#fecaca">${esc(e.reasons)}</b> · Khuyến nghị: <b>${esc(e.recommended_action)}</b></span>
              </div>`
            : ""
        }
        <div class="detail-kpis">
          ${kpiBox("Doanh thu", esc(fmtBrl(e.revenue)))}
          ${kpiBox("Hạng doanh thu", `#${fmtInt(e.revenue_rank)} / 3.053`)}
          ${kpiBox("Đơn / SP / Khách", `${fmtInt(e.orders)} / ${fmtInt(e.items)} / ${fmtInt(e.customers)}`)}
          ${kpiBox("Điểm review TB", `★ ${nf(2).format(e.avg_review_score || 0)}`)}
          ${kpiBox("Thời gian giao TB", `${nf(1).format(e.avg_delivery_days || 0)} ngày`)}
          ${kpiBox("Tỷ lệ giao trễ", `${nf(2).format(e.late_delivery_pct || 0)}%`)}
          ${kpiBox("Khoảng cách TB", `${nf(0).format(e.avg_distance_km || 0)} km`)}
          ${kpiBox("Số tháng hoạt động", `${fmtInt(e.active_months)} tháng`)}
        </div>
        ${
          cats.length
            ? `<div class="detail-sec">
                <h4>Top danh mục chủ lực của seller (${cats.length})</h4>
                <div class="detail-subtable-wrap">
                  <table class="detail-subtable">
                    <thead><tr><th>Danh mục</th><th>Số SP bán</th><th>Doanh thu</th></tr></thead>
                    <tbody>
                      ${cats
                        .map(
                          (c) => `<tr>
                          <td>${drillBtn("category", c.category, `${c.category_vi} (${c.category})`)}</td>
                          <td>${fmtInt(c.items)}</td>
                          <td>${esc(fmtBrl(c.revenue))}</td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>`
            : ""
        }
        ${
          items.length
            ? `<div class="detail-sec">
                <h4>20 dòng đơn hàng gần nhất từ seller</h4>
                <div class="detail-subtable-wrap">
                  <table class="detail-subtable">
                    <thead><tr><th>Mã đơn</th><th>Ngày</th><th>Danh mục</th><th>Bang nhận</th><th>Giá SP</th><th>Trạng thái</th></tr></thead>
                    <tbody>
                      ${items
                        .map(
                          (it) => `<tr>
                          <td>${drillBtn("order", it.order_id, shortId(it.order_id, 10))}</td>
                          <td>${esc(it.purchase_date || "")}</td>
                          <td>${drillBtn("category", it.category, it.category_vi)}</td>
                          <td>${drillBtn("state", it.customer_state, it.customer_state)}</td>
                          <td>${esc(fmtBrl(it.price))}</td>
                          <td><span class="sbadge ${it.is_late ? "b-red" : "b-green"}">${it.is_late ? "Trễ" : "Đúng hạn"}</span></td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>`
            : ""
        }`;
      return;
    }

    if (t === "category") {
      $("modal-title").textContent = `${e.category_vi || catVi(e.category)} (${e.category})`;
      const series = d.monthly_series || [];
      const maxM = Math.max(1, ...series.map((x) => x.revenue || 0));
      const topSellers = d.top_sellers || [];
      const items = d.sample_items || [];
      $("modal-body").innerHTML = `
        <div class="detail-id-bar">
          <span>Mã danh mục: <code>${esc(e.category)}</code></span>
          <span class="sbadge b-green">${esc(e.pareto_class || "")}</span>
          <span>Hạng #${fmtInt(e.revenue_rank)} / 74 danh mục</span>
        </div>
        <div class="detail-kpis">
          ${kpiBox("Tổng doanh thu", esc(fmtBrl(e.revenue)))}
          ${kpiBox("Tỷ trọng / Luỹ kế", `${nf(2).format(e.revenue_share_pct || 0)}% · ${nf(2).format(e.cumulative_share_pct || 0)}%`)}
          ${kpiBox("Tổng số đơn", fmtInt(e.orders))}
          ${kpiBox("Tổng sản phẩm", fmtInt(e.items))}
          ${kpiBox("Giá SP trung bình", esc(fmtBrl(e.avg_price)))}
          ${kpiBox("Tổng phí ship", esc(fmtBrl(e.freight)))}
          ${kpiBox("Tỷ lệ Ship / DT", `${nf(2).format(e.freight_to_revenue_pct || 0)}%`)}
          ${kpiBox("Khách mua lặp lại", `${fmtInt(e.repeat_customers)} khách`)}
        </div>
        ${
          series.length
            ? `<div class="detail-sec">
                <h4>Xu hướng doanh thu theo tháng (bấm cột để mở tháng)</h4>
                <div class="mini-bars">
                  ${series
                    .map(
                      (m) => `<div class="mini-bar-col" data-drill-type="month" data-drill-id="${esc(m.month)}" title="${esc(m.month)}: ${esc(fmtBrl(m.revenue))} (${fmtInt(m.orders)} đơn)">
                      <span class="mini-bar-fill" style="height:${Math.max(4, Math.round(((m.revenue || 0) / maxM) * 100))}%"></span>
                      <small>${esc(monthShort(m.month))}</small>
                    </div>`
                    )
                    .join("")}
                </div>
              </div>`
            : ""
        }
        ${
          topSellers.length
            ? `<div class="detail-sec">
                <h4>Top 10 seller dẫn đầu ngành hàng</h4>
                <div class="detail-subtable-wrap">
                  <table class="detail-subtable">
                    <thead><tr><th>Seller</th><th>Vị trí</th><th>SLA</th><th>Review TB</th><th>Số SP</th><th>Doanh thu ngành</th></tr></thead>
                    <tbody>
                      ${topSellers
                        .map(
                          (s) => `<tr>
                          <td>${drillBtn("seller", s.seller_id, s.seller_short)}</td>
                          <td>${esc(s.seller_city ? `${s.seller_city}, ${s.seller_state}` : s.seller_state)}</td>
                          <td><span class="sbadge ${s.alert_level === "ĐỎ" ? "b-red" : s.alert_level === "VÀNG" ? "b-amber" : "b-green"}">${esc(s.alert_level)}</span></td>
                          <td>★ ${nf(2).format(s.avg_review_score || 0)}</td>
                          <td>${fmtInt(s.items)}</td>
                          <td>${esc(fmtBrl(s.revenue))}</td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>`
            : ""
        }
        ${
          items.length
            ? `<div class="detail-sec">
                <h4>Mẫu 15 sản phẩm giao dịch gần nhất</h4>
                <div class="detail-subtable-wrap">
                  <table class="detail-subtable">
                    <thead><tr><th>Đơn hàng</th><th>Ngày mua</th><th>Seller</th><th>Bang nhận</th><th>Giá SP</th><th>Phí ship</th></tr></thead>
                    <tbody>
                      ${items
                        .map(
                          (it) => `<tr>
                          <td>${drillBtn("order", it.order_id, shortId(it.order_id, 10))}</td>
                          <td>${esc(it.purchase_date || "")}</td>
                          <td>${drillBtn("seller", it.seller_id, shortId(it.seller_id, 8))}</td>
                          <td>${drillBtn("state", it.customer_state, it.customer_state)}</td>
                          <td>${esc(fmtBrl(it.price))}</td>
                          <td>${esc(fmtBrl(it.freight_value))}</td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>`
            : ""
        }`;
      return;
    }

    if (t === "state") {
      $("modal-title").textContent = `Bang ${e.customer_state} · ${e.state_name} (Vùng ${e.region})`;
      const rfm = d.rfm_breakdown || [];
      const topOrders = d.top_orders || [];
      $("modal-body").innerHTML = `
        <div class="detail-id-bar">
          <span>Mã ISO: <code>${esc(e.iso_code || "BR-" + e.customer_state)}</code></span>
          <span>Vùng: <b>${esc(e.region)}</b></span>
          <span>Hạng doanh thu: <b>#${fmtInt(e.revenue_rank)} / 27 bang</b></span>
        </div>
        <div class="detail-kpis">
          ${kpiBox("Doanh thu", esc(fmtBrl(e.revenue)))}
          ${kpiBox("Tỷ trọng toàn sàn", `${nf(2).format(e.revenue_share_pct || 0)}%`)}
          ${kpiBox("Đơn / Khách hàng", `${fmtInt(e.orders)} / ${fmtInt(e.customers)}`)}
          ${kpiBox("Giá trị đơn TB", esc(fmtBrl(e.avg_order_value)))}
          ${kpiBox("Phí ship TB / % DT", `${esc(fmtBrl(e.avg_freight))} (${nf(1).format(e.freight_pct_of_revenue || 0)}%)`)}
          ${kpiBox("Số ngày giao TB", `${nf(1).format(e.avg_delivery_days || 0)} ngày`)}
          ${kpiBox("Tỷ lệ giao trễ", `${nf(2).format(e.late_delivery_pct || 0)}%`)}
          ${kpiBox("Điểm review TB", `★ ${nf(2).format(e.avg_review_score || 0)}`)}
        </div>
        ${
          rfm.length
            ? `<div class="detail-sec">
                <h4>Cơ cấu phân khúc khách hàng RFM tại ${esc(e.state_name)}</h4>
                <div class="detail-subtable-wrap">
                  <table class="detail-subtable">
                    <thead><tr><th>Phân khúc RFM</th><th>Số khách</th><th>Tỷ lệ</th><th>Chi tiêu TB</th><th>Chiến lược CRM</th></tr></thead>
                    <tbody>
                      ${rfm
                        .map(
                          (r) => `<tr>
                          <td><button type="button" class="drill-btn" data-jump-q="${esc(e.customer_state + " " + r.rfm_segment)}" data-jump-type="customers">${esc(r.rfm_segment)}</button></td>
                          <td>${fmtInt(r.customers)}</td>
                          <td>${nf(2).format(r.pct_customers)}%</td>
                          <td>${esc(fmtBrl(r.avg_monetary))}</td>
                          <td>${esc(r.crm_action)}</td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>`
            : ""
        }
        ${
          topOrders.length
            ? `<div class="detail-sec">
                <h4>15 đơn hàng tiêu biểu tại bang ${esc(e.customer_state)}</h4>
                <div class="detail-subtable-wrap">
                  <table class="detail-subtable">
                    <thead><tr><th>Mã đơn</th><th>Khách hàng</th><th>Thành phố</th><th>Ngày mua</th><th>Giá trị</th><th>Giao vận</th></tr></thead>
                    <tbody>
                      ${topOrders
                        .map(
                          (o) => `<tr>
                          <td>${drillBtn("order", o.order_id, shortId(o.order_id, 10))}</td>
                          <td>${drillBtn("customer", o.customer_unique_id, shortId(o.customer_unique_id, 10))}</td>
                          <td>${esc(o.customer_city || "")}</td>
                          <td>${drillBtn("month", o.month, o.purchase_date || o.month)}</td>
                          <td>${esc(fmtBrl(o.order_value))}</td>
                          <td><span class="sbadge ${o.is_late ? "b-red" : "b-green"}">${o.is_late ? "Giao trễ" : "Đúng hạn"}</span></td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>`
            : ""
        }`;
      return;
    }

    if (t === "month") {
      $("modal-title").textContent = `${monthVi(e.month)} (${e.month})${e.is_black_friday_month ? " · Tháng Black Friday" : ""}`;
      const cats = d.top_categories || [];
      const orders = d.sample_orders || [];
      $("modal-body").innerHTML = `
        <div class="detail-id-bar">
          <span>Kỳ thống kê: <code>${esc(e.month)}</code></span>
          <span class="sbadge ${e.in_kpi_window !== false ? "b-green" : "b-muted"}">${e.in_kpi_window !== false ? "Thuộc chuỗi chuẩn KPI (2017-01 → 2018-08)" : "Ngoài khung KPI chuẩn"}</span>
          ${e.is_black_friday_month ? `<span class="sbadge b-amber">Đỉnh Black Friday</span>` : ""}
        </div>
        <div class="detail-kpis">
          ${kpiBox("Doanh thu tháng", esc(fmtBrl(e.revenue)))}
          ${kpiBox("Tăng trưởng MoM", e.revenue_mom_pct != null ? `${e.revenue_mom_pct >= 0 ? "+" : ""}${nf(2).format(e.revenue_mom_pct)}%` : "–")}
          ${kpiBox("Số đơn / Khách", `${fmtInt(e.orders)} / ${fmtInt(e.customers)}`)}
          ${kpiBox("Giá trị đơn TB", esc(fmtBrl(e.avg_order_value)))}
          ${kpiBox("Tổng phí ship", esc(fmtBrl(e.freight)))}
          ${kpiBox("Ngày giao TB", `${nf(1).format(e.avg_delivery_days || 0)} ngày`)}
          ${kpiBox("Tỷ lệ giao trễ", `${nf(2).format(e.late_delivery_pct || 0)}%`)}
          ${kpiBox("Điểm review TB", `★ ${nf(2).format(e.avg_review_score || 0)}`)}
        </div>
        ${
          cats.length
            ? `<div class="detail-sec">
                <h4>Top danh mục đóng góp doanh thu trong ${monthVi(e.month)}</h4>
                <div class="detail-subtable-wrap">
                  <table class="detail-subtable">
                    <thead><tr><th>Danh mục</th><th>Số đơn</th><th>Số SP</th><th>Doanh thu</th><th>Giá TB</th></tr></thead>
                    <tbody>
                      ${cats
                        .map(
                          (c) => `<tr>
                          <td>${drillBtn("category", c.category, `${c.category_vi} (${c.category})`)}</td>
                          <td>${fmtInt(c.orders)}</td>
                          <td>${fmtInt(c.items)}</td>
                          <td>${esc(fmtBrl(c.revenue))}</td>
                          <td>${esc(fmtBrl(c.avg_price))}</td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>`
            : ""
        }
        ${
          orders.length
            ? `<div class="detail-sec">
                <h4>Mẫu 15 đơn hàng trong ${monthVi(e.month)}</h4>
                <div class="detail-subtable-wrap">
                  <table class="detail-subtable">
                    <thead><tr><th>Mã đơn</th><th>Ngày</th><th>Bang</th><th>Thanh toán</th><th>Giá trị</th><th>Giao vận</th></tr></thead>
                    <tbody>
                      ${orders
                        .map(
                          (o) => `<tr>
                          <td>${drillBtn("order", o.order_id, shortId(o.order_id, 10))}</td>
                          <td>${esc(o.purchase_date || "")}</td>
                          <td>${drillBtn("state", o.customer_state, o.customer_state)}</td>
                          <td>${esc(o.main_payment_type || "–")}</td>
                          <td>${esc(fmtBrl(o.order_value))}</td>
                          <td><span class="sbadge ${o.is_late ? "b-red" : "b-green"}">${o.is_late ? "Giao trễ" : "Đúng hạn"}</span></td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>`
            : ""
        }`;
      return;
    }

    if (t === "hint") {
      $("modal-title").textContent = `Luật quyết định #${e.priority} · ${e.topic}`;
      const rel = d.related_items || [];
      $("modal-body").innerHTML = `
        <div class="detail-id-bar">
          <span class="sbadge ${e.severity === "CAO" ? "b-red" : e.severity === "TRUNG BÌNH" ? "b-amber" : "b-indigo"}">Mức ${esc(e.severity)}</span>
          <span>Tín hiệu: <b>${esc(e.signal)}</b></span>
        </div>
        <div class="detail-kpis">
          ${kpiBox("Chủ đề", esc(e.topic))}
          ${kpiBox("Ngưỡng kích hoạt", esc(e.threshold || "–"))}
          ${kpiBox("Số liệu thực tế", esc(e.detail || String(e.metric_value ?? "–")))}
          ${kpiBox("Hành động đề xuất", esc(e.action))}
        </div>
        ${
          rel.length
            ? `<div class="detail-sec">
                <h4>Các bản ghi tiêu biểu kích hoạt luật này (${rel.length})</h4>
                <div class="detail-subtable-wrap">
                  <table class="detail-subtable">
                    <thead><tr><th>Thực thể</th><th>Trạng thái</th><th>Giá trị</th><th>Chi tiết</th></tr></thead>
                    <tbody>
                      ${rel
                        .map(
                          (it) => `<tr>
                          <td>${drillBtn(it.entity_type, it.id, it.title)}</td>
                          <td><span class="sbadge b-${esc(it.badge_tone || "muted")}">${esc(it.badge)}</span></td>
                          <td>${it.metric_main != null ? esc(fmtBrl(it.metric_main)) : "–"}</td>
                          <td>${esc(it.metric_sub || "")}</td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>`
            : ""
        }`;
    }
  }

  function renderFallbackModal(entityType, entityId) {
    if (!kpiData) return;
    if (entityType === "month") {
      const m = (kpiData.monthly || []).find((x) => x.month === entityId);
      if (m) return renderModalContent({ entity_type: "month", entity: m, top_categories: [], sample_orders: [] });
    }
    if (entityType === "category") {
      const c = (kpiData.all_categories || kpiData.top_categories || []).find((x) => x.category === entityId);
      if (c)
        return renderModalContent({
          entity_type: "category",
          entity: { ...c, category_vi: catVi(c.category) },
          monthly_series: [],
          top_sellers: [],
          sample_items: [],
        });
    }
    if (entityType === "state") {
      const s = (kpiData.all_states || kpiData.top_states || []).find((x) => x.customer_state === entityId);
      if (s) return renderModalContent({ entity_type: "state", entity: s, rfm_breakdown: [], top_orders: [] });
    }
    if (entityType === "seller") {
      const s = (kpiData.watchlist_top || []).find((x) => x.seller_id === entityId);
      if (s)
        return renderModalContent({
          entity_type: "seller",
          entity: { ...s, is_watchlist: true },
          top_categories: [],
          recent_items: [],
        });
    }
    if (entityType === "order") {
      const o = (kpiData.sample_orders || []).find((x) => x.order_id === entityId);
      if (o) return renderModalContent({ entity_type: "order", entity: o, items: [] });
    }
    if (entityType === "customer") {
      const c = (kpiData.sample_customers || []).find((x) => x.customer_unique_id === entityId);
      if (c) return renderModalContent({ entity_type: "customer", entity: c, orders: [] });
    }
    if (entityType === "hint") {
      const h = (kpiData.decision_hints || []).find((x) => String(x.priority) === String(entityId));
      if (h) return renderModalContent({ entity_type: "hint", entity: h, related_items: [] });
    }
    $("modal-title").textContent = `${ENTITY_LABELS[entityType] || entityType}: ${entityId}`;
    $("modal-body").innerHTML = `<p style="color:var(--muted)">Khởi động dịch vụ <code>web-api</code> để xem đầy đủ các bản ghi con liên kết của thực thể này.</p>`;
  }
})();
