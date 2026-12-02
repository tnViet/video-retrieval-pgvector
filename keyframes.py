"""
keyframes.py
Giai doan C - Chon 1 den 5 khung hinh dai dien cho moi clip tu 30 khung ung vien
da trich trong frames/<clip>/t00.jpg..t29.jpg (Muc 1.4.3 & 5.2).

Dau ra: keyframes.csv (cot: tep, chi_so, thoi_diem)
"""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

import config


def hsv_hist_27_uniform(frame_bgr: np.ndarray) -> np.ndarray:
    """Luoc do HSV 27 o chia deu 3x3x3, tong bang 1 (Muc 1.4.2)."""
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    h_bin = np.clip(hsv[:, :, 0] // 60, 0, 2).astype(np.int32)
    s_bin = np.clip(hsv[:, :, 1] // 85, 0, 2).astype(np.int32)
    v_bin = np.clip(hsv[:, :, 2] // 85, 0, 2).astype(np.int32)
    idx = h_bin * 9 + s_bin * 3 + v_bin
    hist = np.bincount(idx.ravel(), minlength=27).astype(np.float32)
    return hist / float(frame_bgr.shape[0] * frame_bgr.shape[1])


def hist_diff(h1: np.ndarray, h2: np.ndarray) -> float:
    """Do sai khac giao thoa luoc do: 1 - sum(min(h1, h2))."""
    return float(1.0 - np.sum(np.minimum(h1, h2)))


def select_keyframes_for_clip(clip_frames_dir: Path, tau: float = None, max_kf: int = None):
    """
    Chon danh sach (chi_so, thoi_diem, duong_dan) tu cac anh t00.jpg..t29.jpg.
    Khung dau luon duoc chon lam moc M; khung t duoc chon khi d(Ft, M) >= tau
    va chua du max_kf khung.
    """
    tau = config.TAU if tau is None else tau
    max_kf = config.MAX_KF if max_kf is None else max_kf

    frame_files = sorted(clip_frames_dir.glob("t*.jpg"))
    if not frame_files:
        return [], []

    hists = []
    indices = []
    for fpath in frame_files:
        img = cv2.imread(str(fpath))
        if img is None:
            continue
        idx = int(fpath.stem[1:])
        indices.append(idx)
        hists.append(hsv_hist_27_uniform(img))

    if not hists:
        return [], []

    selected = [(indices[0], config.SAMPLE_START_SEC + indices[0] * config.SAMPLE_STEP_SEC)]
    anchor = hists[0]
    trace = [(indices[0], 0.0, True)]

    for pos in range(1, len(hists)):
        d = hist_diff(hists[pos], anchor)
        chosen = False
        if d >= tau and len(selected) < max_kf:
            selected.append((indices[pos], config.SAMPLE_START_SEC + indices[pos] * config.SAMPLE_STEP_SEC))
            anchor = hists[pos]
            chosen = True
        trace.append((indices[pos], d, chosen))

    return selected, trace


def load_target_clips(clips_csv_path: Path):
    """
    Doc danh sach (lop, tep) can xu ly:
    - Neu co clips_final.csv: lay vai_tro in ('csdl', 'truy_van').
    - Neu co clips_clean.csv hoac clips.csv: lay cac dong quyet_dinh == 'giu' hoac 'chuyen'.
    """
    clips = []
    with open(clips_csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        has_vai_tro = "vai_tro" in (reader.fieldnames or [])
        for row in reader:
            if has_vai_tro:
                if (row.get("vai_tro") or "").strip().lower() in ("csdl", "truy_van"):
                    clips.append((row["lop"].strip(), row["tep"].strip()))
            else:
                qd = (row.get("quyet_dinh") or "").strip().lower()
                if qd == "giu":
                    clips.append((row["lop"].strip(), row["tep"].strip()))
                elif qd == "chuyen":
                    clips.append(((row.get("lop_moi") or row["lop"]).strip(), row["tep"].strip()))
    return clips


def resolve_clip_frames_dir(lop: str, tep: str) -> Path:
    """Tim thu muc frame theo cau truc moi frames/<Lop>/<stem>/ (co fallback frames/<stem>/)."""
    stem = Path(tep).stem
    p_cls = config.FRAMES_DIR / lop / stem
    if p_cls.exists():
        return p_cls
    return config.FRAMES_DIR / stem


def main():
    parser = argparse.ArgumentParser(description="Chon 1..5 khung hinh dai dien cho moi clip.")
    parser.add_argument("--clips-csv", type=Path, default=None, help="Duong dan clips_final.csv hoac clips_clean.csv")
    parser.add_argument("--tau", type=float, default=config.TAU)
    parser.add_argument("--max-kf", type=int, default=config.MAX_KF)
    parser.add_argument("--out", type=Path, default=config.KEYFRAMES_CSV)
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

    clip_items = load_target_clips(csv_path)
    print(f"Chon keyframe cho {len(clip_items)} clip tu {csv_path.name} (TAU={args.tau}, MAX_KF={args.max_kf})...")

    out_rows = []
    dist_counts = {k: 0 for k in range(1, args.max_kf + 1)}
    missing = 0

    for lop, tep in clip_items:
        clip_dir = resolve_clip_frames_dir(lop, tep)
        selected, _ = select_keyframes_for_clip(clip_dir, tau=args.tau, max_kf=args.max_kf)
        if not selected:
            missing += 1
            continue
        dist_counts[len(selected)] = dist_counts.get(len(selected), 0) + 1
        for chi_so, thoi_diem in selected:
            out_rows.append({
                "tep": tep,
                "chi_so": chi_so,
                "thoi_diem": round(thoi_diem, 2),
            })

    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["tep", "chi_so", "thoi_diem"])
        writer.writeheader()
        writer.writerows(out_rows)

    print(f"Da ghi {len(out_rows)} dong vao {args.out} (thieu frames: {missing})")
    print("Phan bo so khung dai dien moi clip:", dist_counts)


if __name__ == "__main__":
    main()
