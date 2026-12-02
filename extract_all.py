"""
extract_all.py
Giai doan C - Trich rut 131 gia tri goc cho ca 30 khung ung vien cua moi clip
co vai_tro la 'csdl' hoac 'truy_van' (hoac 'giu'/'chuyen' neu chua co clips_final.csv).

Ho tro 2 che do:
  1. --calibrate : chay thu tren toi da 10 clip/lop (Muc 5.4), kiem tra tinh hop le,
                   tinh he so K = 1 / median(Var(Laplacian)), thong ke 37 bien vo huong.
  2. Mac dinh    : chay toan bo va luu frame_cache.npz (clip_names, frame_indices, features).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

import config
from features import extract_features, extract_features_with_intermediates, extract_spatial_3bands_27


def load_clip_entries(csv_path: Path):
    """Doc danh sach (lop, tep) tu clips_final.csv hoac clips.csv."""
    entries = []
    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        has_vai_tro = "vai_tro" in (reader.fieldnames or [])
        for row in reader:
            if has_vai_tro:
                if (row.get("vai_tro") or "").strip().lower() in ("csdl", "truy_van"):
                    entries.append((row["lop"].strip(), row["tep"].strip()))
            else:
                qd = (row.get("quyet_dinh") or "").strip().lower()
                if qd == "giu":
                    entries.append((row["lop"].strip(), row["tep"].strip()))
                elif qd == "chuyen":
                    new_cls = (row.get("lop_moi") or row["lop"]).strip()
                    entries.append((new_cls, row["tep"].strip()))
    return entries


def validate_matrix(feats: np.ndarray):
    """Kiem tra hop le 131 chieu: khong NaN/Inf, tong 3 luoc do = 1."""
    if not np.all(np.isfinite(feats)):
        raise ValueError("Phat hien gia tri NaN hoac Inf trong ma tran dac trung!")

    hsv_err = np.max(np.abs(np.sum(feats[:, 0:27], axis=1) - 1.0))
    eoh_err = np.max(np.abs(np.sum(feats[:, 57:65], axis=1) - 1.0))
    lbp_err = np.max(np.abs(np.sum(feats[:, 69:128], axis=1) - 1.0))
    print(f"Kiem tra tong luoc do (sai so max): HSV={hsv_err:.2e}, EOH={eoh_err:.2e}, LBP={lbp_err:.2e}")
    if max(hsv_err, eoh_err, lbp_err) > 1e-4:
        print("[CANH BAO] Sai so tong luoc do lon hon 1e-4, can kiem tra lai!")


def resolve_clip_frames_dir(lop: str, tep: str) -> Path:
    stem = Path(tep).stem
    p_cls = config.FRAMES_DIR / lop / stem
    if p_cls.exists():
        return p_cls
    return config.FRAMES_DIR / stem


def run_calibration(entries: list, clips_per_class: int = 10):
    """Chay thu tren toi da 10 clip/lop de hieu chinh K va thong ke 37 bien vo huong (Muc 5.4)."""
    by_class = defaultdict(list)
    for lop, tep in entries:
        by_class[lop].append(tep)

    sample_clips = []
    for lop in sorted(by_class.keys()):
        for tep in by_class[lop][:clips_per_class]:
            sample_clips.append((lop, tep))

    print(f"Chay hieu chinh tren {len(sample_clips)} clip (toi da {clips_per_class} clip/lop)...")
    t0 = time.perf_counter()
    vecs = []
    lap_vars = []

    for idx, (lop, tep) in enumerate(sample_clips, start=1):
        clip_dir = resolve_clip_frames_dir(lop, tep)
        for fpath in sorted(clip_dir.glob("t*.jpg")):
            img = cv2.imread(str(fpath))
            if img is None:
                continue
            v, inter = extract_features_with_intermediates(img)
            vecs.append(v)
            lap_vars.append(inter["lap_var"])
        if idx % 20 == 0 or idx == len(sample_clips):
            print(f"[{idx}/{len(sample_clips)}] Da xu ly {len(vecs)} khung...")

    elapsed = time.perf_counter() - t0
    feats = np.stack(vecs, axis=0)
    validate_matrix(feats)

    med_lap = float(np.median(lap_vars))
    suggested_k = 1.0 / med_lap if med_lap > 0 else config.SMOOTHNESS_K
    print(f"\nThoi gian: {elapsed:.1f}s ({elapsed / len(vecs) * 1000:.2f} ms/khung)")
    print(f"Trung vi Var(Laplacian) = {med_lap:.6f} -> De xuat SMOOTHNESS_K = {suggested_k:.2f}")

    print("\nThong ke 37 dac trung vo huong (min | p01 | p25 | p50 | p75 | p99 | max | zero%):")
    near_const = []
    for dim_idx, name, set_name, is_hist in config.FEATURE_DIMS:
        if is_hist:
            continue
        col = feats[:, dim_idx]
        p01, p25, p50, p75, p99 = np.percentile(col, [1, 25, 50, 75, 99])
        z_pct = float(np.mean(col == 0.0) * 100.0)
        print(
            f"{dim_idx:3d} {name:24s} | {col.min():7.4f} | {p01:7.4f} | {p25:7.4f} | "
            f"{p50:7.4f} | {p75:7.4f} | {p99:7.4f} | {col.max():7.4f} | {z_pct:5.1f}%"
        )
        if (p99 - p01) < config.NORM_MIN_SPREAD:
            near_const.append(name)

    if near_const:
        print("\n[LUU Y] Cac dac trung gan nhu khong doi (p99 - p01 < 0.001):", near_const)


def run_extract_all(entries: list, out_path: Path):
    """Trich 131 gia tri goc cho tat ca 30 khung ung vien va luu vao frame_cache.npz."""
    print(f"Bat dau trich rut 131 dac trung cho {len(entries)} clip (K={config.SMOOTHNESS_K})...")
    t0 = time.perf_counter()

    clip_names = []
    frame_indices = []
    features_list = []

    for idx, (lop, tep) in enumerate(entries, start=1):
        clip_dir = resolve_clip_frames_dir(lop, tep)
        frame_files = sorted(clip_dir.glob("t*.jpg"))
        for fpath in frame_files:
            img = cv2.imread(str(fpath))
            if img is None:
                continue
            f_idx = int(fpath.stem[1:])
            vec = extract_features(img)
            clip_names.append(tep)
            frame_indices.append(f_idx)
            features_list.append(vec)

        if idx % 25 == 0 or idx == len(entries):
            elapsed = time.perf_counter() - t0
            print(f"[{idx}/{len(entries)}] Tong {len(features_list)} khung ({elapsed:.1f}s)")

    if not features_list:
        raise RuntimeError("Khong trich duoc khung hinh nao! Kiem tra lai thu muc frames/.")

    feats = np.stack(features_list, axis=0).astype(np.float32)
    validate_matrix(feats)

    np.savez_compressed(
        out_path,
        clip_names=np.array(clip_names, dtype=object),
        frame_indices=np.array(frame_indices, dtype=np.int16),
        features=feats,
    )
    elapsed = time.perf_counter() - t0
    print(
        f"Hoan tat! Da luu {feats.shape[0]} khung x {feats.shape[1]} chieu vao {out_path} "
        f"({elapsed:.1f}s, TB {elapsed / feats.shape[0] * 1000:.2f} ms/khung)."
    )


def run_append_spatial(entries: list, cache_path: Path, workers: int = 8):
    """Bo sung nhanh 27 chieu mau 3 dai ngang vao frame_cache.npz hien co (131 -> 158)."""
    data = np.load(cache_path, allow_pickle=True)
    clip_names = data["clip_names"]
    frame_indices = data["frame_indices"]
    feats = data["features"]
    if feats.shape[1] == 158:
        print(f"{cache_path} da co du 158 chieu, khong can bo sung.")
        return
    if feats.shape[1] != 131:
        raise ValueError(f"So chieu hien tai {feats.shape[1]} khong phai 131!")

    tep_to_lop = {tep: lop for lop, tep in entries}
    n = len(clip_names)
    print(f"Bo sung 27 chieu mau 3 dai cho {n} khung trong {cache_path} ({workers} luong)...")
    t0 = time.perf_counter()

    def _work(i: int):
        tep = str(clip_names[i])
        f_idx = int(frame_indices[i])
        lop = tep_to_lop.get(tep, "")
        cdir = resolve_clip_frames_dir(lop, tep)
        fp = cdir / f"t{f_idx:02d}.jpg"
        buf = np.fromfile(str(fp), dtype=np.uint8)
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(f"Khong doc duoc {fp}")
        return extract_spatial_3bands_27(img)

    spatial_list = [None] * n
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, res in enumerate(ex.map(_work, range(n), chunksize=64)):
            spatial_list[i] = res
            if (i + 1) % 5000 == 0 or (i + 1) == n:
                print(f"  [{i + 1}/{n}] ({time.perf_counter() - t0:.1f}s)")

    sp_mat = np.stack(spatial_list, axis=0).astype(np.float32)
    feats_158 = np.hstack([feats.astype(np.float32), sp_mat])
    validate_matrix(feats_158)

    np.savez_compressed(
        cache_path,
        clip_names=clip_names,
        frame_indices=frame_indices,
        features=feats_158,
    )
    print(f"Hoan tat nang cap {cache_path} -> {feats_158.shape} trong {time.perf_counter() - t0:.1f}s!")


def main():
    parser = argparse.ArgumentParser(description="Trich rut 158 dac trung cho toan bo khung ung vien.")
    parser.add_argument("--clips-csv", type=Path, default=None)
    parser.add_argument("--calibrate", action="store_true", help="Chay thu 10 clip/lop de hieu chinh K")
    parser.add_argument("--append-spatial", action="store_true", help="Bo sung nhanh 27 chieu mau 3 dai vao cache 131 hien co")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--clips-per-class", type=int, default=10)
    parser.add_argument("--out", type=Path, default=config.FRAME_CACHE_NPZ)
    args = parser.parse_args()

    csv_path = args.clips_csv
    if csv_path is None:
        if config.CLIPS_FINAL_CSV.exists():
            csv_path = config.CLIPS_FINAL_CSV
        elif config.CLIPS_CLEAN_CSV.exists():
            csv_path = config.CLIPS_CLEAN_CSV
        else:
            csv_path = config.CLIPS_CSV
    if not csv_path.exists():
        raise FileNotFoundError(f"Khong tim thay tep danh sach clip: {csv_path}")

    entries = load_clip_entries(csv_path)
    if args.append_spatial:
        run_append_spatial(entries, cache_path=args.out, workers=args.workers)
    elif args.calibrate:
        run_calibration(entries, clips_per_class=args.clips_per_class)
    else:
        run_extract_all(entries, out_path=args.out)


if __name__ == "__main__":
    main()
