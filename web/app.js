const state = {
  meta: null,
  activeView: "search",
  viewMode: "normal",
  activeDetailTab: "overview",
  reportChartKey: "2_2_2_luoc_do_mau_hsv",
  reportChartTarget: "both",

  lastResponse: null,
  cachedFRaw: null,
  cachedPreviewOrig: null,
  cachedPreviewCrop: null,
  cachedOrigSize: null,
  cachedFilename: "",
  cachedIntermediates: null,
  kfStepsCache: {},
  selectedRankIdx: 0,
  popOpen: false,
  weightDebounceTimer: null,

  catalogLoaded: false,
  catClassId: "",
  catGroup: "ALL",
  catSearch: "",
  catSort: "id",
  catPage: 1,
  catItems: [],
  catSearchTimer: null,
};

const COMP_COLORS = {
  color: "#C0694A",
  light: "#D99B52",
  layout: "#4F7CAC",
  surface: "#5E8C4A",
  spatial: "#8B728E",
};

const COMP_LABELS = {
  color: "Màu sắc",
  light: "Ánh sáng",
  layout: "Bố cục",
  surface: "Bề mặt",
  spatial: "Màu 3 dải",
};

const $ = (id) => document.getElementById(id);

function showToast(msg, ms = 2200) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), ms);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(`Đã sao chép: ${text}`);
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    showToast(`Đã sao chép: ${text}`);
  }
}

function simTagClass(pct) {
  if (pct >= 70) return "is-ok";
  if (pct >= 55) return "is-accent";
  return "is-err";
}

function simBarColor(pct) {
  if (pct >= 70) return "#5E8C4A";
  if (pct >= 55) return "#C0694A";
  return "#B5452E";
}

function computeGroupSimPct(subgroupsCompare, keys, fallbackPct) {
  if (!subgroupsCompare || !keys || !keys.length) return fallbackPct;
  const vals = keys
    .map((k) => subgroupsCompare[k]?.sim_pct)
    .filter((v) => typeof v === "number");
  if (!vals.length) return fallbackPct;
  return Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 10) / 10;
}

function renderMetricsStrip(m) {
  if (!m) return "";
  return `
    <span class="beige-tag">Độ sáng <strong>${m.brightness}</strong></span>
    <span class="beige-tag">Tương phản <strong>${m.contrast_std}</strong></span>
    <span class="beige-tag">Bầu trời <strong>${(m.sky_ratio * 100).toFixed(1)}%</strong></span>
    <span class="beige-tag">Chân trời <strong>${m.horizon_adj}</strong></span>
    <span class="beige-tag">Mật độ cạnh <strong>${(m.edge_density * 100).toFixed(2)}%</strong></span>
    <span class="beige-tag">Độ mịn <strong>${m.smoothness}</strong></span>
    <span class="beige-tag">Entropy <strong>${m.entropy}</strong></span>
    <span class="beige-tag">Độ chói <strong>${(m.glare_area * 100).toFixed(2)}%</strong></span>
  `;
}

function getSliderWeights() {
  const wc = parseFloat($("w-color").value);
  const wl = parseFloat($("w-light").value);
  const wla = parseFloat($("w-layout").value);
  const ws = parseFloat($("w-surface").value);
  const wsp = parseFloat($("w-spatial").value);
  const sum = wc + wl + wla + ws + wsp;
  if (sum <= 0) {
    return { color: 0.2, light: 0.2, layout: 0.2, surface: 0.2, spatial: 0.2 };
  }
  return {
    color: wc / sum,
    light: wl / sum,
    layout: wla / sum,
    surface: ws / sum,
    spatial: wsp / sum,
  };
}

function syncSliderLabels() {
  const w = getSliderWeights();
  $("lbl-w-color").textContent = w.color.toFixed(2);
  $("lbl-w-light").textContent = w.light.toFixed(2);
  $("lbl-w-layout").textContent = w.layout.toFixed(2);
  $("lbl-w-surface").textContent = w.surface.toFixed(2);
  $("lbl-w-spatial").textContent = w.spatial.toFixed(2);
}

function switchMainView(view) {
  state.activeView = view;
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === view);
  });
  $("view-search").classList.toggle("hidden", view !== "search");
  $("view-catalog").classList.toggle("hidden", view !== "catalog");
  $("search-topbar-controls").classList.toggle("hidden", view !== "search");
  if (view !== "search") {
    $("weights-bar").classList.add("hidden");
  } else if ($("mode-select").value === "custom") {
    $("weights-bar").classList.remove("hidden");
  }
  if (view === "catalog" && !state.catalogLoaded) {
    loadCatalogVideos();
  }
}

function switchViewMode(vmode) {
  state.viewMode = vmode;
  document.querySelectorAll(".vmode-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.vmode === vmode);
  });
  $("input-panel-title").textContent = vmode === "steps" ? "Ảnh đầu vào (Tiền xử lý T1)" : "Ảnh đầu vào";
  if (state.lastResponse) {
    renderInputArea();
    renderMatchedStage();
    renderDetail();
  }
}

async function loadMeta() {
  try {
    const res = await fetch("/api/meta");
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Không thể kết nối tới máy chủ");
    state.meta = data;

    const wDef = data.default_weights;
    $("w-color").value = wDef.color;
    $("w-light").value = wDef.light;
    $("w-layout").value = wDef.layout;
    $("w-surface").value = wDef.surface;
    $("w-spatial").value = wDef.spatial;
    syncSliderLabels();

    initCatalogFilters(data.classes, data.n_videos);
  } catch (err) {
    showToast(err.message, 4000);
  }
}

async function runSearch(payload) {
  const mode = $("mode-select").value;
  const body = { ...payload, mode, top_k: 5 };
  if (mode === "custom") {
    body.weights = getSliderWeights();
  }

  try {
    const res = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Truy vấn thất bại");

    state.lastResponse = data;
    state.cachedFRaw = data.query.f_raw;
    if (data.query.preview_orig) {
      state.cachedPreviewOrig = data.query.preview_orig;
      state.cachedPreviewCrop = data.query.preview_crop;
      state.cachedOrigSize = data.query.orig_size;
      state.cachedFilename = data.query.filename;
    }
    if (data.query.intermediates) {
      state.cachedIntermediates = data.query.intermediates;
    }

    if (data.extract_ms > 0) {
      $("t-extract").textContent = data.extract_ms.toFixed(1);
    }
    $("t-query").textContent = data.query_ms.toFixed(2);
    $("topbar-timing").classList.remove("hidden");

    $("panel-matched-stage").classList.remove("hidden");
    $("panel-detail").classList.remove("hidden");

    state.selectedRankIdx = 0;
    state.popOpen = true;
    renderInputArea();
    renderDomainAlert(data.domain_alert);
    renderTop5Compact();
    renderVideoPop();
    renderMatchedStage();
    renderDetail();
  } catch (err) {
    showToast(err.message, 4000);
  }
}

function renderInputArea() {
  $("dropzone-empty").classList.add("hidden");
  $("panel-input").classList.remove("action-card-accent");
  $("btn-upload-inline").classList.remove("hidden");

  const isSteps = state.viewMode === "steps";
  $("input-normal-view").classList.toggle("hidden", isSteps);
  $("input-steps-view").classList.toggle("hidden", !isSteps);

  const qm = state.lastResponse?.query?.metrics;
  if (state.cachedPreviewOrig) {
    $("img-orig").src = state.cachedPreviewOrig;
    const sz = state.cachedOrigSize ? ` (${state.cachedOrigSize.width}×${state.cachedOrigSize.height})` : "";
    $("cap-orig").textContent = `${state.cachedFilename || "Ảnh gốc"}${sz}`;
  }
  $("input-metrics-bar").innerHTML = renderMetricsStrip(qm);

  if (!isSteps) return;
  const sz = state.cachedOrigSize ? `${state.cachedOrigSize.width}×${state.cachedOrigSize.height}` : "";
  $("input-steps-view").innerHTML = `
    <div class="input-steps-pair">
      <div class="compare-side">
        <span class="compare-side-label">Ảnh gốc (${escapeHtml(state.cachedFilename)} ${sz})</span>
        <img src="${state.cachedPreviewOrig}" alt="Ảnh gốc" />
      </div>
      <div class="compare-side">
        <span class="compare-side-label">Khung chuẩn hóa 16:9 (320×180)</span>
        <img src="${state.cachedPreviewCrop}" alt="Khung 16:9" />
      </div>
    </div>
    <div class="tag-strip">${renderMetricsStrip(qm)}</div>
  `;
}

function renderDomainAlert(alertObj) {
  const el = $("domain-alert-banner");
  if (!alertObj || alertObj.level !== "warning") {
    el.classList.add("hidden");
    el.innerHTML = "";
    return;
  }
  el.classList.remove("hidden");
  el.innerHTML = `
    <div class="action-card-title">${escapeHtml(alertObj.title)}</div>
    <div class="action-card-msg">${escapeHtml(alertObj.message)}</div>
  `;
}

function selectVideo(idx) {
  if (!state.lastResponse || !state.lastResponse.results[idx]) return;
  state.selectedRankIdx = idx;
  state.popOpen = true;
  renderTop5Compact();
  renderVideoPop();
  renderMatchedStage();
  renderDetail();
}

function renderTop5Compact() {
  const box = $("top5-compact-list");
  const results = state.lastResponse?.results || [];
  if (!results.length) {
    box.innerHTML = `<div class="empty-state-sm">Tải ảnh lên để xem 5 video giống nhất.</div>`;
    return;
  }

  box.innerHTML = results
    .map((r, idx) => {
      const isActive = idx === state.selectedRankIdx ? "active" : "";
      const pctCls = r.similarity_pct < 56 ? "is-low" : "";
      return `
        <div class="top5-item ${isActive}" data-idx="${idx}">
          <div class="top5-item-left">
            <span class="rank-numeral">${r.rank}</span>
            <div class="top5-text">
              <div class="top5-class-row">
                <span class="top5-class">${escapeHtml(r.class_name)}</span>
                <span class="top5-pct ${pctCls}">${r.similarity_pct}%</span>
              </div>
              <span class="clip-name" title="${escapeHtml(r.clip_name)}">${escapeHtml(r.clip_name)}</span>
            </div>
          </div>
          <button class="btn-link btn-copy" data-clip="${escapeHtml(r.clip_name)}" type="button">Copy</button>
        </div>
      `;
    })
    .join("");

  box.querySelectorAll(".top5-item").forEach((row) => {
    row.addEventListener("click", (e) => {
      if (e.target.classList.contains("btn-copy")) return;
      selectVideo(parseInt(row.dataset.idx, 10));
    });
  });

  box.querySelectorAll(".btn-copy").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      copyText(btn.dataset.clip);
    });
  });
}

function renderVideoPop() {
  const panel = $("panel-video-pop");
  const resp = state.lastResponse;
  if (!resp || !resp.results.length || !state.popOpen) {
    panel.classList.add("hidden");
    return;
  }

  const r = resp.results[state.selectedRankIdx] || resp.results[0];
  panel.classList.remove("hidden");
  $("pop-title").textContent = `Hạng ${r.rank}: ${r.class_name}`;

  const compsHtml = r.components
    .map((c) => {
      const pct = (c.sim * 100).toFixed(1);
      return `
        <div class="pop-comp-item">
          <div class="pop-comp-top">
            <span>${escapeHtml(c.label)} (w=${c.weight})</span>
            <strong>${pct}%</strong>
          </div>
          <div class="meter-track">
            <div class="meter-fill" style="width:${pct}%;background:${COMP_COLORS[c.key]}"></div>
          </div>
        </div>
      `;
    })
    .join("");

  const srcLink = r.source_url
    ? `<a href="${escapeHtml(r.source_url)}" target="_blank" rel="noopener">${escapeHtml(r.source_id)}</a>`
    : escapeHtml(r.source_id);

  $("video-pop-body").innerHTML = `
    <div>
      <div class="pop-head-title">${escapeHtml(r.name_vi)} (${escapeHtml(r.class_name)})</div>
      <div class="clip-name" title="${escapeHtml(r.clip_name)}">${escapeHtml(r.clip_name)}</div>
    </div>

    <div class="pop-sim-row">
      <span>Tương đồng <strong>${r.similarity_pct}%</strong></span>
      <span style="color:var(--muted)">D = ${Number(r.dist).toFixed(4)}</span>
    </div>
    <div class="meter-track">
      <div class="meter-fill" style="width:${Math.min(100, r.similarity_pct)}%;background:${simBarColor(r.similarity_pct)}"></div>
    </div>

    <div class="pop-comp-list">${compsHtml}</div>

    <div class="pop-kv">
      <span>Nhóm cảnh</span><strong>${escapeHtml(r.group_name)}</strong>
      <span>Frame tương đồng</span><strong>KF #${r.keyframe_id}, ${r.time_sec}s</strong>
      <span>Video ID</span><strong>#${r.video_id}</strong>
      <span>Nguồn gốc</span><strong>${srcLink}</strong>
      <span>Định dạng</span><strong>${r.width}×${r.height}, ${r.fps}fps, ${r.duration}s</strong>
    </div>
  `;
}

async function fetchKeyframeSteps(kfid) {
  if (state.kfStepsCache[kfid]) return state.kfStepsCache[kfid];
  const res = await fetch(`/api/keyframe_steps/${kfid}`);
  if (!res.ok) return null;
  const data = await res.json();
  state.kfStepsCache[kfid] = data;
  return data;
}

async function renderMatchedStage() {
  const resp = state.lastResponse;
  if (!resp || !resp.results.length) return;
  const r = resp.results[state.selectedRankIdx] || resp.results[0];
  const isSteps = state.viewMode === "steps";

  $("stage-title").textContent = `#${r.rank} ${r.class_name} (${r.name_vi})`;
  $("stage-badge").className = `beige-tag ${simTagClass(r.similarity_pct)}`;
  $("stage-badge").textContent = `S = ${r.similarity.toFixed(3)} (${r.similarity_pct}%)`;

  $("stage-normal-body").classList.toggle("hidden", isSteps);
  $("stage-steps-body").classList.toggle("hidden", !isSteps);

  if (!isSteps) {
    $("stage-normal-body").innerHTML = `
      <div class="stage-media-col">
        <div class="stage-media-frame">
          <img src="${r.keyframe_url}" alt="Frame tương đồng" />
        </div>
        <div class="stage-media-foot">
          <strong>Frame tương đồng (KF #${r.keyframe_id}, ${r.time_sec}s)</strong>
        </div>
      </div>

      <div class="stage-media-col">
        <div class="stage-media-frame">
          <video id="stage-video" controls preload="metadata" src="${r.video_url}"></video>
        </div>
        <div class="stage-media-foot">
          <button id="btn-seek-best" class="btn-primary" type="button">Tới ${r.time_sec}s</button>
          <span class="clip-name">${escapeHtml(r.clip_name)}</span>
        </div>
      </div>
    `;
    bindStageVideo(r.time_sec);
  } else {
    const qVis = state.cachedIntermediates;
    let kfVis = r.kf_steps || state.kfStepsCache[r.keyframe_id];
    if (!kfVis) {
      $("stage-steps-body").innerHTML = `<div class="empty-state-sm">Đang tạo bản đồ so sánh các bước...</div>`;
      kfVis = await fetchKeyframeSteps(r.keyframe_id);
    }
    if (!qVis || !kfVis || state.viewMode !== "steps") {
      $("stage-steps-body").innerHTML = `<div class="empty-state-sm">Không lấy được ảnh các bước.</div>`;
      return;
    }

    const qm = qVis.metrics || {};
    const km = kfVis.metrics || {};
    const sg = r.subgroups_compare || {};

    const pairs = [
      {
        title: "2.2.2 Lược đồ màu HSV 27 ô",
        imgKey: "img_hsv27",
        sgKeys: ["hsv27"],
        qCap: "Phân vùng 27 ô màu HSV",
        kCap: "Phân vùng 27 ô màu HSV",
      },
      {
        title: "2.2.3 Tỉ lệ năm nhóm màu (Đỏ, Cam, Vàng, Lục, Lam)",
        imgKey: "img_color5",
        sgKeys: ["color5"],
        qCap: "Bản đồ 5 nhóm màu chính",
        kCap: "Bản đồ 5 nhóm màu chính",
      },
      {
        title: "2.2.5 Màu theo 3 dải ngang (Trên, Giữa, Dưới)",
        imgKey: "img_spatial3",
        sgKeys: ["band_top", "band_mid", "band_bot"],
        qCap: "3 dải ngang ảnh đầu vào",
        kCap: "3 dải ngang frame tương đồng",
      },
      {
        title: "2.3.4 Độ sáng theo lưới 3×3",
        imgKey: "img_grid9",
        sgKeys: ["grid9"],
        qCap: `Độ sáng TB: ${qm.brightness}, tương phản: ${qm.contrast_std}`,
        kCap: `Độ sáng TB: ${km.brightness}, tương phản: ${km.contrast_std}`,
      },
      {
        title: "2.4.4 Vùng sáng mạnh quanh nguồn chói (Độ chói)",
        imgKey: "img_glare",
        sgKeys: ["glare"],
        qCap: `Diện tích: ${(qm.glare_area * 100).toFixed(2)}%, tròn: ${qm.glare_roundness}, quầng: ${qm.glare_halo}`,
        kCap: `Diện tích: ${(km.glare_area * 100).toFixed(2)}%, tròn: ${km.glare_roundness}, quầng: ${km.glare_halo}`,
      },
      {
        title: "2.3.2 Đường chân trời và đường viền trời",
        imgKey: "img_horizon",
        sgKeys: ["horizon"],
        qCap: `Chân trời y' = ${qm.horizon_adj}, độ rõ: ${qm.horizon_clarity}`,
        kCap: `Chân trời y' = ${km.horizon_adj}, độ rõ: ${km.horizon_clarity}`,
      },
      {
        title: "2.3.3 Mặt nạ và tỉ lệ bầu trời",
        imgKey: "img_sky",
        sgKeys: ["sky"],
        qCap: `Tỉ lệ trời: ${(qm.sky_ratio * 100).toFixed(1)}%, gồ ghề: ${qm.sky_roughness}`,
        kCap: `Tỉ lệ trời: ${(km.sky_ratio * 100).toFixed(1)}%, gồ ghề: ${km.sky_roughness}`,
      },
      {
        title: "2.5 Cạnh Canny và hướng cạnh 8 góc",
        imgKey: "img_edge_orient",
        sgKeys: ["eoh8", "edge_stat"],
        qCap: `Mật độ cạnh: ${(qm.edge_density * 100).toFixed(2)}%, độ sắc: ${qm.edge_sharpness}`,
        kCap: `Mật độ cạnh: ${(km.edge_density * 100).toFixed(2)}%, độ sắc: ${km.edge_sharpness}`,
      },
      {
        title: "2.6.2 Độ mịn bề mặt (Toán tử Laplace)",
        imgKey: "img_laplace",
        sgKeys: ["smooth_ent"],
        qCap: `Độ mịn: ${qm.smoothness}, Entropy: ${qm.entropy}`,
        kCap: `Độ mịn: ${km.smoothness}, Entropy: ${km.entropy}`,
      },
      {
        title: "2.6.4 Mẫu nhị phân cục bộ (Bản đồ nhãn LBP)",
        imgKey: "img_lbp",
        sgKeys: ["lbp59"],
        qCap: "Bản đồ 59 nhãn kết cấu cục bộ",
        kCap: "Bản đồ 59 nhãn kết cấu cục bộ",
      },
      {
        title: "2.6.5 Ma trận đồng xuất hiện (Ảnh lượng tử 16 mức GLCM)",
        imgKey: "img_glcm16",
        sgKeys: ["glcm3"],
        qCap: `Tương phản: ${qm.glcm_contrast}, đồng nhất: ${qm.glcm_homogeneity}, năng lượng: ${qm.glcm_energy}`,
        kCap: `Tương phản: ${km.glcm_contrast}, đồng nhất: ${km.glcm_homogeneity}, năng lượng: ${km.glcm_energy}`,
      },
    ];

    const pairsHtml = pairs
      .map((p) => {
        const pct = computeGroupSimPct(sg, p.sgKeys, r.similarity_pct);
        const cls = simTagClass(pct);
        const col = simBarColor(pct);
        return `
          <div class="compare-pair-card">
            <div class="compare-pair-head">
              <span class="compare-pair-title">${escapeHtml(p.title)}</span>
              <span class="beige-tag ${cls}">Giống ${pct.toFixed(1)}%</span>
            </div>
            <div class="meter-track">
              <div class="meter-fill" style="width:${Math.min(100, pct)}%;background:${col}"></div>
            </div>
            <div class="compare-pair-grid">
              <div class="compare-side">
                <span class="compare-side-label">Ảnh đầu vào</span>
                <img src="${qVis[p.imgKey]}" alt="${escapeHtml(p.title)}" />
                <small>${escapeHtml(p.qCap)}</small>
              </div>
              <div class="compare-side">
                <span class="compare-side-label">Frame tương đồng (KF #${r.keyframe_id}, ${r.time_sec}s)</span>
                <img src="${kfVis[p.imgKey]}" alt="${escapeHtml(p.title)}" />
                <small>${escapeHtml(p.kCap)}</small>
              </div>
            </div>
          </div>
        `;
      })
      .join("");

    $("stage-steps-body").innerHTML = `
      <div class="stage-body" style="padding:0;">
        <div class="stage-media-col">
          <div class="stage-media-frame">
            <img src="${r.keyframe_url}" alt="Frame tương đồng" />
          </div>
          <div class="stage-media-foot">
            <strong>Frame tương đồng (KF #${r.keyframe_id}, ${r.time_sec}s)</strong>
          </div>
        </div>
        <div class="stage-media-col">
          <div class="stage-media-frame">
            <video id="stage-video" controls preload="metadata" src="${r.video_url}"></video>
          </div>
          <div class="stage-media-foot">
            <button id="btn-seek-best" class="btn-primary" type="button">Tới ${r.time_sec}s</button>
            <span class="clip-name">${escapeHtml(r.clip_name)}</span>
          </div>
        </div>
      </div>
      <div class="tag-strip" style="margin-top:0;">${renderMetricsStrip(r.kf_metrics)}</div>
      <div>
        <h3 class="section-subhead">So sánh trực quan 11 nhóm đặc trưng</h3>
        <div class="compare-pairs-list">${pairsHtml}</div>
      </div>
    `;
    bindStageVideo(r.time_sec);
  }
}

function bindStageVideo(bestSec) {
  const videoEl = $("stage-video");
  if (!videoEl) return;
  const seekTo = (sec) => {
    const go = () => {
      videoEl.currentTime = Math.max(0, sec);
      videoEl.play().catch(() => {});
    };
    if (videoEl.readyState >= 1) go();
    else videoEl.addEventListener("loadedmetadata", go, { once: true });
  };
  const btn = $("btn-seek-best");
  if (btn) btn.addEventListener("click", () => seekTo(bestSec));
  window._seekStageVideo = seekTo;
}

function switchDetailTab(dtab) {
  state.activeDetailTab = dtab;
  document.querySelectorAll(".dtab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.dtab === dtab);
  });
  if (state.lastResponse) {
    renderDetail();
  }
}

function renderStackedTop5Chart(resp) {
  const results = resp.results || [];
  if (!results.length) return "";

  const keys = ["color", "light", "layout", "surface", "spatial"];
  const rowTotals = results.map((item) => {
    const map = {};
    let sum = 0;
    for (const c of item.components || []) {
      const val = Math.max(0, Number(c.weight) * Number(c.dist_scaled));
      map[c.key] = val;
      sum += val;
    }
    return { item, map, sum: sum || Number(item.dist) || 0.001 };
  });

  const maxSum = Math.max(...rowTotals.map((x) => x.sum), 0.001);

  const legendHtml = keys
    .map(
      (k) => `<span class="legend-item">
        <span class="legend-swatch" style="background:${COMP_COLORS[k]}"></span>
        ${COMP_LABELS[k]}
      </span>`
    )
    .join("");

  const rowsHtml = rowTotals
    .map(({ item, map, sum }, idx) => {
      const sel = idx === state.selectedRankIdx ? "is-selected" : "";
      const segs = keys
        .map((k) => {
          const v = map[k] || 0;
          const pct = (v / maxSum) * 100;
          if (pct < 0.4) return "";
          return `<div class="stacked-seg" style="width:${pct.toFixed(2)}%;background:${COMP_COLORS[k]}" title="${COMP_LABELS[k]}: ${v.toFixed(4)}"></div>`;
        })
        .join("");

      return `
        <div class="stacked-row ${sel}" data-rank-idx="${idx}">
          <span class="stacked-label ${sel}" title="${escapeHtml(item.clip_name)}">#${item.rank} ${escapeHtml(item.class_name)}</span>
          <div class="stacked-bar-wrap">${segs}</div>
          <span class="stacked-total">${Number(item.dist).toFixed(4)}</span>
        </div>`;
    })
    .join("");

  return `
    <div>
      <h3 class="section-subhead">Phân rã khoảng cách L1 của Top 5 theo 5 bộ đặc trưng</h3>
      <div class="stacked-legend">${legendHtml}</div>
      <div class="stacked-list">${rowsHtml}</div>
    </div>
  `;
}

function renderDetail() {
  const resp = state.lastResponse;
  if (!resp || !resp.results.length) return;
  const r = resp.results[state.selectedRankIdx] || resp.results[0];
  const qm = resp.query?.metrics || {};
  const km = r.kf_metrics || {};
  const tab = state.activeDetailTab;

  if (tab === "report") {
    const charts = state.meta?.report_charts || [];
    const selectedChart = charts.find((c) => c.key === state.reportChartKey) || charts[0];
    const optionsHtml = charts
      .map(
        (c) => `<option value="${escapeHtml(c.key)}" ${c.key === state.reportChartKey ? "selected" : ""}>${escapeHtml(c.label)}</option>`
      )
      .join("");

    const ts = Date.now();
    const urlQuery = `/api/report_chart/${encodeURIComponent(state.reportChartKey)}?target=query&ts=${ts}`;
    const urlKf = `/api/report_chart/${encodeURIComponent(state.reportChartKey)}?target=kf&keyframe_id=${r.keyframe_id}&ts=${ts}`;

    const simPct = computeGroupSimPct(r.subgroups_compare, selectedChart?.subgroups, r.similarity_pct);
    const simCls = simTagClass(simPct);
    const simBadgeHtml = `<span class="beige-tag ${simCls}">Mức độ giống: ${simPct.toFixed(1)}%</span>`;

    let chartsBody = "";
    if (state.reportChartTarget === "both") {
      chartsBody = `
        <div class="report-compare-stack">
          <div class="report-chart-stage">
            <div class="report-chart-head">
              <span>Ảnh đầu vào</span>
              <a class="btn-outline" href="${urlQuery}" download="${escapeHtml(state.reportChartKey)}_dau_vao.png" style="padding:4px 12px;font-size:12.5px;">Tải PNG</a>
            </div>
            <img class="report-chart-img" src="${urlQuery}" alt="Biểu đồ Ảnh đầu vào" />
          </div>
          <div class="report-chart-stage">
            <div class="report-chart-head">
              <span>Frame tương đồng (#${r.rank} ${escapeHtml(r.class_name)}, KF #${r.keyframe_id}, ${r.time_sec}s)</span>
              <a class="btn-outline" href="${urlKf}" download="${escapeHtml(state.reportChartKey)}_kf${r.keyframe_id}.png" style="padding:4px 12px;font-size:12.5px;">Tải PNG</a>
            </div>
            <img class="report-chart-img" src="${urlKf}" alt="Biểu đồ Frame tương đồng" />
          </div>
        </div>`;
    } else if (state.reportChartTarget === "query") {
      chartsBody = `
        <div class="report-chart-stage">
          <div class="report-chart-head">
            <span>Ảnh đầu vào</span>
            <a class="btn-outline" href="${urlQuery}" download="${escapeHtml(state.reportChartKey)}_dau_vao.png" style="padding:4px 12px;font-size:12.5px;">Tải PNG</a>
          </div>
          <img class="report-chart-img" src="${urlQuery}" alt="Biểu đồ Ảnh đầu vào" />
        </div>`;
    } else {
      chartsBody = `
        <div class="report-chart-stage">
          <div class="report-chart-head">
            <span>Frame tương đồng (#${r.rank} ${escapeHtml(r.class_name)}, KF #${r.keyframe_id}, ${r.time_sec}s)</span>
            <a class="btn-outline" href="${urlKf}" download="${escapeHtml(state.reportChartKey)}_kf${r.keyframe_id}.png" style="padding:4px 12px;font-size:12.5px;">Tải PNG</a>
          </div>
          <img class="report-chart-img" src="${urlKf}" alt="Biểu đồ Frame tương đồng" />
        </div>`;
    }

    $("detail-content").innerHTML = `
      <div>
        <div class="report-chart-toolbar">
          <div class="report-chart-controls">
            <select id="report-chart-select">${optionsHtml}</select>
            <select id="report-chart-target">
              <option value="both" ${state.reportChartTarget === "both" ? "selected" : ""}>So sánh cả 2 (Đầu vào & Frame tương đồng)</option>
              <option value="query" ${state.reportChartTarget === "query" ? "selected" : ""}>Chỉ ảnh đầu vào</option>
              <option value="kf" ${state.reportChartTarget === "kf" ? "selected" : ""}>Chỉ frame tương đồng</option>
            </select>
          </div>
          ${simBadgeHtml}
        </div>
        ${chartsBody}
      </div>`;

    $("report-chart-select").addEventListener("change", (e) => {
      state.reportChartKey = e.target.value;
      renderDetail();
    });
    $("report-chart-target").addEventListener("change", (e) => {
      state.reportChartTarget = e.target.value;
      renderDetail();
    });
    return;
  }

  const simListHtml = (r.top_similar_5 || [])
    .map(
      (it) => `<div class="diff-row">
        <div><strong>${escapeHtml(it.label)}</strong> <span class="diff-set">(${escapeHtml(it.set_label)})</span></div>
        <span class="diff-val ok">lệch ${it.diff.toFixed(3)}</span>
      </div>`
    )
    .join("");

  const diffListHtml = (r.top_diff_5 || [])
    .map(
      (it) => `<div class="diff-row">
        <div><strong>${escapeHtml(it.label)}</strong> <span class="diff-set">(${escapeHtml(it.set_label)})</span></div>
        <span class="diff-val err">lệch ${it.diff.toFixed(3)}</span>
      </div>`
    )
    .join("");

  const subgroupsList = r.subgroups_list || [];
  let sumDims = 0;
  let sumWeight = 0;
  const subgroupRows = subgroupsList
    .map((g) => {
      sumDims += Number(g.n_dims || 0);
      sumWeight += Number(g.weight || 0);
      const col = simBarColor(g.sim_pct);
      return `<tr>
        <td><strong>${escapeHtml(g.label)}</strong></td>
        <td><span class="beige-tag">${escapeHtml(g.set_label)}</span></td>
        <td class="num">${g.n_dims}</td>
        <td class="num">${g.weight.toFixed(2)}</td>
        <td class="num" style="min-width:140px;">
          <div style="display:flex;align-items:center;justify-content:flex-end;gap:10px;">
            <div class="meter-track" style="width:74px;">
              <div class="meter-fill" style="width:${Math.min(100, g.sim_pct)}%;background:${col}"></div>
            </div>
            <strong style="color:${col};min-width:44px;text-align:right;">${g.sim_pct.toFixed(1)}%</strong>
          </div>
        </td>
      </tr>`;
    })
    .join("");

  const compareSpec = [
    ["Độ sáng trung bình", "brightness"],
    ["Tương phản độ lệch chuẩn", "contrast_std"],
    ["Diện tích vùng chói", "glare_area"],
    ["Vị trí chân trời y'", "horizon_adj"],
    ["Độ rõ chân trời", "horizon_clarity"],
    ["Tỉ lệ bầu trời", "sky_ratio"],
    ["Mật độ cạnh", "edge_density"],
    ["Độ mịn bề mặt", "smoothness"],
    ["Entropy mức xám", "entropy"],
    ["GLCM Tương phản", "glcm_contrast"],
    ["GLCM Độ đồng nhất", "glcm_homogeneity"],
    ["GLCM Năng lượng", "glcm_energy"],
  ];

  const compareRows = compareSpec
    .map(([lbl, key]) => {
      const a = Number(qm[key] ?? 0);
      const b = Number(km[key] ?? 0);
      const diff = Math.abs(a - b);
      return `<tr>
        <td>${lbl}</td>
        <td class="num"><strong>${a}</strong></td>
        <td class="num"><strong>${b}</strong></td>
        <td class="num">${diff.toFixed(4)}</td>
      </tr>`;
    })
    .join("");

  const kfStripHtml = r.keyframes
    .map((k) => {
      const cls = k.is_best ? "kf-card best" : "kf-card";
      const tag = k.is_best ? "Khớp nhất · " : "";
      return `
        <div class="${cls}" data-time="${k.time_sec}">
          <img src="${k.image_url}" alt="${k.time_sec}s" loading="lazy" />
          <div class="kf-card-info">
            <strong>${tag}${k.time_sec}s</strong>
            <span>${(k.similarity * 100).toFixed(0)}%</span>
          </div>
        </div>
      `;
    })
    .join("");

  let stepsNormHtml = "";
  if (state.viewMode === "steps") {
    const w = resp.weights_used;
    const sc = resp.scales;
    const setRows = [
      ["color", "Màu sắc", 35],
      ["light", "Ánh sáng", 17],
      ["layout", "Bố cục", 13],
      ["surface", "Bề mặt", 66],
      ["spatial", "Màu 3 dải", 27],
    ]
      .map(
        ([k, lbl, nd]) => `
        <tr>
          <td><strong>${lbl}</strong></td>
          <td class="num">${nd}</td>
          <td class="num">${sc[k]}</td>
          <td class="num">${w[k]}</td>
          <td class="num"><strong>${(w[k] / sc[k]).toFixed(4)}</strong></td>
        </tr>`
      )
      .join("");

    const normRows = (resp.query.norm_table || [])
      .map(
        (row) => `
        <tr>
          <td class="num">${row.dim_index}</td>
          <td>${escapeHtml(row.label)}</td>
          <td>${escapeHtml(row.set_label)}</td>
          <td class="num">${row.raw}</td>
          <td class="num">${row.p01} .. ${row.p99}</td>
          <td class="num"><strong>${row.norm.toFixed(3)}</strong></td>
        </tr>`
      )
      .join("");

    stepsNormHtml = `
      <details class="fold-card" open>
        <summary>
          <span class="fold-left"><span class="fold-arrow">▸</span>T3: Thang s và trọng số 5 bộ đặc trưng</span>
          <span class="fold-meta">158 chiều</span>
        </summary>
        <div class="fold-body">
          <table class="meta-table">
            <thead><tr><th>Bộ</th><th class="num">Số chiều</th><th class="num">Thang s</th><th class="num">Trọng số w</th><th class="num">Hệ số w / s</th></tr></thead>
            <tbody>${setRows}</tbody>
          </table>
        </div>
      </details>

      <details class="fold-card">
        <summary>
          <span class="fold-left"><span class="fold-arrow">▸</span>T3: Bảng chuẩn hóa phân vị 1..99 cho 64 chiều vô hướng</span>
          <span class="fold-meta">64 chiều</span>
        </summary>
        <div class="fold-body">
          <div class="norm-table-wrap">
            <table class="meta-table">
              <thead><tr><th class="num">#</th><th>Đặc trưng</th><th>Bộ</th><th class="num">Gốc</th><th class="num">Biên p01..p99</th><th class="num">Sau chuẩn hóa</th></tr></thead>
              <tbody>${normRows}</tbody>
            </table>
          </div>
        </div>
      </details>
    `;
  }

  $("detail-content").innerHTML = `
    ${renderStackedTop5Chart(resp)}

    <div class="two-col-grid">
      <div class="sub-block">
        <h3 class="section-subhead">Top 5 đặc trưng giống nhau nhất</h3>
        <div class="diff-list">${simListHtml}</div>
      </div>
      <div class="sub-block">
        <h3 class="section-subhead">Top 5 đặc trưng khác nhau nhất</h3>
        <div class="diff-list">${diffListHtml}</div>
      </div>
    </div>

    <details class="fold-card" open>
      <summary>
        <span class="fold-left"><span class="fold-arrow">▸</span>Bảng tương đồng 16 nhóm đặc trưng (#${r.rank} ${escapeHtml(r.class_name)})</span>
        <span class="fold-meta">${r.similarity_pct}% tổng thể</span>
      </summary>
      <div class="fold-body">
        <table class="meta-table">
          <thead>
            <tr>
              <th>Nhóm đặc trưng</th>
              <th>Bộ</th>
              <th class="num">Số chiều</th>
              <th class="num">Trọng số</th>
              <th class="num">Mức độ giống</th>
            </tr>
          </thead>
          <tbody>${subgroupRows}</tbody>
          <tfoot>
            <tr>
              <td>Tổng</td>
              <td>5 bộ</td>
              <td class="num">${sumDims}</td>
              <td class="num">${sumWeight.toFixed(2)}</td>
              <td class="num">${r.similarity_pct}%</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </details>

    <details class="fold-card">
      <summary>
        <span class="fold-left"><span class="fold-arrow">▸</span>So sánh 12 thông số trực tiếp (Ảnh đầu vào và KF #${r.keyframe_id})</span>
        <span class="fold-meta">12 chỉ số</span>
      </summary>
      <div class="fold-body">
        <table class="meta-table">
          <thead>
            <tr>
              <th>Đặc trưng</th>
              <th class="num">Ảnh đầu vào</th>
              <th class="num">Frame tương đồng</th>
              <th class="num">Chênh lệch</th>
            </tr>
          </thead>
          <tbody>${compareRows}</tbody>
        </table>
      </div>
    </details>

    <div class="sub-block">
      <h3 class="section-subhead">Keyframes đại diện của video (${r.keyframes.length})</h3>
      <div class="kf-strip">${kfStripHtml}</div>
    </div>

    ${stepsNormHtml}
  `;

  $("detail-content").querySelectorAll(".stacked-row").forEach((row) => {
    row.addEventListener("click", () => {
      const idx = parseInt(row.dataset.rankIdx, 10);
      if (!Number.isNaN(idx)) selectVideo(idx);
    });
  });

  $("detail-content").querySelectorAll(".kf-card").forEach((card) => {
    card.addEventListener("click", () => {
      if (window._seekStageVideo) {
        window._seekStageVideo(parseFloat(card.dataset.time));
      }
    });
  });
}

function initCatalogFilters(classes, totalVideos) {
  const grpSelect = $("cat-group-select");
  const groups = [...new Set(classes.map((c) => c.group_name))];
  grpSelect.innerHTML = `<option value="ALL">Tất cả nhóm cảnh</option>`;
  for (const g of groups) {
    const opt = document.createElement("option");
    opt.value = g;
    opt.textContent = g;
    grpSelect.appendChild(opt);
  }

  const chipsBox = $("class-chips");
  let html = `<button class="class-chip active" data-cid="" type="button">Tất cả <span class="cnt">${totalVideos}</span></button>`;
  for (const c of classes) {
    html += `<button class="class-chip" data-cid="${c.class_id}" type="button">
      ${escapeHtml(c.name)} <span class="cnt">${c.video_count}</span>
    </button>`;
  }
  chipsBox.innerHTML = html;

  chipsBox.querySelectorAll(".class-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      chipsBox.querySelectorAll(".class-chip").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.catClassId = btn.dataset.cid;
      state.catPage = 1;
      loadCatalogVideos();
    });
  });
}

async function loadCatalogVideos() {
  const params = new URLSearchParams({
    page: String(state.catPage),
    page_size: "24",
    sort: state.catSort,
  });
  if (state.catClassId) params.set("class_id", state.catClassId);
  if (state.catGroup && state.catGroup !== "ALL") params.set("group", state.catGroup);
  if (state.catSearch.trim()) params.set("q", state.catSearch.trim());

  try {
    const res = await fetch(`/api/videos?${params.toString()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Lỗi tải danh sách video");

    state.catalogLoaded = true;
    state.catItems = data.items;
    $("catalog-count-badge").textContent = `${data.total.toLocaleString("vi-VN")} video`;
    renderCatalogGrid(data);
  } catch (err) {
    showToast(err.message, 4000);
  }
}

function renderCatalogGrid(data) {
  const grid = $("catalog-grid");
  if (!data.items.length) {
    grid.innerHTML = `<div class="empty-state">Không tìm thấy video nào khớp bộ lọc hiện tại.</div>`;
    $("catalog-pagination").innerHTML = "";
    return;
  }

  grid.innerHTML = data.items
    .map(
      (v, idx) => `
      <div class="cat-card" data-idx="${idx}">
        <div class="cat-thumb">
          <img src="${v.thumb_url}" alt="${escapeHtml(v.clip_name)}" loading="lazy" />
          <span class="cat-class-tag">${escapeHtml(v.class_name)}</span>
        </div>
        <div class="cat-card-body">
          <div class="cat-card-title">${escapeHtml(v.name_vi)}</div>
          <div class="clip-name" title="${escapeHtml(v.clip_name)}">${escapeHtml(v.clip_name)}</div>
          <div class="cat-card-meta">
            <span>#${v.video_id} (${escapeHtml(v.source_id)})</span>
            <span>${v.n_keyframes} khung, ${v.duration}s</span>
          </div>
        </div>
      </div>`
    )
    .join("");

  grid.querySelectorAll(".cat-card").forEach((card) => {
    card.addEventListener("click", () => openVideoModal(state.catItems[parseInt(card.dataset.idx, 10)]));
  });

  const pag = $("catalog-pagination");
  pag.innerHTML = `
    <button id="btn-prev-page" class="btn-outline" type="button" ${data.page <= 1 ? "disabled" : ""}>Trang trước</button>
    <span>Trang <strong>${data.page}</strong> trên ${data.total_pages}</span>
    <button id="btn-next-page" class="btn-outline" type="button" ${data.page >= data.total_pages ? "disabled" : ""}>Trang sau</button>
  `;
  $("btn-prev-page").addEventListener("click", () => {
    if (state.catPage > 1) {
      state.catPage -= 1;
      loadCatalogVideos();
    }
  });
  $("btn-next-page").addEventListener("click", () => {
    if (state.catPage < data.total_pages) {
      state.catPage += 1;
      loadCatalogVideos();
    }
  });
}

function openVideoModal(v) {
  $("modal-title").textContent = `${v.name_vi} (${v.class_name})`;
  const kfHtml = v.keyframes
    .map(
      (k) => `
      <div class="kf-card" data-time="${k.time_sec}" data-kfid="${k.keyframe_id}">
        <img src="${k.image_url}" alt="${k.time_sec}s" />
        <div class="kf-card-info">
          <strong>${k.time_sec}s</strong>
          <button class="btn-link btn-use-kf" data-kfid="${k.keyframe_id}" type="button">Tìm giống</button>
        </div>
      </div>`
    )
    .join("");

  const srcLink = v.source_url
    ? `<a href="${escapeHtml(v.source_url)}" target="_blank" rel="noopener">${escapeHtml(v.source_id)}</a>`
    : escapeHtml(v.source_id);

  $("modal-body").innerHTML = `
    <div class="modal-video-wrap">
      <video id="modal-video" controls preload="metadata" src="${v.video_url}"></video>
    </div>
    <div>
      <h3 class="section-subhead">Chọn một khung hình để tìm video tương đồng (${v.keyframes.length} khung)</h3>
      <div class="kf-strip">${kfHtml}</div>
    </div>
    <table class="meta-table">
      <tbody>
        <tr><th>Tên tệp</th><td>${escapeHtml(v.clip_name)}</td><th>Nhóm cảnh</th><td>${escapeHtml(v.group_name)}</td></tr>
        <tr><th>Nguồn gốc</th><td>${srcLink}</td><th>Định dạng</th><td>${v.width}×${v.height}, ${v.fps} fps, ${v.duration}s</td></tr>
      </tbody>
    </table>
  `;

  const videoEl = $("modal-video");
  $("modal-body").querySelectorAll(".kf-card").forEach((card) => {
    card.addEventListener("click", (e) => {
      if (e.target.classList.contains("btn-use-kf")) return;
      videoEl.currentTime = Math.max(0, parseFloat(card.dataset.time));
      videoEl.play().catch(() => {});
    });
  });

  $("modal-body").querySelectorAll(".btn-use-kf").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const kfid = parseInt(btn.dataset.kfid, 10);
      closeVideoModal();
      switchMainView("search");
      runSearch({ keyframe_id: kfid });
    });
  });

  $("video-modal").classList.remove("hidden");
}

function closeVideoModal() {
  const vid = $("modal-video");
  if (vid) vid.pause();
  $("video-modal").classList.add("hidden");
}

function handleFile(file) {
  if (!file || !file.type.startsWith("image/")) {
    showToast("Vui lòng chọn tệp ảnh hợp lệ (.jpg, .png).");
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    runSearch({ image_b64: reader.result, filename: file.name });
  };
  reader.readAsDataURL(file);
}

function initEvents() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchMainView(btn.dataset.view));
  });

  document.querySelectorAll(".vmode-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchViewMode(btn.dataset.vmode));
  });

  document.querySelectorAll(".dtab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchDetailTab(btn.dataset.dtab));
  });

  $("btn-close-pop").addEventListener("click", () => {
    state.popOpen = false;
    renderVideoPop();
  });

  const triggerUpload = () => $("file-input").click();
  $("btn-upload").addEventListener("click", triggerUpload);
  $("btn-upload-inline").addEventListener("click", triggerUpload);
  $("btn-upload-hero").addEventListener("click", (e) => {
    e.stopPropagation();
    triggerUpload();
  });
  $("btn-browse-catalog").addEventListener("click", (e) => {
    e.stopPropagation();
    switchMainView("catalog");
  });
  $("dropzone-empty").addEventListener("click", triggerUpload);

  $("file-input").addEventListener("change", (e) => {
    if (e.target.files?.[0]) handleFile(e.target.files[0]);
  });

  const dz = $("dropzone");
  dz.addEventListener("dragover", (e) => {
    e.preventDefault();
    dz.classList.add("dragover");
  });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    if (e.dataTransfer.files?.[0]) handleFile(e.dataTransfer.files[0]);
  });

  $("mode-select").addEventListener("change", (e) => {
    const isCustom = e.target.value === "custom";
    $("weights-bar").classList.toggle("hidden", !isCustom);
    if (state.cachedFRaw) {
      runSearch({ cached_f_raw: state.cachedFRaw, filename: state.cachedFilename });
    }
  });

  ["w-color", "w-light", "w-layout", "w-surface", "w-spatial"].forEach((id) => {
    $(id).addEventListener("input", () => {
      syncSliderLabels();
      if (state.cachedFRaw && $("mode-select").value === "custom") {
        clearTimeout(state.weightDebounceTimer);
        state.weightDebounceTimer = setTimeout(() => {
          runSearch({ cached_f_raw: state.cachedFRaw, filename: state.cachedFilename });
        }, 120);
      }
    });
  });

  $("btn-reset-weights").addEventListener("click", () => {
    const w = state.meta?.default_weights || { color: 0.22, light: 0.1, layout: 0.21, surface: 0.26, spatial: 0.21 };
    $("w-color").value = w.color;
    $("w-light").value = w.light;
    $("w-layout").value = w.layout;
    $("w-surface").value = w.surface;
    $("w-spatial").value = w.spatial;
    syncSliderLabels();
    if (state.cachedFRaw && $("mode-select").value === "custom") {
      runSearch({ cached_f_raw: state.cachedFRaw, filename: state.cachedFilename });
    }
  });

  $("cat-search").addEventListener("input", (e) => {
    state.catSearch = e.target.value;
    state.catPage = 1;
    clearTimeout(state.catSearchTimer);
    state.catSearchTimer = setTimeout(loadCatalogVideos, 200);
  });
  $("cat-group-select").addEventListener("change", (e) => {
    state.catGroup = e.target.value;
    state.catPage = 1;
    loadCatalogVideos();
  });
  $("cat-sort-select").addEventListener("change", (e) => {
    state.catSort = e.target.value;
    state.catPage = 1;
    loadCatalogVideos();
  });

  $("modal-close").addEventListener("click", closeVideoModal);
  $("modal-backdrop").addEventListener("click", closeVideoModal);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeVideoModal();
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initEvents();
  loadMeta();
});
