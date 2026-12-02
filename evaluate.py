"""
evaluate.py
Giai doan F - Danh gia he thong tim kiem video (Chuong 6, Muc 8.1..8.6).

Ho tro 2 che do:
  - Mac dinh (online): ket noi PostgreSQL + pgvector, ghi Top 5 vao bang query_result,
    doi chieu numpy vs ham SQL search_videos, tinh P@5 bang SQL, va chay benchmark E7.
  - --offline        : chay truc tiep tu clips_final.csv + keyframes.csv + frame_cache.npz
    + queries.csv (dung dung cong thuc chuan hoa & thang s nhu build_index.py), huu ich
    de chay truoc E1..E5 va xuat bang/hinh khi chua bat PostgreSQL.

Cac thi nghiem:
  E1: So sanh rieng 4 bo vs bo gop trong so deu (Tap A thuong, Tap A khac nguon, Tap B).
  E2: Do luoi 286 to hop trong so (buoc 0.1) tren Tap A khac nguon, kiem chung tren Tap B.
  E3: Anh huong chuan hoa (day du, bo phan vi, bo chia thang, can bang noi bo hist vs scalar).
  E4: So sanh do do (L1, L2, Cosine).
  E5: Anh huong so khung hinh dai dien (tau in {0.10, 0.15, 0.25} x MAX_KF in {1, 3, 5} + giua clip).
  E6: (--with-e6) 3 tham so dac trung (HSV 12x2 vs 8x3, nguong gradient troi 10/20/30, LBP r=1/2).
  E7: (online) Benchmark toc do trich rut, quet tuan tu vs HNSW (EXPLAIN ANALYZE, 100 lan) & recall@50.
"""
import argparse
import csv
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import config
from build_index import (
    build_f_all,
    build_f_all_subgroups,
    compute_percentiles,
    compute_scales,
    compute_subgroup_scales,
    normalize_matrix,
)
from features import extract_features
from keyframes import hist_diff, hsv_hist_27_uniform, resolve_clip_frames_dir

SET_NAMES = ["color", "light", "layout", "surface", "spatial"]
SET_SLICES = {name: (first, first + n) for name, first, n in config.FEATURE_SETS}
SUBGROUP_SLICES = {gname: (first, first + n) for gname, _, first, n in config.FEATURE_SUBGROUPS}
CLASS_ID_TO_NAME = {cid: name for cid, name, _, _ in config.SCENE_CLASSES}
CLASS_NAME_TO_ID = {name: cid for cid, name, _, _ in config.SCENE_CLASSES}
CLASS_ID_TO_GROUP = {cid: (grp if grp else name) for cid, name, _, grp in config.SCENE_CLASSES}


def ensure_dirs():
    tables_dir = config.PROJECT_DIR / "report" / "tables"
    figures_dir = config.REPORT_FIGURES_DIR
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    return tables_dir, figures_dir


def write_csv(path: Path, fieldnames: list, rows: list):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def imread_safe(path: Path):
    buf = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def vec_to_np(v) -> np.ndarray:
    if hasattr(v, "to_numpy"):
        return v.to_numpy().astype(np.float32)
    return np.asarray(v, dtype=np.float32)


# =============================================================================
# 1. NAP DU LIEU (ONLINE POSTGRESQL HOAC OFFLINE TU CACHE)
# =============================================================================
def load_data_offline():
    """Nap video, keyframe, p01/p99, scales, va queries tu file cuc bo (khong can DB)."""
    with open(config.CLIPS_FINAL_CSV, encoding="utf-8-sig") as f:
        csdl_rows = [r for r in csv.DictReader(f) if (r.get("vai_tro") or "").strip().lower() == "csdl"]

    kf_map = defaultdict(list)
    with open(config.KEYFRAMES_CSV, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            kf_map[r["tep"].strip()].append((int(r["chi_so"]), float(r["thoi_diem"])))
    for tep in kf_map:
        kf_map[tep].sort(key=lambda x: x[0])

    cache_npz = np.load(config.FRAME_CACHE_NPZ, allow_pickle=True)
    cache = {
        (str(t), int(idx)): vec.astype(np.float32)
        for t, idx, vec in zip(cache_npz["clip_names"], cache_npz["frame_indices"], cache_npz["features"])
    }

    videos = []
    kf_video_idx = []
    kf_raw_list = []
    kf_time_list = []

    for v_idx, r in enumerate(csdl_rows):
        tep = r["tep"].strip()
        lop = r["lop"].strip()
        cid = CLASS_NAME_TO_ID[lop]
        sid = r["nguon_id"].strip()
        kfs = kf_map.get(tep, [])
        if not kfs:
            continue
        vid_id = v_idx + 1
        videos.append({
            "video_id": vid_id,
            "class_id": cid,
            "class_name": lop,
            "source_id": sid,
            "tep": tep,
            "n_keyframes": len(kfs),
        })
        cur_v_pos = len(videos) - 1
        for chi_so, thoi_diem in kfs:
            vec = cache.get((tep, chi_so))
            if vec is not None:
                kf_video_idx.append(cur_v_pos)
                kf_raw_list.append(vec)
                kf_time_list.append(thoi_diem)

    kf_video_idx = np.array(kf_video_idx, dtype=np.int64)
    kf_video_ids = np.array([videos[i]["video_id"] for i in kf_video_idx], dtype=np.int64)
    kf_raw = np.stack(kf_raw_list, axis=0).astype(np.float32)

    p01, p99, degenerate = compute_percentiles(kf_raw)
    kf_norm = normalize_matrix(kf_raw, p01, p99)
    scales = compute_scales(kf_norm, kf_video_ids)
    weights = dict(config.DEFAULT_WEIGHTS)
    subgroup_scales = compute_subgroup_scales(kf_norm, kf_video_ids)
    subgroup_weights = dict(config.SUBGROUP_WEIGHTS)

    queries = []
    extract_times_ms = []
    with open(config.QUERIES_CSV, encoding="utf-8-sig") as f:
        for q_idx, r in enumerate(csv.DictReader(f), start=1):
            lop = r["lop"].strip()
            qset = r["tap"].strip().upper()
            qpath = Path(r["tep"].strip())
            if not qpath.is_absolute():
                qpath = config.PROJECT_DIR / qpath
            sid = (r.get("nguon_id") or "").strip() or None
            img = imread_safe(qpath)
            if img is None:
                print(f"[BO QUA] Khong doc duoc anh truy van: {qpath}")
                continue
            t0 = time.perf_counter()
            vec = extract_features(img)
            extract_times_ms.append((time.perf_counter() - t0) * 1000.0)
            queries.append({
                "query_id": q_idx,
                "class_id": CLASS_NAME_TO_ID[lop],
                "class_name": lop,
                "query_set": qset,
                "source_id": sid,
                "file_path": str(qpath),
                "f_raw": vec.astype(np.float32),
            })

    return {
        "videos": videos,
        "kf_video_idx": kf_video_idx,
        "kf_raw": kf_raw,
        "kf_norm": kf_norm,
        "p01": p01,
        "p99": p99,
        "degenerate": degenerate,
        "scales": scales,
        "weights": weights,
        "subgroup_scales": subgroup_scales,
        "subgroup_weights": subgroup_weights,
        "queries": queries,
        "extract_times_ms": extract_times_ms,
        "conn": None,
    }


def load_data_online():
    """Nap video, keyframe, tham so va query_image tu PostgreSQL + pgvector."""
    import psycopg2
    from pgvector.psycopg2 import register_vector

    conn = psycopg2.connect(config.DB_DSN)
    register_vector(conn)

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT v.video_id, v.class_id, c.name, v.source_id, v.file_path, v.n_keyframes
            FROM video v
            JOIN scene_class c ON c.class_id = v.class_id
            ORDER BY v.video_id
            """
        )
        v_rows = cur.fetchall()
        videos = []
        vid_to_pos = {}
        for pos, r in enumerate(v_rows):
            vid_to_pos[r[0]] = pos
            videos.append({
                "video_id": int(r[0]),
                "class_id": int(r[1]),
                "class_name": r[2],
                "source_id": r[3],
                "tep": Path(r[4]).name,
                "n_keyframes": int(r[5]),
            })

        cur.execute(
            """
            SELECT video_id, f_raw, f_color, f_light, f_layout, f_surface, f_spatial
            FROM keyframe
            ORDER BY keyframe_id
            """
        )
        kf_rows = cur.fetchall()
        kf_video_idx = np.array([vid_to_pos[r[0]] for r in kf_rows], dtype=np.int64)
        kf_raw = np.stack([vec_to_np(r[1]) for r in kf_rows], axis=0)
        kf_norm = np.stack(
            [
                np.concatenate([
                    vec_to_np(r[2]),
                    vec_to_np(r[3]),
                    vec_to_np(r[4]),
                    vec_to_np(r[5]),
                    vec_to_np(r[6]),
                ])
                for r in kf_rows
            ],
            axis=0,
        )

        cur.execute("SELECT dim_index, p01, p99 FROM feature_dim ORDER BY dim_index")
        dim_rows = cur.fetchall()
        p01 = np.array([float(r[1]) for r in dim_rows], dtype=np.float32)
        p99 = np.array([float(r[2]) for r in dim_rows], dtype=np.float32)

        cur.execute("SELECT set_name, scale, weight FROM feature_set")
        scales = {}
        weights = {}
        for sname, sc, wt in cur.fetchall():
            scales[sname] = float(sc)
            weights[sname] = float(wt)

        cur.execute("SELECT subgroup_name, scale, weight FROM feature_subgroup")
        subgroup_scales = {}
        subgroup_weights = {}
        for gname, sc, wt in cur.fetchall():
            subgroup_scales[gname] = float(sc)
            subgroup_weights[gname] = float(wt)

        cur.execute(
            """
            SELECT q.query_id, q.class_id, c.name, q.query_set, q.source_id, q.file_path, q.f_raw
            FROM query_image q
            JOIN scene_class c ON c.class_id = q.class_id
            ORDER BY q.query_id
            """
        )
        queries = []
        for r in cur.fetchall():
            queries.append({
                "query_id": int(r[0]),
                "class_id": int(r[1]),
                "class_name": r[2],
                "query_set": r[3],
                "source_id": r[4],
                "file_path": r[5],
                "f_raw": vec_to_np(r[6]),
            })

    # Do thoi gian trich rut thuc te tren cac anh truy van
    extract_times_ms = []
    for q in queries:
        img = imread_safe(Path(q["file_path"]))
        if img is not None:
            t0 = time.perf_counter()
            extract_features(img)
            extract_times_ms.append((time.perf_counter() - t0) * 1000.0)

    return {
        "videos": videos,
        "kf_video_idx": kf_video_idx,
        "kf_raw": kf_raw,
        "kf_norm": kf_norm,
        "p01": p01,
        "p99": p99,
        "degenerate": [],
        "scales": scales,
        "weights": weights,
        "subgroup_scales": subgroup_scales,
        "subgroup_weights": subgroup_weights,
        "queries": queries,
        "extract_times_ms": extract_times_ms,
        "conn": conn,
    }


# =============================================================================
# 2. TINH KHOANG CACH & DO DO (P@5, Top1, Hit@5, P@5 nhom, P@5 khac nguon)
# =============================================================================
def compute_set_kf_distances(q_norm: np.ndarray, kf_norm: np.ndarray, scales: dict, metric: str = "l1") -> dict:
    """
    Tra ve dict {set_name: matrix (n_queries, n_keyframes)} khoang cach da chia thang s_b.
    """
    dists = {}
    for sname in SET_NAMES:
        a, b = SET_SLICES[sname]
        Q = q_norm[:, a:b]
        K = kf_norm[:, a:b]
        if metric == "l1":
            # (nq, nkf) tinh theo tung query de tiet kiem RAM
            mat = np.empty((len(Q), len(K)), dtype=np.float32)
            for i in range(len(Q)):
                mat[i] = np.sum(np.abs(K - Q[i]), axis=1)
        elif metric == "l2":
            mat = np.empty((len(Q), len(K)), dtype=np.float32)
            for i in range(len(Q)):
                diff = K - Q[i]
                mat[i] = np.sqrt(np.sum(diff * diff, axis=1))
        else:
            raise ValueError(f"Unsupported set metric: {metric}")
        dists[sname] = mat / float(scales[sname])
    return dists


def aggregate_kf_to_video(kf_dist: np.ndarray, kf_video_idx: np.ndarray, n_videos: int) -> np.ndarray:
    """Gom khoang cach khung hinh (nq, nkf) -> video (nq, n_videos) bang min."""
    nq = kf_dist.shape[0]
    vid_dist = np.full((nq, n_videos), np.inf, dtype=np.float32)
    for i in range(nq):
        np.minimum.at(vid_dist[i], kf_video_idx, kf_dist[i])
    return vid_dist


def rank_top_k(vid_dist: np.ndarray, queries: list, videos: list, top_k: int = 5, exclude_same_source: bool = False):
    """Tra ve list [ [(video_pos, dist), ...] ] do dai n_queries."""
    v_sources = [v["source_id"] for v in videos]
    v_ids = np.array([v["video_id"] for v in videos], dtype=np.int64)
    results = []
    for i, q in enumerate(queries):
        d = vid_dist[i].copy()
        if exclude_same_source and q["source_id"]:
            q_src = q["source_id"]
            for v_pos, s in enumerate(v_sources):
                if s == q_src:
                    d[v_pos] = np.inf
        # Tie-break theo video_id giong ham SQL search_videos (ORDER BY dist, video_id)
        order = np.lexsort((v_ids, d))[:top_k]
        results.append([(int(pos), float(d[pos])) for pos in order])
    return results


def compute_metrics(ranked: list, queries: list, videos: list, query_indices: list = None):
    """Tinh P@5, Top1, Hit@5, P@5 theo nhom va P@5 theo tung lop."""
    if query_indices is None:
        query_indices = list(range(len(queries)))
    if not query_indices:
        return {"n": 0, "p_at_5": 0.0, "top1": 0.0, "hit_at_5": 0.0, "p_at_5_group": 0.0, "by_class": {}}

    p5_list, top1_list, hit5_list, grp_list = [], [], [], []
    by_class = defaultdict(list)

    for idx in query_indices:
        q = queries[idx]
        q_cid = q["class_id"]
        q_grp = CLASS_ID_TO_GROUP[q_cid]
        top5 = ranked[idx][:5]

        rels = [1.0 if videos[vp]["class_id"] == q_cid else 0.0 for vp, _ in top5]
        g_rels = [1.0 if CLASS_ID_TO_GROUP[videos[vp]["class_id"]] == q_grp else 0.0 for vp, _ in top5]

        p5 = float(np.mean(rels))
        p5_list.append(p5)
        top1_list.append(rels[0])
        hit5_list.append(1.0 if max(rels) > 0 else 0.0)
        grp_list.append(float(np.mean(g_rels)))
        by_class[q["class_name"]].append(p5)

    return {
        "n": len(query_indices),
        "p_at_5": float(np.mean(p5_list)),
        "top1": float(np.mean(top1_list)),
        "hit_at_5": float(np.mean(hit5_list)),
        "p_at_5_group": float(np.mean(grp_list)),
        "by_class": {k: float(np.mean(v)) for k, v in sorted(by_class.items())},
    }


def compute_subgroup_kf_dist_total(q_norm: np.ndarray, kf_norm: np.ndarray, subgroup_scales: dict, subgroup_weights: dict) -> np.ndarray:
    """Tinh ma tran khoang cach (nq, nkf) bang dung vector f_all 16 nhom con."""
    q_all = build_f_all_subgroups(q_norm, subgroup_scales, subgroup_weights)
    k_all = build_f_all_subgroups(kf_norm, subgroup_scales, subgroup_weights)
    mat = np.empty((len(q_all), len(k_all)), dtype=np.float32)
    for i in range(len(q_all)):
        mat[i] = np.sum(np.abs(k_all - q_all[i]), axis=1)
    return mat


def eval_kf_dist_matrix(kf_d: np.ndarray, kf_video_idx: np.ndarray, queries: list, videos: list, idx_a: list, idx_b: list):
    vid_d = aggregate_kf_to_video(kf_d, kf_video_idx, len(videos))
    ranked_normal = rank_top_k(vid_d, queries, videos, top_k=5, exclude_same_source=False)
    ranked_xsrc = rank_top_k(vid_d, queries, videos, top_k=5, exclude_same_source=True)
    m_a = compute_metrics(ranked_normal, queries, videos, idx_a)
    m_a_xsrc = compute_metrics(ranked_xsrc, queries, videos, idx_a)
    m_b = compute_metrics(ranked_normal, queries, videos, idx_b)
    return m_a, m_a_xsrc, m_b, ranked_normal, ranked_xsrc


def eval_weights_fast(set_kf_dists: dict, weights: tuple, kf_video_idx: np.ndarray, queries: list, videos: list,
                      idx_a: list, idx_b: list):
    w_c, w_l, w_la, w_s, w_sp = weights
    kf_d = (
        w_c * set_kf_dists["color"]
        + w_l * set_kf_dists["light"]
        + w_la * set_kf_dists["layout"]
        + w_s * set_kf_dists["surface"]
        + w_sp * set_kf_dists["spatial"]
    )
    return eval_kf_dist_matrix(kf_d, kf_video_idx, queries, videos, idx_a, idx_b)


# =============================================================================
# 3. CAC THI NGHIEM E1..E7
# =============================================================================
def run_e1(set_kf_dists, kf_d_active, data, idx_a, idx_b, tables_dir):
    print("\n=== E1: So sanh tung bo dac trung (5 bo) vs bo gop 16 nhom con ===")
    configs = [
        ("color", (1.0, 0.0, 0.0, 0.0, 0.0)),
        ("light", (0.0, 1.0, 0.0, 0.0, 0.0)),
        ("layout", (0.0, 0.0, 1.0, 0.0, 0.0)),
        ("surface", (0.0, 0.0, 0.0, 1.0, 0.0)),
        ("spatial", (0.0, 0.0, 0.0, 0.0, 1.0)),
        ("all_equal", (0.20, 0.20, 0.20, 0.20, 0.20)),
        ("all_active", None),
    ]
    rows_6_2 = []
    saved_rankings = {}
    active_a = active_ax = active_b = None
    active_rxsrc = None

    for cname, w in configs:
        if w is None:
            m_a, m_a_xsrc, m_b, r_norm, r_xsrc = eval_kf_dist_matrix(
                kf_d_active, data["kf_video_idx"], data["queries"], data["videos"], idx_a, idx_b
            )
        else:
            m_a, m_a_xsrc, m_b, r_norm, r_xsrc = eval_weights_fast(
                set_kf_dists, w, data["kf_video_idx"], data["queries"], data["videos"], idx_a, idx_b
            )
        saved_rankings[cname] = r_norm
        if cname == "all_active":
            active_a, active_ax, active_b, active_rxsrc = m_a, m_a_xsrc, m_b, r_xsrc

        rows_6_2.append({
            "config": cname,
            "A_P@5": round(m_a["p_at_5"], 4),
            "A_Top1": round(m_a["top1"], 4),
            "A_Hit@5": round(m_a["hit_at_5"], 4),
            "A_Group_P@5": round(m_a["p_at_5_group"], 4),
            "A_CrossSrc_P@5": round(m_a_xsrc["p_at_5"], 4),
            "A_CrossSrc_Top1": round(m_a_xsrc["top1"], 4),
            "A_CrossSrc_Hit@5": round(m_a_xsrc["hit_at_5"], 4),
            "A_CrossSrc_Group_P@5": round(m_a_xsrc["p_at_5_group"], 4),
            "B_P@5": round(m_b["p_at_5"], 4) if m_b["n"] > 0 else "",
            "B_Top1": round(m_b["top1"], 4) if m_b["n"] > 0 else "",
            "B_Hit@5": round(m_b["hit_at_5"], 4) if m_b["n"] > 0 else "",
            "B_Group_P@5": round(m_b["p_at_5_group"], 4) if m_b["n"] > 0 else "",
        })
        b_str = f" | B P@5={m_b['p_at_5']:.4f} Top1={m_b['top1']:.4f} Grp={m_b['p_at_5_group']:.4f}" if m_b["n"] > 0 else ""
        print(
            f"  {cname:<10} | A P@5={m_a['p_at_5']:.4f} (xSrc={m_a_xsrc['p_at_5']:.4f}, "
            f"xSrc_Grp={m_a_xsrc['p_at_5_group']:.4f}, Top1={m_a_xsrc['top1']:.4f}, Hit5={m_a_xsrc['hit_at_5']:.4f}){b_str}"
        )

    write_csv(tables_dir / "table_6_2_e1_feature_sets.csv", list(rows_6_2[0].keys()), rows_6_2)

    rows_6_3 = []
    for _, cls_name, name_vi, grp in config.SCENE_CLASSES:
        rows_6_3.append({
            "class_name": cls_name,
            "name_vi": name_vi,
            "group_name": grp or "(Doc lap)",
            "A_P@5_normal": round(active_a["by_class"].get(cls_name, 0.0), 4),
            "A_P@5_cross_src": round(active_ax["by_class"].get(cls_name, 0.0), 4),
            "B_P@5": round(active_b["by_class"].get(cls_name, 0.0), 4) if active_b["n"] > 0 else "",
        })
    write_csv(tables_dir / "table_6_3_e1_setA_by_class.csv", list(rows_6_3[0].keys()), rows_6_3)

    return saved_rankings, active_a, active_ax, active_b, active_rxsrc


def run_e2(set_kf_dists, data, idx_a, idx_b, tables_dir):
    print("\n=== E2: Do luoi 1001 to hop trong so 5 bo (buoc 0.1) tren Tap A khac nguon ===")
    grid = []
    for i in range(11):
        for j in range(11 - i):
            for k in range(11 - i - j):
                for l in range(11 - i - j - k):
                    m = 10 - i - j - k - l
                    grid.append((i / 10.0, j / 10.0, k / 10.0, l / 10.0, m / 10.0))
    assert len(grid) == 1001

    a_dists = {s: set_kf_dists[s][idx_a] for s in SET_NAMES}
    a_queries = [data["queries"][i] for i in idx_a]
    n_videos = len(data["videos"])
    v_sources = [v["source_id"] for v in data["videos"]]
    v_cids = np.array([v["class_id"] for v in data["videos"]], dtype=np.int64)
    v_ids = np.array([v["video_id"] for v in data["videos"]], dtype=np.int64)
    q_cids = np.array([q["class_id"] for q in a_queries], dtype=np.int64)

    same_src_mask = np.zeros((len(a_queries), n_videos), dtype=bool)
    for qi, q in enumerate(a_queries):
        if q["source_id"]:
            for vi, s in enumerate(v_sources):
                if s == q["source_id"]:
                    same_src_mask[qi, vi] = True

    best_score = -1.0
    best_dist_to_eq = 1e9
    best_w = (0.20, 0.20, 0.20, 0.20, 0.20)
    top_candidates = []

    for w in grid:
        w_c, w_l, w_la, w_s, w_sp = w
        kf_d = (
            w_c * a_dists["color"]
            + w_l * a_dists["light"]
            + w_la * a_dists["layout"]
            + w_s * a_dists["surface"]
            + w_sp * a_dists["spatial"]
        )
        vid_d = aggregate_kf_to_video(kf_d, data["kf_video_idx"], n_videos)
        vid_d[same_src_mask] = np.inf
        top5_idx = np.argpartition(vid_d, 5, axis=1)[:, :5]
        hits = 0
        for qi in range(len(a_queries)):
            cand = top5_idx[qi]
            cand = cand[np.lexsort((v_ids[cand], vid_d[qi, cand]))][:5]
            hits += int(np.sum(v_cids[cand] == q_cids[qi]))
        p5 = hits / (len(a_queries) * 5.0)
        dist_eq = float(np.sqrt(sum((wi - 0.20) ** 2 for wi in w)))
        top_candidates.append((p5, -dist_eq, w))
        if (p5 > best_score + 1e-12) or (abs(p5 - best_score) <= 1e-12 and dist_eq < best_dist_to_eq):
            best_score = p5
            best_dist_to_eq = dist_eq
            best_w = w

    top_candidates.sort(reverse=True)
    print("  Top 5 to hop 5 bo tren Tap A (khac nguon):")
    for p5, _, w in top_candidates[:5]:
        print(f"    w=(color={w[0]:.1f}, light={w[1]:.1f}, layout={w[2]:.1f}, surface={w[3]:.1f}, spatial={w[4]:.1f}) -> A_xSrc P@5={p5:.4f}")

    eq_a, eq_ax, eq_b, _, _ = eval_weights_fast(
        set_kf_dists, (0.20, 0.20, 0.20, 0.20, 0.20), data["kf_video_idx"], data["queries"], data["videos"], idx_a, idx_b
    )
    tu_a, tu_ax, tu_b, r_tu_norm, _ = eval_weights_fast(
        set_kf_dists, best_w, data["kf_video_idx"], data["queries"], data["videos"], idx_a, idx_b
    )

    adopt = False
    reason = "Chua co Tap B de kiem chung — dung trong so 16 nhom con toi uu LOSO."
    if tu_b["n"] > 0:
        gain = tu_b["p_at_5"] - eq_b["p_at_5"]
        if gain >= 0.05:
            adopt = True
            reason = f"Tap B tang {gain:+.4f} (>= 0.05)."
        else:
            reason = f"Tap B thay doi {gain:+.4f} (< 0.05)."

    rows_6_4 = [
        {
            "config": "all_equal_5set",
            "w_color": 0.20, "w_light": 0.20, "w_layout": 0.20, "w_surface": 0.20, "w_spatial": 0.20,
            "A_P@5": round(eq_a["p_at_5"], 4), "A_CrossSrc_P@5": round(eq_ax["p_at_5"], 4),
            "B_P@5": round(eq_b["p_at_5"], 4) if eq_b["n"] > 0 else "",
            "B_Top1": round(eq_b["top1"], 4) if eq_b["n"] > 0 else "",
            "B_Hit@5": round(eq_b["hit_at_5"], 4) if eq_b["n"] > 0 else "",
            "decision": "Moc so sanh 5 bo deu",
        },
        {
            "config": "all_tuned_5set",
            "w_color": best_w[0], "w_light": best_w[1], "w_layout": best_w[2], "w_surface": best_w[3], "w_spatial": best_w[4],
            "A_P@5": round(tu_a["p_at_5"], 4), "A_CrossSrc_P@5": round(tu_ax["p_at_5"], 4),
            "B_P@5": round(tu_b["p_at_5"], 4) if tu_b["n"] > 0 else "",
            "B_Top1": round(tu_b["top1"], 4) if tu_b["n"] > 0 else "",
            "B_Hit@5": round(tu_b["hit_at_5"], 4) if tu_b["n"] > 0 else "",
            "decision": reason,
        },
    ]
    write_csv(tables_dir / "table_6_4_e2_weights.csv", list(rows_6_4[0].keys()), rows_6_4)
    return best_w, adopt, r_tu_norm


def run_e3_e4(data, q_raw, q_norm, idx_a, idx_b, tables_dir):
    print("\n=== E3 & E4: Anh huong chuan hoa va do do khoang cach ===")
    kf_raw = data["kf_raw"]
    kf_norm = data["kf_norm"]
    kf_vid_idx = data["kf_video_idx"]
    kf_vids = np.array([data["videos"][i]["video_id"] for i in kf_vid_idx], dtype=np.int64)
    n_videos = len(data["videos"])
    scales_full = data["scales"]
    w_eq = (0.25, 0.25, 0.25, 0.25)

    def eval_kf_dist(kf_d, label):
        vid_d = aggregate_kf_to_video(kf_d, kf_vid_idx, n_videos)
        r_norm = rank_top_k(vid_d, data["queries"], data["videos"], 5, False)
        r_xsrc = rank_top_k(vid_d, data["queries"], data["videos"], 5, True)
        ma = compute_metrics(r_norm, data["queries"], data["videos"], idx_a)
        maxs = compute_metrics(r_xsrc, data["queries"], data["videos"], idx_a)
        mb = compute_metrics(r_norm, data["queries"], data["videos"], idx_b)
        b_str = f" | B P@5={mb['p_at_5']:.4f} Top1={mb['top1']:.4f}" if mb["n"] > 0 else ""
        print(f"  {label:<32} | A_xSrc P@5={maxs['p_at_5']:.4f} Top1={maxs['top1']:.4f}{b_str}")
        return {
            "experiment": label.split(":")[0],
            "variant": label,
            "A_P@5": round(ma["p_at_5"], 4),
            "A_CrossSrc_P@5": round(maxs["p_at_5"], 4),
            "A_CrossSrc_Top1": round(maxs["top1"], 4),
            "B_P@5": round(mb["p_at_5"], 4) if mb["n"] > 0 else "",
            "B_Top1": round(mb["top1"], 4) if mb["n"] > 0 else "",
            "B_Hit@5": round(mb["hit_at_5"], 4) if mb["n"] > 0 else "",
        }

    rows = []

    w_act = data["weights"]

    # E3.1 Full (chuan hoa phan vi + chia thang s_b)
    d_full_sets = compute_set_kf_distances(q_norm, kf_norm, scales_full, "l1")
    kf_d_full = sum(w_act[s] * d_full_sets[s] for s in SET_NAMES)
    rows.append(eval_kf_dist(kf_d_full, "E3: Day du (phan vi + thang s)"))

    # E3.2 Bo chuan hoa phan vi (van chia thang s tren f_raw)
    scales_raw = compute_scales(kf_raw, kf_vids)
    d_raw_sets = compute_set_kf_distances(q_raw, kf_raw, scales_raw, "l1")
    kf_d_nopct = sum(w_act[s] * d_raw_sets[s] for s in SET_NAMES)
    rows.append(eval_kf_dist(kf_d_nopct, "E3: Bo chuan hoa phan vi"))

    # E3.3 Bo chia thang s (dung vector 131 da chuan hoa phan vi, L1 truc tiep)
    d_noscale_sets = compute_set_kf_distances(q_norm, kf_norm, {s: 1.0 for s in SET_NAMES}, "l1")
    kf_d_noscale = sum(w_act[s] * d_noscale_sets[s] for s in SET_NAMES)
    rows.append(eval_kf_dist(kf_d_noscale, "E3: Bo chia thang s_b"))

    # E3.4 Bien the can bang noi bo histogram vs scalar trong tung bo
    rng = np.random.default_rng(config.SCALE_RANDOM_SEED)
    pa, pb = [], []
    while len(pa) < config.SCALE_NUM_PAIRS:
        a = rng.integers(0, len(kf_vids), size=config.SCALE_NUM_PAIRS * 2)
        b = rng.integers(0, len(kf_vids), size=config.SCALE_NUM_PAIRS * 2)
        m = kf_vids[a] != kf_vids[b]
        pa.extend(a[m].tolist())
        pb.extend(b[m].tolist())
    pa, pb = np.array(pa[: config.SCALE_NUM_PAIRS]), np.array(pb[: config.SCALE_NUM_PAIRS])

    kf_d_bal = np.zeros((len(q_norm), len(kf_norm)), dtype=np.float32)
    for sname in SET_NAMES:
        a, b = SET_SLICES[sname]
        h_idx = [d[0] for d in config.FEATURE_DIMS[a:b] if d[3]]
        s_idx = [d[0] for d in config.FEATURE_DIMS[a:b] if not d[3]]
        parts = []
        if h_idx:
            s_h = float(np.mean(np.sum(np.abs(kf_norm[pa][:, h_idx] - kf_norm[pb][:, h_idx]), axis=1)))
            mat_h = np.empty((len(q_norm), len(kf_norm)), dtype=np.float32)
            for i in range(len(q_norm)):
                mat_h[i] = np.sum(np.abs(kf_norm[:, h_idx] - q_norm[i, h_idx]), axis=1) / max(s_h, 1e-6)
            parts.append(mat_h)
        if s_idx:
            s_s = float(np.mean(np.sum(np.abs(kf_norm[pa][:, s_idx] - kf_norm[pb][:, s_idx]), axis=1)))
            mat_s = np.empty((len(q_norm), len(kf_norm)), dtype=np.float32)
            for i in range(len(q_norm)):
                mat_s[i] = np.sum(np.abs(kf_norm[:, s_idx] - q_norm[i, s_idx]), axis=1) / max(s_s, 1e-6)
            parts.append(mat_s)
        kf_d_bal += w_act[sname] * (sum(parts) / float(len(parts)))
    rows.append(eval_kf_dist(kf_d_bal, "E3: Can bang noi bo hist/scalar"))

    # E4.1 L1 (16 nhom con mac dinh)
    kf_all = build_f_all_subgroups(kf_norm, data["subgroup_scales"], data["subgroup_weights"])
    q_all = build_f_all_subgroups(q_norm, data["subgroup_scales"], data["subgroup_weights"])
    kf_d_l1_sub = np.empty((len(q_all), len(kf_all)), dtype=np.float32)
    for i in range(len(q_all)):
        kf_d_l1_sub[i] = np.sum(np.abs(kf_all - q_all[i]), axis=1)
    rows.append(eval_kf_dist(kf_d_l1_sub, "E4: Do do L1 (16 nhom con)"))

    # E4.2 L2 tren vector gop f_all
    kf_d_l2 = np.empty((len(q_all), len(kf_all)), dtype=np.float32)
    for i in range(len(q_all)):
        diff = kf_all - q_all[i]
        kf_d_l2[i] = np.sqrt(np.sum(diff * diff, axis=1))
    rows.append(eval_kf_dist(kf_d_l2, "E4: Do do L2 tren f_all"))

    # E4.3 Cosine tren vector gop f_all
    kf_u = kf_all / np.maximum(np.linalg.norm(kf_all, axis=1, keepdims=True), 1e-8)
    q_u = q_all / np.maximum(np.linalg.norm(q_all, axis=1, keepdims=True), 1e-8)
    kf_d_cos = (1.0 - (q_u @ kf_u.T)).astype(np.float32)
    rows.append(eval_kf_dist(kf_d_cos, "E4: Do do Cosine tren f_all"))

    write_csv(tables_dir / "table_6_5_e3_e4_norm_metric.csv", list(rows[0].keys()), rows)
    return rows


def run_e5(data, q_raw, idx_a, idx_b, tables_dir):
    """E5: Anh huong cua tau va MAX_KF (+ moc chi lay khung giua t15), dung frame_cache.npz."""
    print("\n=== E5: Anh huong so khung hinh dai dien (tau x MAX_KF va khung giua) ===")
    cache_npz = np.load(config.FRAME_CACHE_NPZ, allow_pickle=True)
    clip_names = cache_npz["clip_names"]
    frame_indices = cache_npz["frame_indices"]
    features_all = cache_npz["features"]

    # Map tep -> {frame_idx: vec_131}
    by_clip_vec = defaultdict(dict)
    for tep, fidx, vec in zip(clip_names, frame_indices, features_all):
        by_clip_vec[str(tep)][int(fidx)] = vec.astype(np.float32)

    # Tinh / doc cache luoc do HSV 27 chia deu cho 30 khung cua 1399 clip CSDL
    hsv27_cache_path = config.PROJECT_DIR / "hsv27_uniform_cache.npz"
    videos = data["videos"]
    needed_clips = {v["tep"]: v["class_name"] for v in videos}
    hsv_by_clip = {}

    if hsv27_cache_path.exists():
        d = np.load(hsv27_cache_path, allow_pickle=True)
        for tep, fidx, h in zip(d["clip_names"], d["frame_indices"], d["hists"]):
            hsv_by_clip.setdefault(str(tep), {})[int(fidx)] = h

    missing_clips = [tep for tep in needed_clips if tep not in hsv_by_clip]
    if missing_clips:
        print(f"  Dang tinh luoc do HSV 27 deu cho {len(missing_clips)} clip (luu cache cho lan sau)...")
        t0 = time.perf_counter()
        for tep in missing_clips:
            lop = needed_clips[tep]
            cdir = resolve_clip_frames_dir(lop, tep)
            hsv_by_clip[tep] = {}
            for fp in sorted(cdir.glob("t*.jpg")):
                img = cv2.imread(str(fp))
                if img is None:
                    continue
                idx = int(fp.stem[1:])
                hsv_by_clip[tep][idx] = hsv_hist_27_uniform(img)
        # Luu cache
        c_names, f_idxs, h_list = [], [], []
        for tep, fdict in hsv_by_clip.items():
            for idx, h in sorted(fdict.items()):
                c_names.append(tep)
                f_idxs.append(idx)
                h_list.append(h)
        np.savez_compressed(
            hsv27_cache_path,
            clip_names=np.array(c_names),
            frame_indices=np.array(f_idxs, dtype=np.int32),
            hists=np.stack(h_list, axis=0).astype(np.float32),
        )
        print(f"  Xong cache HSV 27 trong {time.perf_counter() - t0:.1f}s.")

    def select_indices_for_clip(tep: str, tau: float, max_kf: int):
        fdict = hsv_by_clip.get(tep, {})
        if not fdict:
            return [0]
        idxs = sorted(fdict.keys())
        chosen = [idxs[0]]
        anchor = fdict[idxs[0]]
        for idx in idxs[1:]:
            if len(chosen) >= max_kf:
                break
            if hist_diff(fdict[idx], anchor) >= tau:
                chosen.append(idx)
                anchor = fdict[idx]
        return chosen

    experiments = [
        ("mid_frame_t15", None, 1),
        ("tau=0.15_max=1", 0.15, 1),
        ("tau=0.10_max=3", 0.10, 3),
        ("tau=0.15_max=3", 0.15, 3),
        ("tau=0.25_max=3", 0.25, 3),
        ("tau=0.10_max=5", 0.10, 5),
        ("tau=0.15_max=5", 0.15, 5),
        ("tau=0.20_max=5 (da chon)", 0.20, 5),
        ("tau=0.25_max=5", 0.25, 5),
    ]

    rows = []
    for label, tau, max_kf in experiments:
        kf_vidx, kf_vids, kf_vecs = [], [], []
        for v_pos, v in enumerate(videos):
            tep = v["tep"]
            if tau is None:
                idxs = [15] if 15 in by_clip_vec[tep] else [sorted(by_clip_vec[tep].keys())[len(by_clip_vec[tep]) // 2]]
            else:
                idxs = select_indices_for_clip(tep, tau, max_kf)
            for idx in idxs:
                vec = by_clip_vec[tep].get(idx)
                if vec is not None:
                    kf_vidx.append(v_pos)
                    kf_vids.append(v["video_id"])
                    kf_vecs.append(vec)
        kf_vidx = np.array(kf_vidx, dtype=np.int64)
        kf_vids = np.array(kf_vids, dtype=np.int64)
        kf_raw_e5 = np.stack(kf_vecs, axis=0)

        p01_e5, p99_e5, _ = compute_percentiles(kf_raw_e5)
        kf_norm_e5 = normalize_matrix(kf_raw_e5, p01_e5, p99_e5)
        q_norm_e5 = normalize_matrix(q_raw, p01_e5, p99_e5)
        sc_g_e5 = compute_subgroup_scales(kf_norm_e5, kf_vids)

        kf_d = compute_subgroup_kf_dist_total(q_norm_e5, kf_norm_e5, sc_g_e5, data["subgroup_weights"])
        vid_d = aggregate_kf_to_video(kf_d, kf_vidx, len(videos))

        r_norm = rank_top_k(vid_d, data["queries"], videos, 5, False)
        r_xsrc = rank_top_k(vid_d, data["queries"], videos, 5, True)
        ma = compute_metrics(r_norm, data["queries"], videos, idx_a)
        maxs = compute_metrics(r_xsrc, data["queries"], videos, idx_a)
        mb = compute_metrics(r_norm, data["queries"], videos, idx_b)
        avg_kf = len(kf_vidx) / float(len(videos))

        b_str = f" | B P@5={mb['p_at_5']:.4f}" if mb["n"] > 0 else ""
        print(f"  {label:<26} | avg_kf={avg_kf:.2f} (total={len(kf_vidx):4d}) | A_xSrc P@5={maxs['p_at_5']:.4f}{b_str}")
        rows.append({
            "config": label,
            "tau": tau if tau is not None else "mid(15.5s)",
            "max_kf": max_kf,
            "total_keyframes": len(kf_vidx),
            "avg_kf_per_video": round(avg_kf, 2),
            "A_P@5": round(ma["p_at_5"], 4),
            "A_CrossSrc_P@5": round(maxs["p_at_5"], 4),
            "B_P@5": round(mb["p_at_5"], 4) if mb["n"] > 0 else "",
            "B_Top1": round(mb["top1"], 4) if mb["n"] > 0 else "",
        })

    write_csv(tables_dir / "table_6_6_e5_keyframes.csv", list(rows[0].keys()), rows)
    return rows


def run_e7_online(data, q_norm, tables_dir):
    """E7: Benchmark PostgreSQL quet tuan tu vs HNSW (EXPLAIN ANALYZE 100 lan) & recall@50."""
    conn = data["conn"]
    if conn is None:
        return None
    print("\n=== E7: Benchmark toc do & HNSW tren PostgreSQL + pgvector ===")

    q_all_mat = build_f_all_subgroups(q_norm, data["subgroup_scales"], data["subgroup_weights"])
    n_q = len(q_all_mat)
    n_runs = 100

    def parse_exec_ms(plan_lines):
        for line in plan_lines:
            m = re.search(r"Execution Time:\s*([0-9.]+)\s*ms", line)
            if m:
                return float(m.group(1))
        return 0.0

    t_search_videos = []
    t_seq_50 = []
    t_hnsw_50 = []
    recalls_50 = []

    with conn.cursor() as cur:
        # Warm-up
        cur.execute("SELECT * FROM search_videos(%s, 5)", (q_all_mat[0],))
        cur.fetchall()

        for i in range(n_runs):
            qv = q_all_mat[i % n_q]

            # 1. Ham search_videos (quet tuan tu + DISTINCT ON)
            cur.execute("SET enable_seqscan = on;")
            cur.execute("EXPLAIN ANALYZE SELECT * FROM search_videos(%s, 5)", (qv,))
            t_search_videos.append(parse_exec_ms([r[0] for r in cur.fetchall()]))

            # 2. Quet tuan tu Top 50 khung hinh
            cur.execute("SET enable_indexscan = off; SET enable_bitmapscan = off; SET enable_seqscan = on;")
            cur.execute("EXPLAIN ANALYZE SELECT keyframe_id FROM keyframe ORDER BY f_all <+> %s LIMIT 50", (qv,))
            t_seq_50.append(parse_exec_ms([r[0] for r in cur.fetchall()]))

            # 3. Chi muc HNSW Top 50 khung hinh (dat ef_search theo config.HNSW_EF_SEARCH)
            cur.execute(f"SET hnsw.ef_search = {config.HNSW_EF_SEARCH}; SET enable_indexscan = on; SET enable_bitmapscan = on; SET enable_seqscan = off;")
            cur.execute("EXPLAIN ANALYZE SELECT keyframe_id FROM keyframe ORDER BY f_all <+> %s LIMIT 50", (qv,))
            t_hnsw_50.append(parse_exec_ms([r[0] for r in cur.fetchall()]))

        # Khoi phuc cai dat planner mac dinh
        cur.execute("RESET hnsw.ef_search; RESET enable_seqscan; RESET enable_indexscan; RESET enable_bitmapscan;")

        # Tinh recall@50 tren toan bo anh truy van
        for i in range(n_q):
            qv = q_all_mat[i]
            cur.execute("SET enable_indexscan = off; SET enable_seqscan = on;")
            cur.execute("SELECT keyframe_id FROM keyframe ORDER BY f_all <+> %s LIMIT 50", (qv,))
            exact_set = {r[0] for r in cur.fetchall()}

            cur.execute(f"SET hnsw.ef_search = {config.HNSW_EF_SEARCH}; SET enable_indexscan = on; SET enable_seqscan = off;")
            cur.execute("SELECT keyframe_id FROM keyframe ORDER BY f_all <+> %s LIMIT 50", (qv,))
            hnsw_set = {r[0] for r in cur.fetchall()}
            recalls_50.append(len(exact_set & hnsw_set) / 50.0)

        cur.execute("RESET hnsw.ef_search; RESET enable_seqscan; RESET enable_indexscan;")

    ext_ms = data["extract_times_ms"]
    rows = [
        {"metric": "Trich rut 158 dac trung / 1 anh (ms)", "mean": round(float(np.mean(ext_ms)), 2), "median": round(float(np.median(ext_ms)), 2), "p95": round(float(np.percentile(ext_ms, 95)), 2)},
        {"metric": "Ham search_videos Top 5 (quet tuan tu + DISTINCT ON, ms)", "mean": round(float(np.mean(t_search_videos)), 2), "median": round(float(np.median(t_search_videos)), 2), "p95": round(float(np.percentile(t_search_videos, 95)), 2)},
        {"metric": "Top 50 keyframe - Quet tuan tu (ms)", "mean": round(float(np.mean(t_seq_50)), 2), "median": round(float(np.median(t_seq_50)), 2), "p95": round(float(np.percentile(t_seq_50, 95)), 2)},
        {"metric": "Top 50 keyframe - Chi muc HNSW (ms)", "mean": round(float(np.mean(t_hnsw_50)), 2), "median": round(float(np.median(t_hnsw_50)), 2), "p95": round(float(np.percentile(t_hnsw_50, 95)), 2)},
        {"metric": "Recall@50 giua HNSW va quet tuan tu", "mean": round(float(np.mean(recalls_50)), 4), "median": round(float(np.median(recalls_50)), 4), "p95": round(float(np.min(recalls_50)), 4)},
    ]
    for r in rows:
        print(f"  {r['metric']:<56} | mean={r['mean']} | median={r['median']} | p95/min={r['p95']}")
    write_csv(tables_dir / "table_6_8_e7_benchmark.csv", list(rows[0].keys()), rows)
    return rows


def save_results_to_db_and_verify(data, saved_rankings, q_norm):
    """Ghi Top 5 vao query_result va doi chieu all_equal voi ham SQL search_videos (Muc 8.1)."""
    conn = data["conn"]
    if conn is None:
        return
    print("\n=== Ghi bang query_result & Doi chieu numpy vs SQL search_videos ===")
    videos = data["videos"]
    queries = data["queries"]

    with conn.cursor() as cur:
        cur.execute("DELETE FROM query_result")
        for cfg_name, ranked in saved_rankings.items():
            for q_idx, top5 in enumerate(ranked):
                qid = queries[q_idx]["query_id"]
                for rank_no, (v_pos, dist) in enumerate(top5, start=1):
                    cur.execute(
                        """
                        INSERT INTO query_result (query_id, config, rank_no, video_id, dist)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (qid, cfg_name, rank_no, videos[v_pos]["video_id"], dist),
                    )
    conn.commit()

    # Doi chieu all_active (cau hinh dang luu trong f_all cua DB) voi ham search_videos
    q_all_mat = build_f_all_subgroups(q_norm, data["subgroup_scales"], data["subgroup_weights"])
    n_exact_match = 0
    max_dist_diff = 0.0
    with conn.cursor() as cur:
        for q_idx, q in enumerate(queries):
            cur.execute("SELECT video_id, dist FROM search_videos(%s, 5)", (q_all_mat[q_idx],))
            sql_res = [(int(r[0]), float(r[1])) for r in cur.fetchall()]
            np_res = [(videos[vp]["video_id"], d) for vp, d in saved_rankings["all_active"][q_idx]]
            if [x[0] for x in sql_res] == [x[0] for x in np_res]:
                n_exact_match += 1
            for (_, ds), (_, dn) in zip(sql_res, np_res):
                max_dist_diff = max(max_dist_diff, abs(ds - dn))

        # Chay cau SQL tinh P@5 (Muc 8.2)
        cur.execute(
            """
            SELECT r.config, q.query_set,
                   ROUND(AVG(CASE WHEN v.class_id = q.class_id THEN 1.0 ELSE 0.0 END)::numeric, 4) AS p_at_5
            FROM query_result r
            JOIN query_image q ON q.query_id = r.query_id
            JOIN video v ON v.video_id = r.video_id
            WHERE r.rank_no <= 5
            GROUP BY r.config, q.query_set
            ORDER BY r.config, q.query_set
            """
        )
        sql_p5 = cur.fetchall()

    print(f"  Doi chieu numpy vs SQL search_videos: {n_exact_match}/{len(queries)} khop 100% Top 5 (sai so max={max_dist_diff:.2e})")
    print("  P@5 tinh bang SQL tren query_result:")
    for cfg, qset, p5 in sql_p5:
        print(f"    config={cfg:<12} | Tap {qset} | P@5={p5}")


# =============================================================================
# 4. XUAT BANG THONG KE (CHUONG 2.8, 3.3, 6.1) & VE HINH (H1.4, H6.1, H6.2, H6.3)
# =============================================================================
def export_report_stats_and_figures(data, all_equal_a, all_equal_a_xsrc, all_equal_b, ranked_main, ranked_xsrc, idx_a, idx_b, tables_dir, figures_dir):
    print("\n=== Xuat bang thong ke & bieu do vao report/ ===")

    # 1. Bang 2.8: Thong ke 37 dac trung vo huong
    kf_raw = data["kf_raw"]
    rows_2_8 = []
    for dim_idx, name, set_name, is_hist in config.FEATURE_DIMS:
        if is_hist:
            continue
        col = kf_raw[:, dim_idx]
        p01, p25, p50, p75, p99 = np.percentile(col, [1, 25, 50, 75, 99])
        rows_2_8.append({
            "dim_index": dim_idx,
            "name": name,
            "set_name": set_name,
            "min": round(float(col.min()), 6),
            "p01": round(float(data["p01"][dim_idx]), 6),
            "p25": round(float(p25), 6),
            "median": round(float(p50), 6),
            "p75": round(float(p75), 6),
            "p99": round(float(data["p99"][dim_idx]), 6),
            "max": round(float(col.max()), 6),
            "zero_pct": round(float(np.mean(col == 0.0) * 100.0), 2),
        })
    write_csv(tables_dir / "table_2_8_normalization_64.csv", list(rows_2_8[0].keys()), rows_2_8)

    # 2. Bang 3.3: Thong ke CSDL sau nap
    kf_counts = Counter(v["n_keyframes"] for v in data["videos"])
    rows_3_3 = [
        {"item": "Tong so video trong CSDL", "value": len(data["videos"])},
        {"item": "Tong so keyframe trong CSDL", "value": len(data["kf_raw"])},
        {"item": "So keyframe trung binh / video", "value": round(len(data["kf_raw"]) / float(len(data["videos"])), 2)},
        {"item": "Video co 1 keyframe", "value": kf_counts.get(1, 0)},
        {"item": "Video co 2 keyframe", "value": kf_counts.get(2, 0)},
        {"item": "Video co 3 keyframe", "value": kf_counts.get(3, 0)},
        {"item": "Video co 4 keyframe", "value": kf_counts.get(4, 0)},
        {"item": "Video co 5 keyframe", "value": kf_counts.get(5, 0)},
        {"item": "Thang s_color", "value": round(data["scales"]["color"], 4)},
        {"item": "Thang s_light", "value": round(data["scales"]["light"], 4)},
        {"item": "Thang s_layout", "value": round(data["scales"]["layout"], 4)},
        {"item": "Thang s_surface", "value": round(data["scales"]["surface"], 4)},
        {"item": "Thang s_spatial", "value": round(data["scales"]["spatial"], 4)},
        {"item": "Thoi gian trich rut TB / 1 anh (ms)", "value": round(float(np.mean(data["extract_times_ms"])), 2) if data["extract_times_ms"] else ""},
    ]
    write_csv(tables_dir / "table_3_3_db_stats.csv", ["item", "value"], rows_3_3)

    # 3. Bang 6.1: Bo truy van A & B theo lop
    cnt_a = Counter(data["queries"][i]["class_name"] for i in idx_a)
    cnt_b = Counter(data["queries"][i]["class_name"] for i in idx_b)
    cnt_csdl = Counter(v["class_name"] for v in data["videos"])
    rows_6_1 = []
    for _, cls_name, name_vi, grp in config.SCENE_CLASSES:
        rows_6_1.append({
            "class_name": cls_name,
            "name_vi": name_vi,
            "group_name": grp or "(Doc lap)",
            "csdl_videos": cnt_csdl.get(cls_name, 0),
            "set_A_queries": cnt_a.get(cls_name, 0),
            "set_B_queries": cnt_b.get(cls_name, 0),
        })
    write_csv(tables_dir / "table_6_1_queries.csv", list(rows_6_1[0].keys()), rows_6_1)

    # 4. Hinh 6.1: Bieu do cot P@5 theo 17 lop (uu tien Tap B neu co, khong thi Tap A khac nguon)
    use_b = len(idx_b) > 0
    metric_for_bar = all_equal_b if use_b else all_equal_a_xsrc
    title_suffix = "Tap B (anh ngoai)" if use_b else "Tap A (khac nguon - tam truoc khi co Tap B)"
    cls_names = [c[1] for c in config.SCENE_CLASSES]
    vals = [metric_for_bar["by_class"].get(c, 0.0) for c in cls_names]

    fig, ax = plt.subplots(figsize=(12, 5.2))
    bars = ax.bar(cls_names, vals, color="#4C78A8", edgecolor="#2C4A70")
    ax.axhline(metric_for_bar["p_at_5"], color="#E45756", linestyle="--", linewidth=1.8,
               label=f"Trung binh = {metric_for_bar['p_at_5']:.3f}")
    ax.axhline(1.0 / 17.0, color="#888888", linestyle=":", linewidth=1.4, label="Ngau nhien (~0.059)")
    for b_obj, v in zip(bars, vals):
        ax.text(b_obj.get_x() + b_obj.get_width() / 2.0, v + 0.02, f"{v:.2f}", ha="center", va="bottom", fontsize=8)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("Precision@5")
    ax.set_title(f"Hinh 6.1: Precision@5 theo tung lop cua bo gop — {title_suffix}")
    ax.tick_params(axis="x", rotation=35)
    ax.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(figures_dir / "H6_1_p_at_5_by_class.png", dpi=160)
    plt.close(fig)

    # 5. Hinh 6.2: Ma tran nham lan 17x17
    cm = np.zeros((17, 17), dtype=np.int32)
    if use_b:
        eval_idxs = idx_b
        ranked_for_cm = ranked_main
        cm_title = "Hinh 6.2: Ma tran nham lan 17x17 (Top 5 tren Tap B)"
    else:
        eval_idxs = idx_a
        ranked_for_cm = ranked_xsrc
        cm_title = "Hinh 6.2: Ma tran nham lan 17x17 (Top 5 Tap A khac nguon)"

    for qi in eval_idxs:
        r_cls = data["queries"][qi]["class_id"] - 1
        for v_pos, _ in ranked_for_cm[qi][:5]:
            c_cls = data["videos"][v_pos]["class_id"] - 1
            cm[r_cls, c_cls] += 1

    fig, ax = plt.subplots(figsize=(11, 9.5))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(17))
    ax.set_yticks(range(17))
    ax.set_xticklabels(cls_names, rotation=45, ha="right", fontsize=8.5)
    ax.set_yticklabels(cls_names, fontsize=8.5)
    ax.set_xlabel("Lop video ket qua (Top 5)")
    ax.set_ylabel("Lop anh truy van")
    ax.set_title(cm_title)
    thresh = cm.max() / 2.0 if cm.max() > 0 else 1
    for i in range(17):
        for j in range(17):
            if cm[i, j] > 0:
                ax.text(j, i, str(cm[i, j]), ha="center", va="center",
                        color="white" if cm[i, j] > thresh else "black", fontsize=8)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(figures_dir / "H6_2_confusion_matrix_17x17.png", dpi=160)
    plt.close(fig)

    # 6. Hinh 6.3: Bieu do hop 6 dac trung tieu bieu theo 17 lop (kiem lai bang ky vong Muc 4.1)
    kf_cids = np.array([data["videos"][i]["class_id"] for i in data["kf_video_idx"]], dtype=np.int64)
    feat_specs = [
        (65, "Mat do canh (Antarctica vs Winter Forest)", {"Antarctica", "Winter Forest"}),
        (53, "Do ro chan troi (Field / Hill / Rice Terraces)", {"Field", "Hill", "Rice Terraces"}),
        (30, "Ti le nhom luc (Aurora vs Star Night)", {"Aurora", "Star Night"}),
        (54, "Ti le bau troi (Volcano vs Sunrise)", {"Volcano", "Sunrise"}),
        (56, "Ti le bac nhay vien troi (Cities vs Road)", {"Cities", "Road"}),
        (28, "Ti le nhom cam (Autumn vs Rain Forest)", {"Autumn", "Rain Forest"}),
    ]
    fig, axes = plt.subplots(3, 2, figsize=(15, 13))
    for ax, (dim_idx, title, highlight) in zip(axes.ravel(), feat_specs):
        groups_data = [kf_raw[kf_cids == cid, dim_idx] for cid in range(1, 18)]
        bp = ax.boxplot(groups_data, patch_artist=True, showfliers=False)
        for patch, cname in zip(bp["boxes"], cls_names):
            patch.set_facecolor("#F58518" if cname in highlight else "#A6CEE3")
            patch.set_alpha(0.85)
        ax.set_xticks(range(1, 18))
        ax.set_xticklabels(cls_names, rotation=45, ha="right", fontsize=7.5)
        ax.set_title(title, fontsize=10)
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle("Hinh 6.3: Phan bo 6 dac trung tieu bieu theo 17 lop (to cam nhom de nham tuong ung)", fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(figures_dir / "H6_3_boxplots_6_features.png", dpi=160)
    plt.close(fig)

    # 7. Hinh 1.4: Minh hoa thuat toan chon khung hinh dai dien tren 1 clip co 4..5 keyframe
    from keyframes import select_keyframes_for_clip
    sample_vid = next((v for v in data["videos"] if v["n_keyframes"] == 4), data["videos"][0])
    cdir = resolve_clip_frames_dir(sample_vid["class_name"], sample_vid["tep"])
    selected, trace = select_keyframes_for_clip(cdir, tau=config.TAU, max_kf=config.MAX_KF)
    if trace:
        fig = plt.figure(figsize=(12, 6.2))
        gs = fig.add_gridspec(2, len(selected), height_ratios=[1.35, 1.0])
        ax_top = fig.add_subplot(gs[0, :])
        times = [config.SAMPLE_START_SEC + idx * config.SAMPLE_STEP_SEC for idx, _, _ in trace]
        diffs = [d for _, d, _ in trace]
        ax_top.plot(times, diffs, marker="o", color="#4C78A8", label="Sai khac luoc do so voi khung moc")
        ax_top.axhline(config.TAU, color="#E45756", linestyle="--", label=f"Nguong tau = {config.TAU}")
        sel_t = [config.SAMPLE_START_SEC + idx * config.SAMPLE_STEP_SEC for idx, _, ch in trace if ch]
        sel_d = [d for _, d, ch in trace if ch]
        ax_top.scatter(sel_t, sel_d, color="#E45756", s=80, zorder=5, label=f"Khung dai dien duoc chon ({len(selected)})")
        ax_top.set_title(f"Minh hoa chon khung hinh dai dien: {sample_vid['tep']} ({sample_vid['class_name']})")
        ax_top.set_xlabel("Thoi diem (giay)")
        ax_top.set_ylabel("d(Ft, M)")
        ax_top.legend()
        ax_top.grid(alpha=0.3)

        for col_i, (idx, t_sec) in enumerate(selected):
            ax_im = fig.add_subplot(gs[1, col_i])
            im_bgr = cv2.imread(str(cdir / f"t{idx:02d}.jpg"))
            if im_bgr is not None:
                ax_im.imshow(cv2.cvtColor(im_bgr, cv2.COLOR_BGR2RGB))
            ax_im.set_title(f"KF #{col_i + 1} (t={t_sec:.1f}s)", fontsize=9)
            ax_im.axis("off")
        fig.tight_layout()
        fig.savefig(figures_dir / "H1_4_keyframe_selection.png", dpi=150)
        plt.close(fig)

    print(f"  Da luu cac bang CSV vao {tables_dir} va 4 hinh vao {figures_dir}.")


def main():
    parser = argparse.ArgumentParser(description="Chay bo thi nghiem danh gia E1..E7 (Chuong 6).")
    parser.add_argument("--offline", action="store_true", help="Chay tu file cache cuc bo khong can PostgreSQL")
    parser.add_argument("--skip-e5", action="store_true", help="Bo qua E5 de chay nhanh")
    args = parser.parse_args()

    tables_dir, figures_dir = ensure_dirs()

    if args.offline:
        print("Che do OFFLINE: doc du lieu tu clips_final.csv, keyframes.csv, frame_cache.npz, queries.csv...")
        data = load_data_offline()
    else:
        print("Che do ONLINE: ket noi PostgreSQL + pgvector...")
        data = load_data_online()

    idx_a = [i for i, q in enumerate(data["queries"]) if q["query_set"] == "A"]
    idx_b = [i for i, q in enumerate(data["queries"]) if q["query_set"] == "B"]
    print(f"CSDL: {len(data['videos'])} video, {len(data['kf_raw'])} keyframe | Truy van: Tap A={len(idx_a)}, Tap B={len(idx_b)}")

    q_raw = np.stack([q["f_raw"] for q in data["queries"]], axis=0).astype(np.float32)
    q_norm = normalize_matrix(q_raw, data["p01"], data["p99"])
    set_kf_dists = compute_set_kf_distances(q_norm, data["kf_norm"], data["scales"], "l1")
    kf_d_active = compute_subgroup_kf_dist_total(
        q_norm, data["kf_norm"], data["subgroup_scales"], data["subgroup_weights"]
    )

    # E1
    saved_rankings, m_a, m_a_xsrc, m_b, r_act_xsrc = run_e1(set_kf_dists, kf_d_active, data, idx_a, idx_b, tables_dir)

    # E2
    best_w, adopt, r_tu_norm = run_e2(set_kf_dists, data, idx_a, idx_b, tables_dir)
    saved_rankings["all_tuned"] = r_tu_norm

    # E3 & E4
    run_e3_e4(data, q_raw, q_norm, idx_a, idx_b, tables_dir)

    # E5
    if not args.skip_e5:
        run_e5(data, q_raw, idx_a, idx_b, tables_dir)

    # Online-only: luu query_result, doi chieu SQL search_videos, benchmark E7
    if data["conn"] is not None:
        save_results_to_db_and_verify(data, saved_rankings, q_norm)
        run_e7_online(data, q_norm, tables_dir)

    # Xuat bang thong ke & 4 hinh bao cao (su dung cau hinh active 16 nhom con hien tai trong DB)
    export_report_stats_and_figures(
        data, m_a, m_a_xsrc, m_b, saved_rankings["all_active"], r_act_xsrc, idx_a, idx_b, tables_dir, figures_dir
    )

    if data["conn"] is not None:
        data["conn"].close()
    print("\nHoan tat evaluate.py!")


if __name__ == "__main__":
    main()
