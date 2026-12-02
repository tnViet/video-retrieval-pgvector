"""
search.py
Giai doan E - Tim kiem Top 5 video tuong dong cho 1 anh truy van bat ky (158 chieu, 5 bo, 16 nhom con).
"""
import argparse
import time
from pathlib import Path

import cv2
import numpy as np
import psycopg2
from pgvector.psycopg2 import register_vector

import config
from features import extract_features


def imread_safe(path: Path):
    buf = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def load_db_params(conn):
    """Doc tham so chuan hoa (feature_dim), 5 bo (feature_set) va 16 nhom con (feature_subgroup)."""
    with conn.cursor() as cur:
        cur.execute("SELECT dim_index, name, set_name, is_hist, p01, p99 FROM feature_dim ORDER BY dim_index")
        dim_rows = cur.fetchall()
        cur.execute("SELECT set_name, first_dim, n_dims, scale, weight FROM feature_set ORDER BY first_dim")
        set_rows = cur.fetchall()
        cur.execute("SELECT subgroup_name, set_name, first_dim, n_dims, scale, weight FROM feature_subgroup ORDER BY first_dim")
        sub_rows = cur.fetchall()

    p01 = np.array([float(r[4]) for r in dim_rows], dtype=np.float32)
    p99 = np.array([float(r[5]) for r in dim_rows], dtype=np.float32)
    is_hist = np.array([bool(r[3]) for r in dim_rows], dtype=bool)
    dim_names = [r[1] for r in dim_rows]

    scales, weights, set_meta = {}, {}, {}
    for sname, fdim, ndim, sc, wt in set_rows:
        scales[sname] = float(sc)
        weights[sname] = float(wt)
        set_meta[sname] = {"first_dim": int(fdim), "n_dims": int(ndim), "scale": float(sc), "weight": float(wt)}

    subgroup_scales, subgroup_weights, subgroup_meta = {}, {}, []
    for gname, sname, fdim, ndim, sc, wt in sub_rows:
        subgroup_scales[gname] = float(sc)
        subgroup_weights[gname] = float(wt)
        subgroup_meta.append({
            "subgroup_name": gname,
            "set_name": sname,
            "first_dim": int(fdim),
            "n_dims": int(ndim),
            "scale": float(sc),
            "weight": float(wt),
        })

    return {
        "dim_names": dim_names,
        "is_hist": is_hist,
        "p01": p01,
        "p99": p99,
        "scales": scales,
        "weights": weights,
        "set_meta": set_meta,
        "subgroup_scales": subgroup_scales,
        "subgroup_weights": subgroup_weights,
        "subgroup_meta": subgroup_meta,
    }


def transform_query_vector(f_raw: np.ndarray, params: dict, weights_override: dict = None):
    """
    Chuan hoa phan vi 1..99 cho 64 chieu vo huong.
    - Neu weights_override is None (che do mac dinh 'all'): tinh q_all theo 16 nhom con (w_g / s_g).
    - Neu weights_override duoc truyen (rieng 1 bo hoac tuy chinh 5 bo): tinh q_all theo 5 bo (w_b / s_b).
    """
    p01 = params["p01"]
    p99 = params["p99"]
    is_hist = params["is_hist"]
    scales = params["scales"]
    n_dims = len(p01)

    q_norm = f_raw.copy().astype(np.float32)
    for i in range(n_dims):
        if is_hist[i]:
            continue
        span = float(p99[i] - p01[i])
        if span >= config.NORM_MIN_SPREAD:
            q_norm[i] = float(np.clip((q_norm[i] - p01[i]) / span, 0.0, 1.0))

    q_sets = {
        "color": q_norm[0:35],
        "light": q_norm[35:52],
        "layout": q_norm[52:65],
        "surface": q_norm[65:131],
        "spatial": q_norm[131:158],
    }

    parts = []
    if weights_override is None and params.get("subgroup_scales"):
        sc_g = params["subgroup_scales"]
        wt_g = params["subgroup_weights"]
        for gname, _, fdim, ndim in config.FEATURE_SUBGROUPS:
            factor = float(wt_g[gname]) / float(sc_g[gname])
            parts.append(q_norm[fdim : fdim + ndim] * factor)
    else:
        weights = params["weights"] if weights_override is None else weights_override
        for set_name, _, _ in config.FEATURE_SETS:
            factor = float(weights[set_name]) / float(scales[set_name])
            parts.append(q_sets[set_name] * factor)

    q_all = np.concatenate(parts).astype(np.float32)
    return q_norm, q_sets, q_all


def search_top_keyframes_detail(conn, q_sets: dict, q_all: np.ndarray, scales: dict, top_n: int = 10):
    """Truy van 10 khung hinh gan nhat kem khoang cach rieng cua 5 bo."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT kf.keyframe_id,
                   kf.video_id,
                   c.name AS class_name,
                   v.file_path,
                   kf.time_sec,
                   kf.image_path,
                   (kf.f_color   <+> %s) / %s AS d_color,
                   (kf.f_light   <+> %s) / %s AS d_light,
                   (kf.f_layout  <+> %s) / %s AS d_layout,
                   (kf.f_surface <+> %s) / %s AS d_surface,
                   (kf.f_spatial <+> %s) / %s AS d_spatial,
                   kf.f_all      <+> %s       AS d_total
            FROM keyframe kf
            JOIN video v ON v.video_id = kf.video_id
            JOIN scene_class c ON c.class_id = v.class_id
            ORDER BY kf.f_all <+> %s
            LIMIT %s
            """,
            (
                q_sets["color"], scales["color"],
                q_sets["light"], scales["light"],
                q_sets["layout"], scales["layout"],
                q_sets["surface"], scales["surface"],
                q_sets["spatial"], scales["spatial"],
                q_all,
                q_all,
                top_n,
            ),
        )
        rows = cur.fetchall()

    out = []
    for r in rows:
        out.append({
            "keyframe_id": r[0],
            "video_id": r[1],
            "class_name": r[2],
            "video_path": r[3],
            "time_sec": float(r[4]),
            "image_path": r[5],
            "d_color": float(r[6]),
            "d_light": float(r[7]),
            "d_layout": float(r[8]),
            "d_surface": float(r[9]),
            "d_spatial": float(r[10]),
            "d_total": float(r[11]),
        })
    return out


def search_by_image(
    image_path: str,
    top_k: int = 5,
    mode: str = "all",
    custom_weights: dict = None,
    conn=None,
):
    """
    Tim top_k video giong nhat voi anh dau vao.
    mode: 'all' (mac dinh 16 nhom con, goi search_videos), hoac 'color'|'light'|'layout'|'surface'|'spatial'|'custom'.
    """
    img_bgr = imread_safe(Path(image_path))
    if img_bgr is None:
        raise FileNotFoundError(f"Khong doc duoc tep anh: {image_path}")

    t_ext0 = time.perf_counter()
    f_raw = extract_features(img_bgr)
    extract_ms = (time.perf_counter() - t_ext0) * 1000.0

    own_conn = conn is None
    if own_conn:
        conn = psycopg2.connect(config.DB_DSN)
        register_vector(conn)

    set_keys = ("color", "light", "layout", "surface", "spatial")
    try:
        params = load_db_params(conn)
        weights_override = None
        if mode in set_keys:
            weights_override = {k: (1.0 if k == mode else 0.0) for k in set_keys}
        elif mode == "custom" and custom_weights is not None:
            total_w = sum(max(0.0, float(custom_weights.get(k, 0.0))) for k in set_keys)
            if total_w > 0:
                weights_override = {k: max(0.0, float(custom_weights.get(k, 0.0))) / total_w for k in set_keys}

        q_norm, q_sets, q_all = transform_query_vector(f_raw, params, weights_override=weights_override)

        t_q0 = time.perf_counter()
        with conn.cursor() as cur:
            if mode == "all" and weights_override is None:
                cur.execute(
                    """
                    SELECT s.video_id, s.class_name, s.file_path, s.keyframe_id,
                           kf.image_path, s.time_sec, s.dist
                    FROM search_videos(%s, %s) s
                    JOIN keyframe kf ON kf.keyframe_id = s.keyframe_id
                    ORDER BY s.dist, s.video_id
                    """,
                    (q_all, top_k),
                )
            else:
                w = weights_override or params["weights"]
                sc = params["scales"]
                cur.execute(
                    """
                    SELECT s.video_id, s.class_name, s.file_path, s.keyframe_id,
                           kf.image_path, s.time_sec, s.dist
                    FROM search_videos_weighted(
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        %s
                    ) s
                    JOIN keyframe kf ON kf.keyframe_id = s.keyframe_id
                    ORDER BY s.dist, s.video_id
                    """,
                    (
                        q_sets["color"], q_sets["light"], q_sets["layout"], q_sets["surface"], q_sets["spatial"],
                        w["color"], w["light"], w["layout"], w["surface"], w["spatial"],
                        sc["color"], sc["light"], sc["layout"], sc["surface"], sc["spatial"],
                        top_k,
                    ),
                )
            rows = cur.fetchall()
        query_ms = (time.perf_counter() - t_q0) * 1000.0

        results = []
        for rank, r in enumerate(rows, start=1):
            dist = float(r[6])
            results.append({
                "rank": rank,
                "video_id": r[0],
                "class_name": r[1],
                "file_path": r[2],
                "keyframe_id": r[3],
                "keyframe_path": r[4],
                "time_sec": float(r[5]),
                "dist": dist,
                "similarity": 1.0 / (1.0 + dist),
            })

        return {
            "image_path": str(image_path),
            "mode": mode,
            "extract_ms": extract_ms,
            "query_ms": query_ms,
            "results": results,
            "f_raw": f_raw,
            "q_norm": q_norm,
            "q_sets": q_sets,
            "q_all": q_all,
            "params": params,
        }
    finally:
        if own_conn:
            conn.close()


def main():
    parser = argparse.ArgumentParser(description="Tim 5 video tuong dong nhat voi 1 anh dau vao (158 chieu).")
    parser.add_argument("image", type=str, help="Duong dan tep anh truy van (.jpg/.png)")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--mode", choices=["all", "color", "light", "layout", "surface", "spatial"], default="all")
    args = parser.parse_args()

    out = search_by_image(args.image, top_k=args.top_k, mode=args.mode)
    print(f"\nAnh truy van : {out['image_path']} (che do: {out['mode']})")
    print(f"Thoi gian    : trich rut = {out['extract_ms']:.2f} ms | truy van SQL = {out['query_ms']:.2f} ms\n")
    print(f"{'Hang':<5} {'Lop':<16} {'Do tuong dong':<15} {'Khoang cach':<13} {'Giay':<7} {'Video'}")
    print("-" * 92)
    for r in out["results"]:
        print(
            f"{r['rank']:<5} {r['class_name']:<16} {r['similarity']:<15.4f} "
            f"{r['dist']:<13.4f} {r['time_sec']:<7.1f} {Path(r['file_path']).name}"
        )


if __name__ == "__main__":
    main()
