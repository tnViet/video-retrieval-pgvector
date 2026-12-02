import asyncio
import base64
import sys
import time
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

import cv2
import numpy as np
import psycopg2
import uvicorn
from pgvector.psycopg2 import register_vector
from psycopg2.pool import ThreadedConnectionPool
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

import config
from features import crop_and_resize_16_9, extract_features_with_intermediates
from search import load_db_params, transform_query_vector
from visualize_features import FIGURE_SPECS, hsv_bin_palette_rgb, render_figure_bytes

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

WEB_DIR = config.PROJECT_DIR / "web"
CLASS_VI_MAP = {name: name_vi for _, name, name_vi, _ in config.SCENE_CLASSES}
CLASS_GRP_MAP = {name: (grp or "Độc lập") for _, name, _, grp in config.SCENE_CLASSES}
SET_KEYS = ("color", "light", "layout", "surface", "spatial")
SET_VI_MAP = {
    "color": "Màu sắc",
    "light": "Ánh sáng",
    "layout": "Bố cục",
    "surface": "Bề mặt",
    "spatial": "Màu 3 dải",
}
SUBGROUP_VI_MAP = {
    "hsv27": "Lược đồ màu HSV 27 ô",
    "color5": "Tỉ lệ năm nhóm màu",
    "mean_col": "Màu trung bình (Lab và Bão hòa)",
    "bright_con": "Độ sáng và độ tương phản",
    "glare": "Vùng sáng mạnh (Độ chói)",
    "grid9": "Độ sáng theo lưới 3×3",
    "horizon": "Đường chân trời",
    "sky": "Mặt nạ và viền bầu trời",
    "eoh8": "Biểu đồ hướng cạnh 8 góc",
    "edge_stat": "Mật độ và độ sắc cạnh",
    "smooth_ent": "Độ mịn và Entropy",
    "lbp59": "Mẫu nhị phân cục bộ (LBP)",
    "glcm3": "Ma trận đồng xuất hiện (GLCM)",
    "band_top": "Màu dải Trên",
    "band_mid": "Màu dải Giữa",
    "band_bot": "Màu dải Dưới",
}
CHART_SUBGROUPS_MAP = {
    "2_1_anh_dan_xuat": [],
    "2_2_2_luoc_do_mau_hsv": ["hsv27"],
    "2_2_3_ti_le_nam_nhom_mau": ["color5"],
    "2_2_4_mau_trung_binh": ["mean_col"],
    "2_2_5_mau_3_dai_ngang": ["band_top", "band_mid", "band_bot"],
    "2_3_2_chan_troi": ["horizon"],
    "2_3_3_ti_le_bau_troi": ["sky"],
    "2_3_4_do_sang_luoi_3x3": ["grid9"],
    "2_4_2_do_sang_va_tuong_phan": ["bright_con"],
    "2_4_4_vung_sang_manh": ["glare"],
    "2_5_cac_dac_trung_canh": ["eoh8", "edge_stat"],
    "2_5_5_duong_vien_troi": ["sky"],
    "2_6_2_do_min_be_mat": ["smooth_ent"],
    "2_6_3_do_hon_loan_muc_xam": ["smooth_ent"],
    "2_6_4_mau_nhi_phan_cuc_bo": ["lbp59"],
    "2_6_5_ma_tran_dong_xuat_hien": ["glcm3"],
    "2_7_bo_gop_158": [],
}

_BAND_PREFIX_VI = {"dai_tren": "Dải Trên", "dai_giua": "Dải Giữa", "dai_duoi": "Dải Dưới"}
_BAND_FIELD_VI = {
    "do": "tỉ lệ Đỏ",
    "cam": "tỉ lệ Cam",
    "vang": "tỉ lệ Vàng",
    "luc": "tỉ lệ Lục",
    "lam": "tỉ lệ Lam",
    "l": "độ sáng L'",
    "a": "Lab a'",
    "b": "Lab b'",
    "s": "bão hòa S'",
}
_GRID_CELL_VI = [
    "Trên Trái", "Trên Giữa", "Trên Phải",
    "Giữa Trái", "Trung tâm", "Giữa Phải",
    "Dưới Trái", "Dưới Giữa", "Dưới Phải",
]
DIM_VI_MAP = {
    "nhom_do": "Tỉ lệ màu Đỏ",
    "nhom_cam": "Tỉ lệ màu Cam",
    "nhom_vang": "Tỉ lệ màu Vàng",
    "nhom_luc": "Tỉ lệ màu Lục",
    "nhom_lam": "Tỉ lệ màu Lam",
    "mau_a": "Màu trung bình Lab a'",
    "mau_b": "Màu trung bình Lab b'",
    "mau_bao_hoa": "Độ bão hòa trung bình S'",
    "do_sang_tb": "Độ sáng trung bình",
    "tuong_phan_lech_chuan": "Tương phản độ lệch chuẩn",
    "tuong_phan_dai_dong": "Tương phản dải động",
    "vung_dien_tich": "Diện tích vùng chói",
    "vung_tam_ngang": "Tâm ngang vùng chói",
    "vung_tam_doc": "Tâm dọc vùng chói",
    "vung_do_tron": "Độ tròn vùng chói",
    "vung_quang": "Cường độ quầng sáng",
    "chan_troi_vi_tri": "Vị trí đường chân trời",
    "chan_troi_do_ro": "Độ rõ đường chân trời",
    "ti_le_bau_troi": "Tỉ lệ bầu trời",
    "vien_troi_gho_ghe": "Độ gồ ghề viền trời",
    "vien_troi_bac_nhay": "Tỉ lệ bậc nhảy viền trời",
    "mat_do_canh": "Mật độ cạnh Canny",
    "do_sac_canh": "Độ sắc nét của cạnh",
    "do_min": "Độ mịn bề mặt (Laplace)",
    "hon_loan_muc_xam": "Độ hỗn loạn mức xám (Entropy)",
    "glcm_tuong_phan": "GLCM Tương phản",
    "glcm_dong_nhat": "GLCM Độ đồng nhất",
    "glcm_nang_luong": "GLCM Năng lượng",
}
for _gi in range(9):
    DIM_VI_MAP[f"luoi_{_gi + 1}"] = f"Lưới sáng 3×3 ({_GRID_CELL_VI[_gi]})"
for _bp, _bp_vi in _BAND_PREFIX_VI.items():
    for _bf, _bf_vi in _BAND_FIELD_VI.items():
        DIM_VI_MAP[f"{_bp}_{_bf}"] = f"{_bp_vi} ({_bf_vi})"

_HSV_PALETTE_BGR = hsv_bin_palette_rgb()[:, ::-1].copy()
_DIR_COLORS_BGR = np.array([
    [68, 68, 239],
    [22, 115, 249],
    [8, 179, 234],
    [94, 197, 34],
    [212, 182, 6],
    [246, 130, 59],
    [246, 92, 139],
    [153, 72, 236],
], dtype=np.uint8)

_DB_POOL = None
_VIDEO_PATHS = {}
_KF_PATHS = {}
_KF_STEPS_CACHE = {}
_LAST_QUERY_BGR = None


def get_pool() -> ThreadedConnectionPool:
    global _DB_POOL
    if _DB_POOL is None:
        _DB_POOL = ThreadedConnectionPool(minconn=2, maxconn=16, dsn=config.DB_DSN)
    return _DB_POOL


@contextmanager
def db_conn():
    pool = get_pool()
    conn = pool.getconn()
    try:
        conn.autocommit = True
        register_vector(conn)
        yield conn
    except psycopg2.InterfaceError:
        pool.putconn(conn, close=True)
        raise
    else:
        pool.putconn(conn)


def warm_media_caches():
    with db_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT video_id, file_path FROM video")
        _VIDEO_PATHS.clear()
        for vid, fp in cur.fetchall():
            _VIDEO_PATHS[int(vid)] = Path(fp)

        cur.execute("SELECT keyframe_id, image_path FROM keyframe")
        _KF_PATHS.clear()
        for kfid, fp in cur.fetchall():
            _KF_PATHS[int(kfid)] = Path(fp)


def vec_to_np(v) -> np.ndarray:
    if hasattr(v, "to_numpy"):
        return v.to_numpy().astype(np.float32)
    return np.asarray(v, dtype=np.float32)


def imread_safe(path: Path):
    buf = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def bgr_to_data_url(img_bgr: np.ndarray, quality: int = 86) -> str:
    ok, buf = cv2.imencode(".jpg", img_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return ""
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def build_intermediate_visuals(inter: dict, f_raw: np.ndarray) -> dict:
    frame = inter["frame"]
    h, w = frame.shape[:2]

    hsv27_vis = _HSV_PALETTE_BGR[inter["hsv_col_idx"]]

    color5_vis = np.full((h, w, 3), 48, dtype=np.uint8)
    masks = inter["color_group_masks"]
    color5_vis[masks["red"]] = (48, 61, 228)
    color5_vis[masks["orange"]] = (24, 133, 245)
    color5_vis[masks["yellow"]] = (39, 208, 242)
    color5_vis[masks["green"]] = (68, 158, 46)
    color5_vis[masks["blue"]] = (201, 116, 43)

    spatial3_vis = frame.copy()
    for y_cut in (h // 3, (2 * h) // 3):
        cv2.line(spatial3_vis, (0, y_cut), (w - 1, y_cut), (255, 255, 255), 2)
    band_texts = [
        (h // 6, f"Tren L={f_raw[136]:.2f} S={f_raw[139]:.2f}"),
        (h // 2, f"Giua L={f_raw[145]:.2f} S={f_raw[148]:.2f}"),
        (5 * h // 6, f"Duoi L={f_raw[154]:.2f} S={f_raw[157]:.2f}"),
    ]
    for yc, txt in band_texts:
        cv2.putText(spatial3_vis, txt, (8, yc + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(spatial3_vis, txt, (8, yc + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)

    grid9_vis = frame.copy()
    grid_9 = inter["grid_9"]
    for i in (1, 2):
        cv2.line(grid9_vis, (w * i // 3, 0), (w * i // 3, h), (235, 235, 235), 1)
        cv2.line(grid9_vis, (0, h * i // 3), (w, h * i // 3), (235, 235, 235), 1)
    for row in range(3):
        for col in range(3):
            val = float(grid_9[row * 3 + col])
            cx = int((col + 0.5) * w / 3) - 22
            cy = int((row + 0.5) * h / 3) + 4
            txt = f"{val:+.2f}"
            cv2.putText(grid9_vis, txt, (cx, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(grid9_vis, txt, (cx, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)

    glare_vis = frame.copy().astype(np.float32)
    ring = inter["glare_ring"] > 0
    gmask = inter["glare_mask"] > 0
    if np.any(ring):
        glare_vis[ring] = glare_vis[ring] * 0.35 + np.array([68, 68, 239], dtype=np.float32) * 0.65
    if np.any(gmask):
        glare_vis[gmask] = glare_vis[gmask] * 0.2 + np.array([21, 204, 250], dtype=np.float32) * 0.8
    glare_vis = np.clip(glare_vis, 0, 255).astype(np.uint8)
    if inter["glare_centroid"] is not None:
        cx, cy = int(round(inter["glare_centroid"][0])), int(round(inter["glare_centroid"][1]))
        cv2.drawMarker(glare_vis, (cx, cy), (238, 211, 34), cv2.MARKER_CROSS, 14, 2)

    hor_vis = frame.copy()
    r_best = int(np.clip(inter["horizon_row"], 0, h - 1))
    cv2.line(hor_vis, (0, r_best), (w - 1, r_best), (48, 48, 240), 2)
    y_depth = inter["y_depth"]
    if np.max(y_depth) > 0:
        pts = np.stack([np.arange(w, dtype=np.int32), np.clip(y_depth.astype(np.int32), 0, h - 1)], axis=1)
        cv2.polylines(hor_vis, [pts], isClosed=False, color=(40, 230, 255), thickness=2)

    sky_vis = frame.copy()
    sky_mask = inter["sky_mask"] > 0
    if np.any(sky_mask):
        cyan = np.array([248, 189, 56], dtype=np.float32)
        sky_vis[sky_mask] = np.clip(sky_vis[sky_mask].astype(np.float32) * 0.45 + cyan * 0.55, 0, 255).astype(np.uint8)

    edge_vis = np.zeros((h, w, 3), dtype=np.uint8)
    omap = inter["edge_orient_map"]
    for k in range(8):
        edge_vis[omap == k] = _DIR_COLORS_BGR[k]

    lap_abs = inter["lap_abs"]
    lap_max = max(0.05, float(np.percentile(lap_abs, 99)))
    lap_u8 = np.clip(lap_abs / lap_max * 255.0, 0, 255).astype(np.uint8)
    lap_vis = cv2.applyColorMap(lap_u8, cv2.COLORMAP_INFERNO)

    lbp_u8 = np.clip(inter["lbp_map"].astype(np.float32) / 58.0 * 255.0, 0, 255).astype(np.uint8)
    lbp_vis = cv2.applyColorMap(lbp_u8, cv2.COLORMAP_TURBO)

    glcm_u8 = (inter["Q_glcm"].astype(np.float32) / float(config.GLCM_LEVELS - 1) * 255.0).astype(np.uint8)
    glcm_vis = cv2.cvtColor(glcm_u8, cv2.COLOR_GRAY2BGR)

    glcm_c, glcm_u, glcm_e = inter["glcm_3"]
    return {
        "img_orig": bgr_to_data_url(frame, quality=90),
        "img_hsv27": bgr_to_data_url(hsv27_vis, quality=86),
        "img_color5": bgr_to_data_url(color5_vis, quality=86),
        "img_spatial3": bgr_to_data_url(spatial3_vis, quality=86),
        "img_grid9": bgr_to_data_url(grid9_vis, quality=86),
        "img_glare": bgr_to_data_url(glare_vis, quality=86),
        "img_horizon": bgr_to_data_url(hor_vis, quality=86),
        "img_sky": bgr_to_data_url(sky_vis, quality=86),
        "img_edge_orient": bgr_to_data_url(edge_vis, quality=88),
        "img_laplace": bgr_to_data_url(lap_vis, quality=86),
        "img_lbp": bgr_to_data_url(lbp_vis, quality=86),
        "img_glcm16": bgr_to_data_url(glcm_vis, quality=86),
        "metrics": {
            "brightness": round(float(f_raw[35]), 3),
            "contrast_std": round(float(f_raw[36]), 3),
            "sky_ratio": round(float(f_raw[54]), 4),
            "horizon_raw": round(float(inter["horizon_raw"]), 3),
            "horizon_adj": round(float(inter["horizon_adj"]), 3),
            "horizon_clarity": round(float(f_raw[53]), 3),
            "sky_roughness": round(float(f_raw[55]), 4),
            "sky_jumps": round(float(f_raw[56]), 3),
            "edge_density": round(float(f_raw[65]), 4),
            "edge_sharpness": round(float(f_raw[66]), 3),
            "smoothness": round(float(f_raw[67]), 3),
            "entropy": round(float(f_raw[68]), 3),
            "glare_area": round(float(f_raw[38]), 4),
            "glare_roundness": round(float(f_raw[41]), 3),
            "glare_halo": round(float(f_raw[42]), 3),
            "glcm_contrast": round(float(glcm_c), 5),
            "glcm_homogeneity": round(float(glcm_u), 4),
            "glcm_energy": round(float(glcm_e), 4),
        },
    }


def get_keyframe_steps_cached(kfid: int, img_path_str: str = None):
    cached = _KF_STEPS_CACHE.get(kfid)
    if cached is not None:
        return cached
    kpath = Path(img_path_str) if img_path_str else _KF_PATHS.get(kfid)
    if kpath is None or not kpath.exists():
        return None
    img_bgr = imread_safe(kpath)
    if img_bgr is None:
        return None
    f_raw, inter = extract_features_with_intermediates(img_bgr)
    vis = build_intermediate_visuals(inter, f_raw)
    if len(_KF_STEPS_CACHE) >= 128:
        _KF_STEPS_CACHE.pop(next(iter(_KF_STEPS_CACHE)))
    _KF_STEPS_CACHE[kfid] = vis
    return vis


def classify_domain_alert(top1_sim: float, top5_avg_sim: float):
    if top1_sim < 0.56:
        return {
            "level": "warning",
            "title": "Ảnh ngoài chủ đề",
            "message": f"S₁ = {top1_sim:.3f} ({top1_sim * 100:.1f}%) | TB Top 5 = {top5_avg_sim * 100:.1f}%",
        }
    return None


def index_page(request: Request):
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})


def api_meta(request: Request):
    try:
        with db_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM video")
            n_videos = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM keyframe")
            n_keyframes = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM scene_class")
            n_classes = int(cur.fetchone()[0])
            cur.execute("SELECT set_name, first_dim, n_dims, scale, weight FROM feature_set ORDER BY first_dim")
            fsets = [
                {
                    "set_name": r[0],
                    "label": SET_VI_MAP.get(r[0], r[0]),
                    "first_dim": int(r[1]),
                    "n_dims": int(r[2]),
                    "scale": round(float(r[3]), 4),
                    "weight": round(float(r[4]), 4),
                }
                for r in cur.fetchall()
            ]
            cur.execute(
                """
                SELECT c.class_id, c.name, c.name_vi, COALESCE(c.group_name, 'Độc lập') AS grp,
                       COUNT(v.video_id) AS n_v,
                       COALESCE(SUM(v.n_keyframes), 0) AS n_kf,
                       COUNT(DISTINCT v.source_id) AS n_src
                FROM scene_class c
                LEFT JOIN video v ON v.class_id = c.class_id
                GROUP BY c.class_id, c.name, c.name_vi, c.group_name
                ORDER BY c.class_id
                """
            )
            classes = [
                {
                    "class_id": int(r[0]),
                    "name": r[1],
                    "name_vi": r[2],
                    "group_name": r[3],
                    "video_count": int(r[4]),
                    "keyframe_count": int(r[5]),
                    "source_count": int(r[6]),
                }
                for r in cur.fetchall()
            ]
    except Exception as exc:
        return JSONResponse({"error": f"Không kết nối được PostgreSQL: {exc}"}, status_code=500)

    return JSONResponse({
        "db_name": config.DB_NAME,
        "n_dims": config.N_DIMS,
        "n_videos": n_videos,
        "n_keyframes": n_keyframes,
        "n_classes": n_classes,
        "avg_keyframes": round(n_keyframes / max(n_videos, 1), 2),
        "tau": config.TAU,
        "max_kf": config.MAX_KF,
        "feature_sets": fsets,
        "default_weights": config.DEFAULT_WEIGHTS,
        "report_charts": [
            {"key": k, "label": lbl, "subgroups": CHART_SUBGROUPS_MAP.get(k, [])}
            for k, lbl, _ in FIGURE_SPECS
        ],
        "classes": classes,
    })


def api_videos(request: Request):
    qp = request.query_params
    class_id_str = (qp.get("class_id") or "").strip()
    group_str = (qp.get("group") or "").strip()
    q_str = (qp.get("q") or "").strip()
    sort_by = (qp.get("sort") or "id").strip().lower()
    page = max(1, int(qp.get("page") or 1))
    page_size = max(6, min(60, int(qp.get("page_size") or 24)))
    offset = (page - 1) * page_size

    where_clauses = []
    sql_params = []
    if class_id_str.isdigit():
        where_clauses.append("v.class_id = %s")
        sql_params.append(int(class_id_str))
    if group_str and group_str != "ALL":
        if group_str == "Độc lập":
            where_clauses.append("c.group_name IS NULL")
        else:
            where_clauses.append("c.group_name = %s")
            sql_params.append(group_str)
    if q_str:
        where_clauses.append("(v.file_path ILIKE %s OR v.source_id ILIKE %s OR c.name ILIKE %s OR c.name_vi ILIKE %s)")
        like_pat = f"%{q_str}%"
        sql_params.extend([like_pat, like_pat, like_pat, like_pat])

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    order_sql = {
        "id": "ORDER BY v.video_id ASC",
        "kf_desc": "ORDER BY v.n_keyframes DESC, v.video_id ASC",
        "name": "ORDER BY c.name ASC, v.file_path ASC",
    }.get(sort_by, "ORDER BY v.video_id ASC")

    try:
        with db_conn() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT COUNT(*)
                FROM video v
                JOIN scene_class c ON c.class_id = v.class_id
                {where_sql}
                """,
                sql_params,
            )
            total = int(cur.fetchone()[0])

            cur.execute(
                f"""
                SELECT v.video_id, v.class_id, c.name, c.name_vi, COALESCE(c.group_name, 'Độc lập'),
                       v.source_id, sv.url, v.file_path, v.duration, v.width, v.height, v.fps, v.n_keyframes
                FROM video v
                JOIN scene_class c ON c.class_id = v.class_id
                LEFT JOIN source_video sv ON sv.source_id = v.source_id
                {where_sql}
                {order_sql}
                LIMIT %s OFFSET %s
                """,
                sql_params + [page_size, offset],
            )
            v_rows = cur.fetchall()
            vids = [int(r[0]) for r in v_rows]
            kfs_by_v = {vid: [] for vid in vids}
            if vids:
                cur.execute(
                    """
                    SELECT video_id, keyframe_id, time_sec
                    FROM keyframe
                    WHERE video_id = ANY(%s)
                    ORDER BY video_id, time_sec
                    """,
                    (vids,),
                )
                for vid, kfid, tsec in cur.fetchall():
                    kfs_by_v[int(vid)].append({
                        "keyframe_id": int(kfid),
                        "time_sec": round(float(tsec), 2),
                        "image_url": f"/api/media/kf/{int(kfid)}",
                    })
    except Exception as exc:
        return JSONResponse({"error": f"Lỗi đọc danh sách video: {exc}"}, status_code=500)

    items = []
    for r in v_rows:
        vid = int(r[0])
        kfs = kfs_by_v.get(vid, [])
        items.append({
            "video_id": vid,
            "class_id": int(r[1]),
            "class_name": r[2],
            "name_vi": r[3],
            "group_name": r[4],
            "source_id": r[5],
            "source_url": r[6] or "",
            "clip_name": Path(r[7]).name,
            "duration": round(float(r[8] or 0.0), 2),
            "width": int(r[9] or 0),
            "height": int(r[10] or 0),
            "fps": round(float(r[11] or 0.0), 2),
            "n_keyframes": int(r[12] or len(kfs)),
            "thumb_url": kfs[0]["image_url"] if kfs else "",
            "video_url": f"/api/media/video/{vid}",
            "keyframes": kfs,
        })

    total_pages = max(1, (total + page_size - 1) // page_size)
    return JSONResponse({
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "items": items,
    })


def _do_search_sync(payload: dict):
    global _LAST_QUERY_BGR
    mode = (payload.get("mode") or "all").strip().lower()
    top_k = max(1, min(10, int(payload.get("top_k") or 5)))
    custom_weights = payload.get("weights")

    img_bgr = None
    query_label = payload.get("filename") or "Ảnh tải lên"
    cached_f_raw = payload.get("cached_f_raw")
    query_preview_orig = None
    query_preview_crop = None
    orig_size = None
    intermediates_payload = None
    extract_ms = 0.0

    if cached_f_raw is not None and len(cached_f_raw) == config.N_DIMS:
        f_raw = np.array(cached_f_raw, dtype=np.float32)
    else:
        image_b64 = payload.get("image_b64")
        kf_id_in = payload.get("keyframe_id")

        if kf_id_in is not None:
            with db_conn() as conn_tmp, conn_tmp.cursor() as cur:
                cur.execute(
                    """
                    SELECT kf.image_path, v.file_path, kf.time_sec
                    FROM keyframe kf JOIN video v ON v.video_id = kf.video_id
                    WHERE kf.keyframe_id = %s
                    """,
                    (int(kf_id_in),),
                )
                row_kf = cur.fetchone()
            if not row_kf or not Path(row_kf[0]).exists():
                return {"error": "Không tìm thấy khung hình."}, 404
            img_bgr = imread_safe(Path(row_kf[0]))
            query_label = f"{Path(row_kf[1]).name} (t={float(row_kf[2]):.1f}s)"
        elif image_b64:
            if "," in image_b64:
                image_b64 = image_b64.split(",", 1)[1]
            raw_bytes = base64.b64decode(image_b64)
            arr = np.frombuffer(raw_bytes, dtype=np.uint8)
            img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        else:
            return {"error": "Thiếu ảnh đầu vào."}, 400

        if img_bgr is None:
            return {"error": "Không giải mã được tệp ảnh."}, 400

        _LAST_QUERY_BGR = img_bgr.copy()
        orig_size = {"width": int(img_bgr.shape[1]), "height": int(img_bgr.shape[0])}
        t_ext0 = time.perf_counter()
        frame_norm = crop_and_resize_16_9(img_bgr)
        f_raw, inter = extract_features_with_intermediates(img_bgr)
        extract_ms = (time.perf_counter() - t_ext0) * 1000.0

        max_prev_w = 1100
        if img_bgr.shape[1] > max_prev_w:
            scale_r = max_prev_w / float(img_bgr.shape[1])
            prev_orig = cv2.resize(img_bgr, (max_prev_w, int(round(img_bgr.shape[0] * scale_r))))
        else:
            prev_orig = img_bgr
        query_preview_orig = bgr_to_data_url(prev_orig, quality=90)
        query_preview_crop = bgr_to_data_url(frame_norm, quality=92)
        intermediates_payload = build_intermediate_visuals(inter, f_raw)

    try:
        with db_conn() as conn:
            params = load_db_params(conn)
            weights_override = None
            if mode in SET_KEYS:
                weights_override = {k: (1.0 if k == mode else 0.0) for k in SET_KEYS}
            elif mode == "custom" and isinstance(custom_weights, dict):
                tot = sum(max(0.0, float(custom_weights.get(k, 0.0))) for k in SET_KEYS)
                if tot > 0:
                    weights_override = {k: max(0.0, float(custom_weights.get(k, 0.0))) / tot for k in SET_KEYS}
                else:
                    weights_override = dict(params["weights"])

            q_norm, q_sets, q_all = transform_query_vector(f_raw, params, weights_override=weights_override)
            sc = params["scales"]
            w = weights_override or params["weights"]
            sc_g = params["subgroup_scales"]
            wt_g = params["subgroup_weights"]

            t_q0 = time.perf_counter()
            with conn.cursor() as cur:
                if mode == "all" and weights_override is None:
                    cur.execute(
                        """
                        SELECT s.video_id, s.class_name, s.file_path, s.keyframe_id,
                               kf.image_path, s.time_sec, s.dist,
                               (kf.f_color   <+> %s) / %s AS d_color,
                               (kf.f_light   <+> %s) / %s AS d_light,
                               (kf.f_layout  <+> %s) / %s AS d_layout,
                               (kf.f_surface <+> %s) / %s AS d_surface,
                               (kf.f_spatial <+> %s) / %s AS d_spatial,
                               v.source_id, sv.url, v.duration, v.width, v.height, v.fps, v.n_keyframes,
                               kf.f_raw
                        FROM search_videos(%s, %s) s
                        JOIN keyframe kf ON kf.keyframe_id = s.keyframe_id
                        JOIN video v ON v.video_id = s.video_id
                        LEFT JOIN source_video sv ON sv.source_id = v.source_id
                        ORDER BY s.dist, s.video_id
                        """,
                        (
                            q_sets["color"], sc["color"],
                            q_sets["light"], sc["light"],
                            q_sets["layout"], sc["layout"],
                            q_sets["surface"], sc["surface"],
                            q_sets["spatial"], sc["spatial"],
                            q_all, top_k,
                        ),
                    )
                else:
                    cur.execute(
                        """
                        SELECT s.video_id, s.class_name, s.file_path, s.keyframe_id,
                               kf.image_path, s.time_sec, s.dist,
                               (kf.f_color   <+> %s) / %s AS d_color,
                               (kf.f_light   <+> %s) / %s AS d_light,
                               (kf.f_layout  <+> %s) / %s AS d_layout,
                               (kf.f_surface <+> %s) / %s AS d_surface,
                               (kf.f_spatial <+> %s) / %s AS d_spatial,
                               v.source_id, sv.url, v.duration, v.width, v.height, v.fps, v.n_keyframes,
                               kf.f_raw
                        FROM search_videos_weighted(
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            %s
                        ) s
                        JOIN keyframe kf ON kf.keyframe_id = s.keyframe_id
                        JOIN video v ON v.video_id = s.video_id
                        LEFT JOIN source_video sv ON sv.source_id = v.source_id
                        ORDER BY s.dist, s.video_id
                        """,
                        (
                            q_sets["color"], sc["color"],
                            q_sets["light"], sc["light"],
                            q_sets["layout"], sc["layout"],
                            q_sets["surface"], sc["surface"],
                            q_sets["spatial"], sc["spatial"],
                            q_sets["color"], q_sets["light"], q_sets["layout"], q_sets["surface"], q_sets["spatial"],
                            w["color"], w["light"], w["layout"], w["surface"], w["spatial"],
                            sc["color"], sc["light"], sc["layout"], sc["surface"], sc["spatial"],
                            top_k,
                        ),
                    )
                rows = cur.fetchall()
                query_ms = (time.perf_counter() - t_q0) * 1000.0

                vids_top = [int(r[0]) for r in rows]
                all_kfs_by_vid = {vid: [] for vid in vids_top}
                if vids_top:
                    if mode == "all" and weights_override is None:
                        cur.execute(
                            """
                            SELECT kf.video_id, kf.keyframe_id, kf.time_sec, kf.f_all <+> %s AS dist
                            FROM keyframe kf
                            WHERE kf.video_id = ANY(%s)
                            ORDER BY kf.video_id, kf.time_sec
                            """,
                            (q_all, vids_top),
                        )
                    else:
                        cur.execute(
                            """
                            SELECT kf.video_id, kf.keyframe_id, kf.time_sec,
                                   %s * (kf.f_color   <+> %s) / %s +
                                   %s * (kf.f_light   <+> %s) / %s +
                                   %s * (kf.f_layout  <+> %s) / %s +
                                   %s * (kf.f_surface <+> %s) / %s +
                                   %s * (kf.f_spatial <+> %s) / %s AS dist
                            FROM keyframe kf
                            WHERE kf.video_id = ANY(%s)
                            ORDER BY kf.video_id, kf.time_sec
                            """,
                            (
                                w["color"], q_sets["color"], sc["color"],
                                w["light"], q_sets["light"], sc["light"],
                                w["layout"], q_sets["layout"], sc["layout"],
                                w["surface"], q_sets["surface"], sc["surface"],
                                w["spatial"], q_sets["spatial"], sc["spatial"],
                                vids_top,
                            ),
                        )
                    for vid, kfid, tsec, kdist in cur.fetchall():
                        kd = float(kdist)
                        all_kfs_by_vid[int(vid)].append({
                            "keyframe_id": int(kfid),
                            "time_sec": round(float(tsec), 2),
                            "dist": round(kd, 4),
                            "similarity": round(1.0 / (1.0 + kd), 4),
                            "image_url": f"/api/media/kf/{int(kfid)}",
                        })
    except Exception as exc:
        return {"error": f"Lỗi truy vấn CSDL: {exc}"}, 500

    norm_table = []
    for dim_idx, name, set_name, is_hist in config.FEATURE_DIMS:
        if is_hist:
            continue
        norm_table.append({
            "dim_index": dim_idx,
            "label": DIM_VI_MAP.get(name, name),
            "set_label": SET_VI_MAP.get(set_name, set_name),
            "raw": round(float(f_raw[dim_idx]), 5),
            "p01": round(float(params["p01"][dim_idx]), 5),
            "p99": round(float(params["p99"][dim_idx]), 5),
            "norm": round(float(q_norm[dim_idx]), 4),
        })

    results = []
    for rank, r in enumerate(rows, start=1):
        vid = int(r[0])
        cls_name = r[1]
        kfid = int(r[3])
        dist = float(r[6])
        d_c, d_l, d_la, d_s, d_sp = float(r[7]), float(r[8]), float(r[9]), float(r[10]), float(r[11])
        clip_name = Path(r[2]).name

        components = [
            {"key": "color", "label": "Màu sắc", "dist_scaled": round(d_c, 4), "sim": round(1.0 / (1.0 + d_c), 4), "weight": round(w["color"], 4), "contrib": round(w["color"] * d_c, 4)},
            {"key": "light", "label": "Ánh sáng", "dist_scaled": round(d_l, 4), "sim": round(1.0 / (1.0 + d_l), 4), "weight": round(w["light"], 4), "contrib": round(w["light"] * d_l, 4)},
            {"key": "layout", "label": "Bố cục", "dist_scaled": round(d_la, 4), "sim": round(1.0 / (1.0 + d_la), 4), "weight": round(w["layout"], 4), "contrib": round(w["layout"] * d_la, 4)},
            {"key": "surface", "label": "Bề mặt", "dist_scaled": round(d_s, 4), "sim": round(1.0 / (1.0 + d_s), 4), "weight": round(w["surface"], 4), "contrib": round(w["surface"] * d_s, 4)},
            {"key": "spatial", "label": "Màu 3 dải", "dist_scaled": round(d_sp, 4), "sim": round(1.0 / (1.0 + d_sp), 4), "weight": round(w["spatial"], 4), "contrib": round(w["spatial"] * d_sp, 4)},
        ]

        kfs_list = all_kfs_by_vid.get(vid, [])
        for k in kfs_list:
            k["is_best"] = (k["keyframe_id"] == kfid)

        kf_raw = vec_to_np(r[19])
        kf_metrics = {
            "brightness": round(float(kf_raw[35]), 3),
            "contrast_std": round(float(kf_raw[36]), 3),
            "glare_area": round(float(kf_raw[38]), 4),
            "horizon_adj": round(float(kf_raw[52]), 3),
            "horizon_clarity": round(float(kf_raw[53]), 3),
            "sky_ratio": round(float(kf_raw[54]), 4),
            "edge_density": round(float(kf_raw[65]), 4),
            "smoothness": round(float(kf_raw[67]), 3),
            "entropy": round(float(kf_raw[68]), 3),
            "glcm_contrast": round(float(kf_raw[128]), 5),
            "glcm_homogeneity": round(float(kf_raw[129]), 4),
            "glcm_energy": round(float(kf_raw[130]), 4),
        }

        kf_norm_vec, _, _ = transform_query_vector(kf_raw, params, weights_override=weights_override)

        subgroups_compare = {}
        subgroups_list = []
        for gname, sname, fdim, ndim in config.FEATURE_SUBGROUPS:
            dg = float(np.sum(np.abs(q_norm[fdim : fdim + ndim] - kf_norm_vec[fdim : fdim + ndim]))) / float(sc_g[gname])
            sg_sim = 1.0 / (1.0 + dg)
            item_g = {
                "key": gname,
                "label": SUBGROUP_VI_MAP.get(gname, gname),
                "set_key": sname,
                "set_label": SET_VI_MAP.get(sname, sname),
                "n_dims": ndim,
                "weight": round(float(wt_g[gname]), 2),
                "dist_scaled": round(dg, 3),
                "sim": round(sg_sim, 4),
                "sim_pct": round(sg_sim * 100.0, 1),
            }
            subgroups_compare[gname] = item_g
            subgroups_list.append(item_g)

        scalar_diffs = []
        for dim_idx, name, set_name, is_hist in config.FEATURE_DIMS:
            if is_hist:
                continue
            qv = float(q_norm[dim_idx])
            kv = float(kf_norm_vec[dim_idx])
            scalar_diffs.append({
                "label": DIM_VI_MAP.get(name, name),
                "set_label": SET_VI_MAP.get(set_name, set_name),
                "q_norm": round(qv, 3),
                "kf_norm": round(kv, 3),
                "diff": round(abs(qv - kv), 3),
            })
        scalar_diffs.sort(key=lambda x: x["diff"])
        top_similar_5 = scalar_diffs[:5]
        top_diff_5 = list(reversed(scalar_diffs[-5:]))

        kf_steps = get_keyframe_steps_cached(kfid, r[4])

        results.append({
            "rank": rank,
            "video_id": vid,
            "class_name": cls_name,
            "name_vi": CLASS_VI_MAP.get(cls_name, cls_name),
            "group_name": CLASS_GRP_MAP.get(cls_name, "Độc lập"),
            "clip_name": clip_name,
            "video_url": f"/api/media/video/{vid}",
            "keyframe_id": kfid,
            "keyframe_url": f"/api/media/kf/{kfid}",
            "time_sec": round(float(r[5]), 2),
            "dist": round(dist, 4),
            "similarity": round(1.0 / (1.0 + dist), 4),
            "similarity_pct": round((1.0 / (1.0 + dist)) * 100.0, 1),
            "components": components,
            "subgroups_compare": subgroups_compare,
            "subgroups_list": subgroups_list,
            "kf_metrics": kf_metrics,
            "top_similar_5": top_similar_5,
            "top_diff_5": top_diff_5,
            "kf_steps": kf_steps,
            "source_id": r[12],
            "source_url": r[13] or "",
            "duration": round(float(r[14] or 0.0), 2),
            "width": int(r[15] or 0),
            "height": int(r[16] or 0),
            "fps": round(float(r[17] or 0.0), 2),
            "n_keyframes": int(r[18] or len(kfs_list)),
            "keyframes": kfs_list,
        })

    top1_sim = results[0]["similarity"] if results else 0.0
    top5_avg_sim = float(np.mean([r["similarity"] for r in results])) if results else 0.0
    domain_alert = classify_domain_alert(top1_sim, top5_avg_sim)

    query_metrics = {
        "brightness": round(float(f_raw[35]), 3),
        "contrast_std": round(float(f_raw[36]), 3),
        "glare_area": round(float(f_raw[38]), 4),
        "horizon_adj": round(float(f_raw[52]), 3),
        "horizon_clarity": round(float(f_raw[53]), 3),
        "sky_ratio": round(float(f_raw[54]), 4),
        "edge_density": round(float(f_raw[65]), 4),
        "smoothness": round(float(f_raw[67]), 3),
        "entropy": round(float(f_raw[68]), 3),
        "glcm_contrast": round(float(f_raw[128]), 5),
        "glcm_homogeneity": round(float(f_raw[129]), 4),
        "glcm_energy": round(float(f_raw[130]), 4),
    }

    query_summary = {
        "filename": query_label,
        "orig_size": orig_size,
        "preview_orig": query_preview_orig,
        "preview_crop": query_preview_crop,
        "f_raw": [round(float(x), 6) for x in f_raw],
        "metrics": query_metrics,
        "intermediates": intermediates_payload,
        "norm_table": norm_table,
    }

    return {
        "mode": mode,
        "weights_used": {k: round(float(v), 4) for k, v in w.items()},
        "scales": {k: round(float(v), 4) for k, v in sc.items()},
        "extract_ms": round(extract_ms, 2),
        "query_ms": round(query_ms, 2),
        "domain_alert": domain_alert,
        "query": query_summary,
        "results": results,
    }, 200


async def api_search(request: Request):
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"error": "Dữ liệu không hợp lệ."}, status_code=400)
    data, status = await run_in_threadpool(_do_search_sync, payload)
    return JSONResponse(data, status_code=status)


def _render_report_chart_sync(fig_key: str, target: str, kfid_str: str):
    if target == "kf" and kfid_str.isdigit():
        kfid = int(kfid_str)
        kpath = _KF_PATHS.get(kfid)
        if kpath is None:
            with db_conn() as conn, conn.cursor() as cur:
                cur.execute("SELECT image_path FROM keyframe WHERE keyframe_id = %s", (kfid,))
                row = cur.fetchone()
            if not row:
                return None, 404
            kpath = Path(row[0])
            _KF_PATHS[kfid] = kpath
        img_bgr = imread_safe(kpath)
    else:
        img_bgr = _LAST_QUERY_BGR

    if img_bgr is None:
        return None, 404
    try:
        png_bytes = render_figure_bytes(img_bgr, fig_key, dpi=140)
        return png_bytes, 200
    except KeyError:
        return None, 404


async def api_report_chart(request: Request):
    fig_key = request.path_params["fig_key"]
    target = (request.query_params.get("target") or "query").strip().lower()
    kfid_str = (request.query_params.get("keyframe_id") or "").strip()
    png_bytes, status = await run_in_threadpool(_render_report_chart_sync, fig_key, target, kfid_str)
    if status != 200 or png_bytes is None:
        return Response("Not found", status_code=status)
    return Response(png_bytes, media_type="image/png", headers={"Cache-Control": "no-store"})


def api_media_video(request: Request):
    vid = int(request.path_params["video_id"])
    vpath = _VIDEO_PATHS.get(vid)
    if vpath is None:
        with db_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT file_path FROM video WHERE video_id = %s", (vid,))
            row = cur.fetchone()
        if not row:
            return Response("Not found", status_code=404)
        vpath = Path(row[0])
        _VIDEO_PATHS[vid] = vpath
    if not vpath.exists():
        return Response("File missing", status_code=404)
    return FileResponse(vpath, media_type="video/mp4")


def api_media_keyframe(request: Request):
    kfid = int(request.path_params["keyframe_id"])
    kpath = _KF_PATHS.get(kfid)
    if kpath is None:
        with db_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT image_path FROM keyframe WHERE keyframe_id = %s", (kfid,))
            row = cur.fetchone()
        if not row:
            return Response("Not found", status_code=404)
        kpath = Path(row[0])
        _KF_PATHS[kfid] = kpath
    if not kpath.exists():
        return Response("File missing", status_code=404)
    return FileResponse(kpath, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=3600"})


def api_keyframe_steps(request: Request):
    kfid = int(request.path_params["keyframe_id"])
    vis = get_keyframe_steps_cached(kfid)
    if vis is None:
        return JSONResponse({"error": "Not found"}, status_code=404)
    return JSONResponse(vis)


@asynccontextmanager
async def lifespan(app):
    try:
        await run_in_threadpool(warm_media_caches)
    except Exception as exc:
        print(f"[WARN] Chua nap duoc cache duong dan media: {exc}")
    yield
    if _DB_POOL is not None:
        _DB_POOL.closeall()


routes = [
    Route("/", index_page),
    Route("/api/meta", api_meta),
    Route("/api/videos", api_videos),
    Route("/api/search", api_search, methods=["POST"]),
    Route("/api/report_chart/{fig_key:str}", api_report_chart),
    Route("/api/keyframe_steps/{keyframe_id:int}", api_keyframe_steps),
    Route("/api/media/video/{video_id:int}", api_media_video),
    Route("/api/media/kf/{keyframe_id:int}", api_media_keyframe),
    Mount("/static", app=StaticFiles(directory=str(WEB_DIR)), name="static"),
]

app = Starlette(debug=False, routes=routes, lifespan=lifespan)

if __name__ == "__main__":
    print("Dang khoi dong giao dien Web tai http://127.0.0.1:8000 ...")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
