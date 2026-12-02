"""
extract_keyframes_jpg.py
Trich nhanh dung 5.010 anh keyframe (320x180 .jpg) tu thu muc video Data/ (hoac data/)
dua theo clips_final.csv va keyframes.csv de phuc vu giao dien Web va explain_query.py.
Bo qua cac anh da ton tai.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from collections import defaultdict
from pathlib import Path
import time

import cv2
import numpy as np

import config
from features import crop_and_resize_16_9


def find_video_file(lop: str, tep: str) -> Path:
    candidates = [
        config.CLEAN_DATA_DIR / lop / tep,
        config.RAW_DATA_DIR / lop / tep,
        config.PROJECT_DIR / "Data" / lop / tep,
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


def imwrite_safe(path: Path, img_bgr: np.ndarray, quality: int = 92) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".jpg", img_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return False
    buf.tofile(str(path))
    return True


def extract_for_clip(args_tuple):
    lop, tep, kf_list = args_tuple
    stem = Path(tep).stem
    out_dir = config.FRAMES_DIR / lop / stem
    needed = [(idx, tsec, out_dir / f"t{idx:02d}.jpg") for idx, tsec in kf_list if not (out_dir / f"t{idx:02d}.jpg").exists()]
    if not needed:
        return len(kf_list), 0, None

    vpath = find_video_file(lop, tep)
    if not vpath.exists():
        return 0, len(needed), str(vpath)

    cap = cv2.VideoCapture(str(vpath))
    if not cap.isOpened():
        return 0, len(needed), str(vpath)

    written = 0
    failed = 0
    try:
        for idx, tsec, out_path in needed:
            cap.set(cv2.CAP_PROP_POS_MSEC, float(tsec) * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                failed += 1
                continue
            norm = crop_and_resize_16_9(frame)
            if imwrite_safe(out_path, norm):
                written += 1
            else:
                failed += 1
    finally:
        cap.release()
    return written, failed, None


def main():
    parser = argparse.ArgumentParser(description="Trich nhanh cac anh keyframe JPG (320x180) tu Data/.")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    kf_map = defaultdict(list)
    with open(config.KEYFRAMES_CSV, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            kf_map[r["tep"].strip()].append((int(r["chi_so"]), float(r["thoi_diem"])))

    tasks = []
    with open(config.CLIPS_FINAL_CSV, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if (r.get("vai_tro") or "").strip().lower() != "csdl":
                continue
            tep = r["tep"].strip()
            lop = r["lop"].strip()
            kfs = sorted(kf_map.get(tep, []))
            if kfs:
                tasks.append((lop, tep, kfs))

    print(f"Bat dau trich anh keyframe cho {len(tasks)} video ({sum(len(x[2]) for x in tasks)} khung, {args.workers} luong)...")
    t0 = time.perf_counter()
    tot_ok = 0
    tot_fail = 0
    missing_videos = []

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for i, (ok_n, fail_n, miss) in enumerate(ex.map(extract_for_clip, tasks), start=1):
            tot_ok += ok_n
            tot_fail += fail_n
            if miss:
                missing_videos.append(miss)
            if i % 200 == 0 or i == len(tasks):
                print(f"  [{i}/{len(tasks)}] da san sang {tot_ok} anh ({time.perf_counter() - t0:.1f}s)")

    print(f"Hoan tat trong {time.perf_counter() - t0:.1f}s: thanh cong/da co={tot_ok}, loi={tot_fail}.")
    if missing_videos:
        print(f"[CANH BAO] Khong tim thay {len(missing_videos)} tep video. Vi du: {missing_videos[:3]}")
        print("Hay kiem tra da dat thu muc Data/ dung vi tri canh btl-csdl-dpt/ (hoac btl-csdl-dpt/data/) chua.")


if __name__ == "__main__":
    main()
