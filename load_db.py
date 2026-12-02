"""
load_db.py
Giai doan D - Tao luoc do PostgreSQL + pgvector (9 bang, 158 chieu, 5 bo, 16 nhom con)
va nap du lieu goc:
  1. Tao CSDL (neu chua co), chay sql/01_schema.sql va sql/02_functions.sql.
  2. Nap 17 lop (scene_class), nguon video (source_video), 5 bo (feature_set),
     16 nhom con (feature_subgroup), 158 chieu (feature_dim).
  3. Nap bang video va keyframe (cot f_raw) tu clips_final.csv, keyframes.csv, frame_cache.npz.
  4. Nap bang query_image (neu da co queries.csv).
"""
import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from pgvector.psycopg2 import register_vector

import config
from features import extract_features


def imread_safe(path: Path):
    buf = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def ensure_database_exists():
    """Tao database config.DB_NAME neu chua ton tai."""
    conn = psycopg2.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        dbname="postgres",
        user=config.DB_USER,
        password=config.DB_PASSWORD,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (config.DB_NAME,))
        if cur.fetchone() is None:
            cur.execute(f'CREATE DATABASE "{config.DB_NAME}"')
            print(f"Da tao database moi: {config.DB_NAME}")
    conn.close()


def parse_youtube_id(url: str) -> str:
    m = re.search(r"[?&]v=([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else ""


def load_sources_map() -> dict:
    """Doc ma nguon va URL tu Data/sources.csv."""
    sources = {}
    if config.SOURCES_CSV.exists():
        with open(config.SOURCES_CSV, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                url = (row.get("url") or "").strip()
                sid = parse_youtube_id(url)
                if sid and sid not in sources:
                    sources[sid] = url
    return sources


def load_frame_cache(npz_path: Path) -> dict:
    """Doc frame_cache.npz thanh dict {(tep, chi_so): vec_158}."""
    data = np.load(npz_path, allow_pickle=True)
    clip_names = data["clip_names"]
    frame_indices = data["frame_indices"]
    features = data["features"]
    if features.shape[1] != config.N_DIMS:
        raise ValueError(
            f"frame_cache.npz co {features.shape[1]} chieu, can {config.N_DIMS} chieu. "
            f"Hay chay: python extract_all.py --append-spatial"
        )
    cache = {}
    for tep, f_idx, vec in zip(clip_names, frame_indices, features):
        cache[(str(tep), int(f_idx))] = vec.astype(np.float32)
    return cache


def load_keyframes_map(kf_csv_path: Path) -> dict:
    """Doc keyframes.csv thanh dict {tep: [(chi_so, thoi_diem), ...]}."""
    kf_map = defaultdict(list)
    with open(kf_csv_path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            kf_map[row["tep"].strip()].append((int(row["chi_so"]), float(row["thoi_diem"])))
    for tep in kf_map:
        kf_map[tep].sort(key=lambda x: x[0])
    return kf_map


def resolve_video_path(lop: str, tep: str) -> str:
    """Tim duong dan file video trong data/<Lop>/ hoac Data/<Lop>/."""
    p_clean = config.CLEAN_DATA_DIR / lop / tep
    if p_clean.exists():
        return str(p_clean)
    p_raw = config.RAW_DATA_DIR / lop / tep
    if p_raw.exists():
        return str(p_raw)
    return str(p_clean)


def main():
    parser = argparse.ArgumentParser(description="Nap du lieu goc (158 chieu) vao PostgreSQL + pgvector.")
    parser.add_argument("--clips-csv", type=Path, default=None)
    parser.add_argument("--keyframes-csv", type=Path, default=config.KEYFRAMES_CSV)
    parser.add_argument("--cache", type=Path, default=config.FRAME_CACHE_NPZ)
    parser.add_argument("--queries-csv", type=Path, default=config.QUERIES_CSV)
    parser.add_argument("--reset", action="store_true", help="Tao lai toan bo luoc do va xoa du lieu cu truoc khi nap")
    args = parser.parse_args()

    clips_csv = args.clips_csv
    if clips_csv is None:
        if config.CLIPS_FINAL_CSV.exists():
            clips_csv = config.CLIPS_FINAL_CSV
        elif config.CLIPS_CLEAN_CSV.exists():
            clips_csv = config.CLIPS_CLEAN_CSV
        else:
            clips_csv = config.CLIPS_CSV
    if not clips_csv.exists():
        raise FileNotFoundError(f"Khong tim thay {clips_csv}")
    if not args.keyframes_csv.exists():
        raise FileNotFoundError(f"Khong tim thay {args.keyframes_csv}. Hay chay keyframes.py truoc.")
    if not args.cache.exists():
        raise FileNotFoundError(f"Khong tim thay {args.cache}. Hay chay extract_all.py truoc.")

    ensure_database_exists()
    conn = psycopg2.connect(config.DB_DSN)

    with conn.cursor() as cur:
        if args.reset:
            cur.execute(
                "DROP TABLE IF EXISTS query_result, query_image, keyframe, feature_dim, "
                "feature_subgroup, feature_set, video, source_video, scene_class CASCADE"
            )
            print("Da xoa luoc do cu de tao lai sach (158 chieu, 9 bang).")
        cur.execute((config.SQL_DIR / "01_schema.sql").read_text(encoding="utf-8"))
        cur.execute((config.SQL_DIR / "02_functions.sql").read_text(encoding="utf-8"))
        cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ext_ver = cur.fetchone()[0]
        print(f"pgvector version: {ext_ver}")
    conn.commit()

    register_vector(conn)

    # 1. Nap scene_class, feature_set, feature_subgroup, feature_dim
    class_name_to_id = {}
    with conn.cursor() as cur:
        for cid, name, name_vi, grp in config.SCENE_CLASSES:
            class_name_to_id[name] = cid
            cur.execute(
                """
                INSERT INTO scene_class (class_id, name, name_vi, group_name)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (class_id) DO UPDATE
                SET name = EXCLUDED.name, name_vi = EXCLUDED.name_vi, group_name = EXCLUDED.group_name
                """,
                (cid, name, name_vi, grp),
            )

        for set_name, first_dim, n_dims in config.FEATURE_SETS:
            cur.execute(
                """
                INSERT INTO feature_set (set_name, first_dim, n_dims, weight)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (set_name) DO UPDATE
                SET first_dim = EXCLUDED.first_dim, n_dims = EXCLUDED.n_dims, weight = EXCLUDED.weight
                """,
                (set_name, first_dim, n_dims, config.DEFAULT_WEIGHTS[set_name]),
            )

        for gname, sname, first_dim, n_dims in config.FEATURE_SUBGROUPS:
            cur.execute(
                """
                INSERT INTO feature_subgroup (subgroup_name, set_name, first_dim, n_dims, weight)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (subgroup_name) DO UPDATE
                SET set_name = EXCLUDED.set_name, first_dim = EXCLUDED.first_dim,
                    n_dims = EXCLUDED.n_dims, weight = EXCLUDED.weight
                """,
                (gname, sname, first_dim, n_dims, config.SUBGROUP_WEIGHTS[gname]),
            )

        for dim_idx, name, set_name, is_hist in config.FEATURE_DIMS:
            cur.execute(
                """
                INSERT INTO feature_dim (dim_index, name, set_name, is_hist)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (dim_index) DO UPDATE
                SET name = EXCLUDED.name, set_name = EXCLUDED.set_name, is_hist = EXCLUDED.is_hist
                """,
                (dim_idx, name, set_name, is_hist),
            )
    conn.commit()
    print(
        f"Da nap {len(config.SCENE_CLASSES)} scene_class, {len(config.FEATURE_SETS)} feature_set, "
        f"{len(config.FEATURE_SUBGROUPS)} feature_subgroup, {len(config.FEATURE_DIMS)} feature_dim."
    )

    # 2. Doc danh sach clip va nguon video
    sources_map = load_sources_map()
    csdl_rows = []
    with open(clips_csv, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        has_vai_tro = "vai_tro" in (reader.fieldnames or [])
        for row in reader:
            if has_vai_tro:
                if (row.get("vai_tro") or "").strip().lower() != "csdl":
                    continue
                lop = row["lop"].strip()
            else:
                qd = (row.get("quyet_dinh") or "").strip().lower()
                if qd == "giu":
                    lop = row["lop"].strip()
                elif qd == "chuyen":
                    lop = (row.get("lop_moi") or row["lop"]).strip()
                else:
                    continue
            sid = (row.get("nguon_id") or "").strip() or "unknown_src"
            if sid not in sources_map:
                sources_map[sid] = f"https://www.youtube.com/watch?v={sid}"
            row["_lop_final"] = lop
            row["_sid_final"] = sid
            csdl_rows.append(row)

    with conn.cursor() as cur:
        for sid, url in sources_map.items():
            cur.execute(
                """
                INSERT INTO source_video (source_id, url)
                VALUES (%s, %s)
                ON CONFLICT (source_id) DO UPDATE SET url = EXCLUDED.url
                """,
                (sid, url),
            )
    conn.commit()
    print(f"Da nap {len(sources_map)} source_video.")

    # 3. Nap video va keyframe (f_raw 158 chieu)
    print("Dang doc frame_cache.npz va keyframes.csv...")
    frame_cache = load_frame_cache(args.cache)
    kf_map = load_keyframes_map(args.keyframes_csv)

    n_videos = 0
    n_keyframes = 0
    with conn.cursor() as cur:
        for row in csdl_rows:
            lop = row["_lop_final"]
            if lop not in class_name_to_id:
                print(f"[BO QUA] Lop khong hop le: {lop} ({row['tep']})")
                continue
            tep = row["tep"].strip()
            kfs = kf_map.get(tep, [])
            if not kfs:
                print(f"[BO QUA] Khong co keyframe cho {tep}")
                continue

            clip_no = int(row["so_thu_tu"]) if (row.get("so_thu_tu") or "").strip().isdigit() else 0
            file_path = resolve_video_path(lop, tep)

            cur.execute(
                """
                INSERT INTO video (class_id, source_id, clip_no, file_path, duration, width, height, fps, n_keyframes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (file_path) DO UPDATE
                SET class_id = EXCLUDED.class_id,
                    source_id = EXCLUDED.source_id,
                    clip_no = EXCLUDED.clip_no,
                    duration = EXCLUDED.duration,
                    width = EXCLUDED.width,
                    height = EXCLUDED.height,
                    fps = EXCLUDED.fps,
                    n_keyframes = EXCLUDED.n_keyframes
                RETURNING video_id
                """,
                (
                    class_name_to_id[lop],
                    row["_sid_final"],
                    clip_no,
                    file_path,
                    float(row.get("thoi_luong") or 0.0),
                    int(float(row.get("rong") or 0)),
                    int(float(row.get("cao") or 0)),
                    float(row.get("fps") or 0.0),
                    len(kfs),
                ),
            )
            video_id = cur.fetchone()[0]
            cur.execute("DELETE FROM keyframe WHERE video_id = %s", (video_id,))

            clip_stem = Path(tep).stem
            clip_fdir = config.FRAMES_DIR / lop / clip_stem
            if not clip_fdir.exists():
                clip_fdir = config.FRAMES_DIR / clip_stem
            inserted_kf = 0
            for chi_so, thoi_diem in kfs:
                vec = frame_cache.get((tep, chi_so))
                if vec is None:
                    continue
                img_path = str(clip_fdir / f"t{chi_so:02d}.jpg")
                cur.execute(
                    """
                    INSERT INTO keyframe (video_id, time_sec, image_path, f_raw)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (video_id, thoi_diem, img_path, vec),
                )
                inserted_kf += 1

            if inserted_kf != len(kfs):
                cur.execute("UPDATE video SET n_keyframes = %s WHERE video_id = %s", (inserted_kf, video_id))

            n_videos += 1
            n_keyframes += inserted_kf

    conn.commit()
    print(f"Da nap {n_videos} video va {n_keyframes} keyframe vao CSDL.")

    # 4. Nap query_image neu da co queries.csv
    if args.queries_csv.exists():
        n_q = 0
        with open(args.queries_csv, encoding="utf-8-sig") as f, conn.cursor() as cur:
            for row in csv.DictReader(f):
                lop = row["lop"].strip()
                qset = row["tap"].strip().upper()
                qpath = Path(row["tep"].strip())
                if not qpath.is_absolute():
                    qpath = config.PROJECT_DIR / qpath
                sid = (row.get("nguon_id") or "").strip() or None
                if sid and sid not in sources_map:
                    cur.execute(
                        "INSERT INTO source_video (source_id, url) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (sid, f"https://www.youtube.com/watch?v={sid}"),
                    )
                    sources_map[sid] = ""

                img = imread_safe(qpath)
                if img is None:
                    print(f"[BO QUA] Khong doc duoc anh truy van: {qpath}")
                    continue
                f_raw = extract_features(img)
                cur.execute(
                    """
                    INSERT INTO query_image (class_id, query_set, source_id, file_path, f_raw)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (file_path) DO UPDATE
                    SET class_id = EXCLUDED.class_id,
                        query_set = EXCLUDED.query_set,
                        source_id = EXCLUDED.source_id,
                        f_raw = EXCLUDED.f_raw
                    """,
                    (class_name_to_id[lop], qset, sid, str(qpath), f_raw),
                )
                n_q += 1
        conn.commit()
        print(f"Da nap {n_q} anh truy van vao bang query_image.")
    else:
        print(f"(Chua co {args.queries_csv}, bo qua nap query_image.)")

    conn.close()
    print("Hoan tat load_db.py! Tiep theo hay chay build_index.py.")


if __name__ == "__main__":
    main()
