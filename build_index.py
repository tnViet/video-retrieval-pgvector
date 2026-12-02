"""
build_index.py
Giai doan D - Chuan hoa, tinh thang 5 bo & 16 nhom con, tao f_all (158 chieu),
dung chi muc HNSW va chay 6 bai kiem tra CSDL (Muc 6.7):
  4. Tinh phan vi 1 va 99 cho 64 chieu vo huong (ap quy tac suy bien), ghi feature_dim.
  5. Chuan hoa va ghi 5 cot f_color, f_light, f_layout, f_surface, f_spatial trong keyframe.
  6. Tinh thang s_b (5 bo) va s_g (16 nhom con) tren 10000 cap khung khac video.
  7. Tinh vector gop f_all = [ (w_g / s_g) * f_g ] theo 16 nhom con, ghi keyframe.
  8. Tao chi muc HNSW (sql/03_index.sql) va chay 6 bai kiem tra CSDL.
"""
import argparse
import numpy as np
import psycopg2
from pgvector.psycopg2 import register_vector

import config


def vec_to_np(v) -> np.ndarray:
    """Chuyen pgvector.Vector (hoac ndarray) sang numpy float32."""
    if hasattr(v, "to_numpy"):
        return v.to_numpy().astype(np.float32)
    return np.asarray(v, dtype=np.float32)


def compute_percentiles(raw_matrix: np.ndarray):
    """Tinh (p01, p99) cho 158 chieu theo quy tac Muc 4.4."""
    n_dims = raw_matrix.shape[1]
    p01_arr = np.zeros(n_dims, dtype=np.float32)
    p99_arr = np.ones(n_dims, dtype=np.float32)
    degenerate = []

    for dim_idx, name, _, is_hist in config.FEATURE_DIMS[:n_dims]:
        if is_hist:
            p01_arr[dim_idx] = 0.0
            p99_arr[dim_idx] = 1.0
            continue
        col = raw_matrix[:, dim_idx]
        lo, hi = np.percentile(col, [1, 99])
        if (hi - lo) < config.NORM_MIN_SPREAD:
            lo, hi = float(np.min(col)), float(np.max(col))
        if (hi - lo) < config.NORM_MIN_SPREAD:
            lo, hi = 0.0, 1.0
            degenerate.append(name)
        p01_arr[dim_idx] = float(lo)
        p99_arr[dim_idx] = float(hi)

    return p01_arr, p99_arr, degenerate


def normalize_matrix(raw_matrix: np.ndarray, p01: np.ndarray, p99: np.ndarray) -> np.ndarray:
    """Chuan hoa 64 chieu vo huong ve [0, 1] theo phan vi; giu nguyen 94 chieu luoc do."""
    n_dims = raw_matrix.shape[1]
    norm = raw_matrix.copy().astype(np.float32)
    for dim_idx, _, _, is_hist in config.FEATURE_DIMS[:n_dims]:
        if is_hist:
            continue
        span = float(p99[dim_idx] - p01[dim_idx])
        if span >= config.NORM_MIN_SPREAD:
            norm[:, dim_idx] = np.clip((norm[:, dim_idx] - p01[dim_idx]) / span, 0.0, 1.0)
    return norm


def _sample_diff_video_pairs(video_ids: np.ndarray):
    rng = np.random.default_rng(config.SCALE_RANDOM_SEED)
    n = len(video_ids)
    idx_a, idx_b = [], []
    batch = config.SCALE_NUM_PAIRS * 2
    while len(idx_a) < config.SCALE_NUM_PAIRS:
        a = rng.integers(0, n, size=batch)
        b = rng.integers(0, n, size=batch)
        valid = video_ids[a] != video_ids[b]
        idx_a.extend(a[valid].tolist())
        idx_b.extend(b[valid].tolist())
    return np.array(idx_a[: config.SCALE_NUM_PAIRS], dtype=np.int64), np.array(idx_b[: config.SCALE_NUM_PAIRS], dtype=np.int64)


def compute_scales(norm_matrix: np.ndarray, video_ids: np.ndarray) -> dict:
    """Tinh thang s_b cho 5 bo tren 10000 cap khung khac video."""
    a, b = _sample_diff_video_pairs(video_ids)
    scales = {}
    for set_name, first_dim, n_dims in config.FEATURE_SETS:
        if first_dim + n_dims > norm_matrix.shape[1]:
            continue
        sub = norm_matrix[:, first_dim : first_dim + n_dims]
        s = float(np.mean(np.sum(np.abs(sub[a] - sub[b]), axis=1)))
        scales[set_name] = s if s > 1e-6 else 1.0
    return scales


def compute_subgroup_scales(norm_matrix: np.ndarray, video_ids: np.ndarray) -> dict:
    """Tinh thang s_g cho 16 nhom con tren cung 10000 cap khung khac video."""
    a, b = _sample_diff_video_pairs(video_ids)
    scales = {}
    for gname, _, first_dim, n_dims in config.FEATURE_SUBGROUPS:
        if first_dim + n_dims > norm_matrix.shape[1]:
            continue
        sub = norm_matrix[:, first_dim : first_dim + n_dims]
        s = float(np.mean(np.sum(np.abs(sub[a] - sub[b]), axis=1)))
        scales[gname] = s if s > 1e-6 else 1.0
    return scales


def build_f_all(norm_matrix: np.ndarray, scales: dict, weights: dict) -> np.ndarray:
    """Tinh vector gop theo 5 bo: x_all = [ (w_b / s_b) * x_b ]."""
    parts = []
    for set_name, first_dim, n_dims in config.FEATURE_SETS:
        if first_dim + n_dims > norm_matrix.shape[1]:
            continue
        factor = float(weights[set_name]) / float(scales[set_name])
        parts.append(norm_matrix[:, first_dim : first_dim + n_dims] * factor)
    return np.hstack(parts).astype(np.float32)


def build_f_all_subgroups(norm_matrix: np.ndarray, subgroup_scales: dict, subgroup_weights: dict) -> np.ndarray:
    """Tinh vector gop toi uu theo 16 nhom con: x_all = [ (w_g / s_g) * x_g ]."""
    parts = []
    for gname, _, first_dim, n_dims in config.FEATURE_SUBGROUPS:
        factor = float(subgroup_weights[gname]) / float(subgroup_scales[gname])
        parts.append(norm_matrix[:, first_dim : first_dim + n_dims] * factor)
    return np.hstack(parts).astype(np.float32)


def run_db_checks(conn):
    """6 bai kiem tra CSDL bat buoc o Muc 6.7 (cap nhat 158 chieu, 5 bo, 16 nhom con)."""
    print("\n================ KIEM TRA CSDL (MUC 6.7) ================")
    all_ok = True
    with conn.cursor() as cur:
        # 1. >= 500 video va moi lop >= 30
        cur.execute("SELECT COUNT(*) FROM video")
        total_v = cur.fetchone()[0]
        cur.execute(
            """
            SELECT c.name, COUNT(v.video_id) AS cnt
            FROM scene_class c
            LEFT JOIN video v ON v.class_id = c.class_id
            GROUP BY c.name
            ORDER BY cnt ASC
            """
        )
        cls_counts = cur.fetchall()
        min_cls, min_cnt = cls_counts[0]
        ok1 = (total_v >= 500) and (min_cnt >= 30)
        print(f"[{'DAT' if ok1 else 'LOI'}] 1. Tong video={total_v} (>=500), lop it nhat={min_cls} ({min_cnt} >=30)")
        all_ok &= ok1

        # 2. moi video co 1..5 keyframe va khop n_keyframes
        cur.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT v.video_id, v.n_keyframes, COUNT(kf.keyframe_id) AS actual_kf
                FROM video v
                LEFT JOIN keyframe kf ON kf.video_id = v.video_id
                GROUP BY v.video_id, v.n_keyframes
            ) t
            WHERE actual_kf < 1 OR actual_kf > 5 OR actual_kf <> n_keyframes
            """
        )
        bad_kf = cur.fetchone()[0]
        ok2 = bad_kf == 0
        print(f"[{'DAT' if ok2 else 'LOI'}] 2. Video sai so keyframe (1..5 hoac lech n_keyframes): {bad_kf}")
        all_ok &= ok2

        # 3. khong cot vector nao NULL trong keyframe
        cur.execute(
            """
            SELECT COUNT(*) FROM keyframe
            WHERE f_raw IS NULL OR f_color IS NULL OR f_light IS NULL
               OR f_layout IS NULL OR f_surface IS NULL OR f_spatial IS NULL OR f_all IS NULL
            """
        )
        null_v = cur.fetchone()[0]
        ok3 = null_v == 0
        print(f"[{'DAT' if ok3 else 'LOI'}] 3. Dong keyframe bi NULL vector: {null_v}")
        all_ok &= ok3

        # 4. feature_dim co 158 dong, 94 luoc do, moi dong p99 > p01
        cur.execute(
            "SELECT COUNT(*), SUM(CASE WHEN is_hist THEN 1 ELSE 0 END), SUM(CASE WHEN p99 > p01 THEN 1 ELSE 0 END) FROM feature_dim"
        )
        n_dim, n_hist, n_valid_range = cur.fetchone()
        ok4 = (n_dim == config.N_DIMS) and (n_hist == config.N_HIST_DIMS) and (n_valid_range == config.N_DIMS)
        print(f"[{'DAT' if ok4 else 'LOI'}] 4. feature_dim={n_dim}/{config.N_DIMS}, luoc do={n_hist}/{config.N_HIST_DIMS}, p99>p01={n_valid_range}/{config.N_DIMS}")
        all_ok &= ok4

        # 5. 20 khung ngau nhien truy van bang chinh f_all phai dung dau voi dist ~ 0
        cur.execute("SELECT keyframe_id, video_id, f_all FROM keyframe ORDER BY random() LIMIT 20")
        samples = cur.fetchall()
        passed_self = 0
        for kf_id, vid, f_all in samples:
            cur.execute("SELECT video_id, dist FROM search_videos(%s, 1)", (f_all,))
            top1 = cur.fetchone()
            if top1 and top1[0] == vid and abs(top1[1]) < 1e-5:
                passed_self += 1
        ok5 = passed_self == len(samples) and len(samples) > 0
        print(f"[{'DAT' if ok5 else 'LOI'}] 5. Tu truy van 20 khung ngau nhien: {passed_self}/{len(samples)} dung Top 1 (dist=0)")
        all_ok &= ok5

        # 6. Tong trong so 5 bo & 16 nhom con = 1; khoang cach TB L1/s trong [0.9, 1.1]
        cur.execute("SELECT set_name, scale, weight FROM feature_set")
        fsets = {r[0]: (float(r[1]), float(r[2])) for r in cur.fetchall()}
        cur.execute("SELECT subgroup_name, first_dim, n_dims, scale, weight FROM feature_subgroup")
        fsubs = cur.fetchall()
        w_sum_sets = sum(v[1] for v in fsets.values())
        w_sum_subs = sum(float(r[4]) for r in fsubs)

        cur.execute("SELECT video_id, f_color, f_light, f_layout, f_surface, f_spatial FROM keyframe")
        kf_rows = cur.fetchall()
        vids = np.array([r[0] for r in kf_rows])
        norm_mat = np.stack(
            [np.concatenate([vec_to_np(r[1]), vec_to_np(r[2]), vec_to_np(r[3]), vec_to_np(r[4]), vec_to_np(r[5])]) for r in kf_rows],
            axis=0,
        )
        rng = np.random.default_rng(123)
        n_k = len(kf_rows)
        pa, pb = [], []
        while len(pa) < 2000:
            a = rng.integers(0, n_k, size=4000)
            b = rng.integers(0, n_k, size=4000)
            m = vids[a] != vids[b]
            pa.extend(a[m].tolist())
            pb.extend(b[m].tolist())
        pa, pb = np.array(pa[:2000]), np.array(pb[:2000])

        mean_scaled_sets = {}
        ok6 = (abs(w_sum_sets - 1.0) < 1e-5) and (abs(w_sum_subs - 1.0) < 1e-5)
        for set_name, fdim, ndim in config.FEATURE_SETS:
            s_val = fsets[set_name][0]
            avg_d = float(np.mean(np.sum(np.abs(norm_mat[pa, fdim : fdim + ndim] - norm_mat[pb, fdim : fdim + ndim]), axis=1)) / s_val)
            mean_scaled_sets[set_name] = round(avg_d, 4)
            if not (0.9 <= avg_d <= 1.1):
                ok6 = False

        bad_sub = []
        for gname, fdim, ndim, sg, _ in fsubs:
            avg_g = float(np.mean(np.sum(np.abs(norm_mat[pa, fdim : fdim + ndim] - norm_mat[pb, fdim : fdim + ndim]), axis=1)) / float(sg))
            if not (0.9 <= avg_g <= 1.1):
                bad_sub.append((gname, round(avg_g, 4)))
                ok6 = False

        print(
            f"[{'DAT' if ok6 else 'LOI'}] 6. Tong w_5bo={w_sum_sets:.4f}, w_16nhom={w_sum_subs:.4f}; "
            f"TB L1/s 5 bo={mean_scaled_sets}; nhom con lech={bad_sub}"
        )
        all_ok &= ok6

    print("=========================================================")
    print("KET QUA CHUNG:", "TAT CA 6 KIEM TRA DEU DAT!" if all_ok else "CO MUC CHUA DAT, CAN XEM LAI.")
    return all_ok


def main():
    parser = argparse.ArgumentParser(description="Chuan hoa 158 chieu, tinh thang 5 bo & 16 nhom con, tao f_all va HNSW.")
    parser.add_argument(
        "--weights-only",
        action="store_true",
        help="Chi tinh lai f_all va dung lai chi muc khi doi trong so trong feature_subgroup",
    )
    args = parser.parse_args()

    conn = psycopg2.connect(config.DB_DSN)
    register_vector(conn)

    with conn.cursor() as cur:
        cur.execute("SELECT keyframe_id, video_id, f_raw FROM keyframe ORDER BY keyframe_id")
        rows = cur.fetchall()
    if not rows:
        raise RuntimeError("Bang keyframe dang rong! Hay chay load_db.py truoc.")

    kf_ids = [r[0] for r in rows]
    video_ids = np.array([r[1] for r in rows], dtype=np.int64)
    raw_matrix = np.stack([vec_to_np(r[2]) for r in rows], axis=0)
    print(f"Doc {len(kf_ids)} keyframe ({raw_matrix.shape[1]} chieu) tu CSDL...")

    if not args.weights_only:
        p01, p99, degenerate = compute_percentiles(raw_matrix)
        if degenerate:
            print("[LUU Y] Dac trung suy bien (p99 - p01 < 0.001), giu gia tri goc:", degenerate)

        with conn.cursor() as cur:
            for dim_idx in range(config.N_DIMS):
                cur.execute(
                    "UPDATE feature_dim SET p01 = %s, p99 = %s WHERE dim_index = %s",
                    (float(p01[dim_idx]), float(p99[dim_idx]), dim_idx),
                )
        conn.commit()
        print(f"Buoc 4 xong: da ghi p01, p99 vao feature_dim ({config.N_DIMS} chieu).")

        norm_matrix = normalize_matrix(raw_matrix, p01, p99)
        with conn.cursor() as cur:
            for i, kf_id in enumerate(kf_ids):
                v = norm_matrix[i]
                cur.execute(
                    """
                    UPDATE keyframe
                    SET f_color = %s, f_light = %s, f_layout = %s, f_surface = %s, f_spatial = %s
                    WHERE keyframe_id = %s
                    """,
                    (v[0:35], v[35:52], v[52:65], v[65:131], v[131:158], kf_id),
                )
        conn.commit()
        print("Buoc 5 xong: da ghi 5 cot vector chuan hoa.")

        scales = compute_scales(norm_matrix, video_ids)
        subgroup_scales = compute_subgroup_scales(norm_matrix, video_ids)
        with conn.cursor() as cur:
            for set_name, s_val in scales.items():
                cur.execute("UPDATE feature_set SET scale = %s WHERE set_name = %s", (float(s_val), set_name))
            for gname, s_val in subgroup_scales.items():
                cur.execute("UPDATE feature_subgroup SET scale = %s WHERE subgroup_name = %s", (float(s_val), gname))
        conn.commit()
        print("Buoc 6 xong: thang s 5 bo =", {k: round(v, 4) for k, v in scales.items()})
        print("             thang s 16 nhom con =", {k: round(v, 4) for k, v in subgroup_scales.items()})
    else:
        with conn.cursor() as cur:
            cur.execute("SELECT dim_index, p01, p99 FROM feature_dim ORDER BY dim_index")
            dims = cur.fetchall()
            p01 = np.array([r[1] for r in dims], dtype=np.float32)
            p99 = np.array([r[2] for r in dims], dtype=np.float32)
            cur.execute("SELECT subgroup_name, scale FROM feature_subgroup")
            subgroup_scales = {r[0]: float(r[1]) for r in cur.fetchall()}
        norm_matrix = normalize_matrix(raw_matrix, p01, p99)

    with conn.cursor() as cur:
        cur.execute("SELECT subgroup_name, weight FROM feature_subgroup")
        subgroup_weights = {r[0]: float(r[1]) for r in cur.fetchall()}

    f_all_matrix = build_f_all_subgroups(norm_matrix, subgroup_scales, subgroup_weights)
    with conn.cursor() as cur:
        for i, kf_id in enumerate(kf_ids):
            cur.execute("UPDATE keyframe SET f_all = %s WHERE keyframe_id = %s", (f_all_matrix[i], kf_id))
    conn.commit()
    print("Buoc 7 xong: da cap nhat cot f_all (158 chieu theo 16 nhom con).")

    with conn.cursor() as cur:
        cur.execute((config.SQL_DIR / "03_index.sql").read_text(encoding="utf-8"))
    conn.commit()
    print("Buoc 8 xong: da tao chi muc HNSW (keyframe_f_all_hnsw).")

    run_db_checks(conn)
    conn.close()


if __name__ == "__main__":
    main()
