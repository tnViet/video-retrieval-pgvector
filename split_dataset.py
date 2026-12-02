"""
split_dataset.py
Buoc 1 - Tach Tap A (giu lai 3 clip/lop = 51 clip) tu clips_clean.csv, tao:
  - clips_final.csv (them cot vai_tro: 'csdl', 'truy_van', hoac 'khong_dung')
  - queries/giu_lai/<Lop>/<clip_stem>_t15.jpg (51 anh Tap A, lay khung giay 15.5)
  - queries/ngoai/<Lop>/ (17 thu muc rong san sang de bo 51 anh ngoai Tap B)
  - queries.csv (cot: tep, lop, tap, nguon_id, url)

Chay lai voi --scan-external sau khi da tai 51 anh ngoai vao queries/ngoai/<Lop>/
de tu dong bo sung Tap B vao queries.csv ma khong thay doi Tap A.
"""
import argparse
import csv
import re
import shutil
from collections import defaultdict
from pathlib import Path

import config

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def parse_youtube_id(url: str) -> str:
    m = re.search(r"[?&]v=([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else ""


def load_sources_map() -> dict:
    sources = {}
    if config.SOURCES_CSV.exists():
        with open(config.SOURCES_CSV, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                url = (row.get("url") or "").strip()
                sid = parse_youtube_id(url)
                if sid and sid not in sources:
                    sources[sid] = url
    return sources


def clip_sort_key(row: dict):
    stt = (row.get("so_thu_tu") or "").strip()
    return (int(stt) if stt.isdigit() else 0, row["tep"].strip())


def pick_evenly_spaced(items: list, k: int) -> list:
    """Chon k phan tu cach deu nhau trong danh sach da sap xep (tranh sat 2 dau)."""
    n = len(items)
    if k <= 0 or n == 0:
        return []
    if k >= n:
        return list(items)
    chosen_idx = []
    used = set()
    for i in range(k):
        pos = round((i + 1) * (n + 1) / (k + 1)) - 1
        pos = max(0, min(n - 1, pos))
        while pos in used and pos + 1 < n:
            pos += 1
        while pos in used and pos - 1 >= 0:
            pos -= 1
        used.add(pos)
        chosen_idx.append(pos)
    return [items[idx] for idx in sorted(chosen_idx)]


def allocate_quotas(src_sizes: dict, total_quota: int) -> dict:
    """Chia deu han muc total_quota cho cac nguon (uu tien nguon dong hon khi chia du)."""
    srcs = sorted(src_sizes.keys(), key=lambda s: (-src_sizes[s], s))
    quotas = {s: 0 for s in srcs}
    remaining = min(total_quota, sum(src_sizes.values()))

    while remaining > 0:
        progressed = False
        for s in srcs:
            if remaining <= 0:
                break
            if quotas[s] < src_sizes[s]:
                quotas[s] += 1
                remaining -= 1
                progressed = True
        if not progressed:
            break
    return quotas


def select_holdout_clips(class_rows: list, n_holdout: int) -> set:
    """
    Chon n_holdout clip (mac dinh 3) cho Tap A:
    - Uu tien khac nguon (3 nguon -> 1/nguon; 2 nguon -> 2 tu nguon lon + 1 tu nguon nho).
    - Trong moi nguon, sap theo so_thu_tu va chon cach deu.
    """
    by_src = defaultdict(list)
    for r in class_rows:
        by_src[r["nguon_id"].strip()].append(r)
    for sid in by_src:
        by_src[sid].sort(key=clip_sort_key)

    src_sizes = {sid: len(lst) for sid, lst in by_src.items()}
    quotas = allocate_quotas(src_sizes, n_holdout)

    chosen = set()
    for sid, q in quotas.items():
        for r in pick_evenly_spaced(by_src[sid], q):
            chosen.add(r["tep"].strip())
    return chosen


def select_csdl_clips(remaining_rows: list, max_per_class: int) -> set:
    """
    Chon clip cho vai_tro='csdl' tu phan con lai:
    - max_per_class <= 0: lay toan bo.
    - max_per_class > 0 : chia deu theo nguon, chon cach deu theo so_thu_tu.
    """
    if max_per_class <= 0 or len(remaining_rows) <= max_per_class:
        return {r["tep"].strip() for r in remaining_rows}

    by_src = defaultdict(list)
    for r in remaining_rows:
        by_src[r["nguon_id"].strip()].append(r)
    for sid in by_src:
        by_src[sid].sort(key=clip_sort_key)

    src_sizes = {sid: len(lst) for sid, lst in by_src.items()}
    quotas = allocate_quotas(src_sizes, max_per_class)

    chosen = set()
    for sid, q in quotas.items():
        for r in pick_evenly_spaced(by_src[sid], q):
            chosen.add(r["tep"].strip())
    return chosen


def scan_external_queries(existing_urls: dict) -> list:
    """Quet thu muc queries/ngoai/<Lop>/ de lay danh sach anh Tap B."""
    ngoai_root = config.QUERIES_DIR / "ngoai"
    rows = []
    for _, cls_name, _, _ in config.SCENE_CLASSES:
        cls_dir = ngoai_root / cls_name
        cls_dir.mkdir(parents=True, exist_ok=True)
        for p in sorted(cls_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
                rel = p.relative_to(config.PROJECT_DIR).as_posix()
                rows.append({
                    "tep": rel,
                    "lop": cls_name,
                    "tap": "B",
                    "nguon_id": "",
                    "url": existing_urls.get(rel, ""),
                })
    return rows


def load_existing_query_urls(queries_csv: Path) -> dict:
    urls = {}
    if queries_csv.exists():
        with open(queries_csv, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                tep = (row.get("tep") or "").strip()
                url = (row.get("url") or "").strip()
                if tep and url:
                    urls[tep] = url
    return urls


def main():
    parser = argparse.ArgumentParser(description="Tach Tap A (giu lai) va tao clips_final.csv + queries.csv.")
    parser.add_argument("--clips-clean", type=Path, default=config.CLIPS_CLEAN_CSV)
    parser.add_argument("--out-clips", type=Path, default=config.CLIPS_FINAL_CSV)
    parser.add_argument("--out-queries", type=Path, default=config.QUERIES_CSV)
    parser.add_argument("--holdout-per-class", type=int, default=3, help="So clip giu lai moi lop cho Tap A (mac dinh 3)")
    parser.add_argument("--max-per-class", type=int, default=0, help="Tran so clip csdl/lop (0 = giu toan bo phan con lai)")
    parser.add_argument("--frame-index", type=int, default=15, help="Chi so khung hinh lay cho Tap A (15 -> giay 15.5)")
    parser.add_argument(
        "--scan-external",
        action="store_true",
        help="Chi quet lai queries/ngoai/ va cap nhat Tap B vao queries.csv (giu nguyen Tap A va clips_final.csv)",
    )
    args = parser.parse_args()

    existing_urls = load_existing_query_urls(args.out_queries)

    if args.scan_external:
        if not args.out_queries.exists():
            raise FileNotFoundError(f"Chua co {args.out_queries}. Hay chay split_dataset.py khong co --scan-external truoc.")
        set_a_rows = []
        with open(args.out_queries, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                if (row.get("tap") or "").strip().upper() == "A":
                    set_a_rows.append(row)
        set_b_rows = scan_external_queries(existing_urls)
        all_q = set_a_rows + set_b_rows
        with open(args.out_queries, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=["tep", "lop", "tap", "nguon_id", "url"])
            writer.writeheader()
            writer.writerows(all_q)
        print(f"Da cap nhat {args.out_queries}: Tap A = {len(set_a_rows)} anh, Tap B = {len(set_b_rows)} anh.")
        return

    if not args.clips_clean.exists():
        raise FileNotFoundError(f"Khong tim thay {args.clips_clean}")

    sources_map = load_sources_map()
    with open(args.clips_clean, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    if "vai_tro" not in fieldnames:
        fieldnames.append("vai_tro")

    by_class = defaultdict(list)
    for r in rows:
        by_class[r["lop"].strip()].append(r)

    giu_lai_root = config.QUERIES_DIR / "giu_lai"
    if giu_lai_root.exists():
        shutil.rmtree(giu_lai_root)
    giu_lai_root.mkdir(parents=True, exist_ok=True)

    holdout_all = set()
    csdl_all = set()
    summary = []

    for _, cls_name, _, _ in config.SCENE_CLASSES:
        cls_rows = by_class.get(cls_name, [])
        holdout_set = select_holdout_clips(cls_rows, args.holdout_per_class)
        rem_rows = [r for r in cls_rows if r["tep"].strip() not in holdout_set]
        csdl_set = select_csdl_clips(rem_rows, args.max_per_class)

        holdout_all.update(holdout_set)
        csdl_all.update(csdl_set)

        holdout_srcs = sorted({r["nguon_id"].strip() for r in cls_rows if r["tep"].strip() in holdout_set})
        csdl_srcs = sorted({r["nguon_id"].strip() for r in cls_rows if r["tep"].strip() in csdl_set})
        summary.append((cls_name, len(cls_rows), len(csdl_set), len(holdout_set), len(cls_rows) - len(csdl_set) - len(holdout_set), len(holdout_srcs), len(csdl_srcs)))

    set_a_rows = []
    for r in rows:
        tep = r["tep"].strip()
        lop = r["lop"].strip()
        sid = r["nguon_id"].strip()
        if tep in holdout_all:
            r["vai_tro"] = "truy_van"
            clip_stem = Path(tep).stem
            src_frame = config.FRAMES_DIR / lop / clip_stem / f"t{args.frame_index:02d}.jpg"
            if not src_frame.exists():
                raise FileNotFoundError(f"Khong tim thay khung hinh Tap A: {src_frame}")
            dst_dir = giu_lai_root / lop
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst_frame = dst_dir / f"{clip_stem}_t{args.frame_index:02d}.jpg"
            shutil.copy2(src_frame, dst_frame)
            rel_path = dst_frame.relative_to(config.PROJECT_DIR).as_posix()
            url = sources_map.get(sid, f"https://www.youtube.com/watch?v={sid}")
            set_a_rows.append({
                "tep": rel_path,
                "lop": lop,
                "tap": "A",
                "nguon_id": sid,
                "url": url,
            })
        elif tep in csdl_all:
            r["vai_tro"] = "csdl"
        else:
            r["vai_tro"] = "khong_dung"

    with open(args.out_clips, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    set_b_rows = scan_external_queries(existing_urls)
    all_queries = set_a_rows + set_b_rows
    with open(args.out_queries, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["tep", "lop", "tap", "nguon_id", "url"])
        writer.writeheader()
        writer.writerows(all_queries)

    print(f"\nDa ghi {args.out_clips} ({len(rows)} dong) va {args.out_queries} (Tap A={len(set_a_rows)}, Tap B={len(set_b_rows)}).")
    print(f"\n{'Lop':<16} {'Tong':>5} {'CSDL':>5} {'TapA':>5} {'Bo':>4} {'SrcA':>5} {'SrcCSDL':>8}")
    print("-" * 55)
    tot_all = tot_csdl = tot_a = tot_drop = 0
    for cls_name, n_tot, n_csdl, n_a, n_drop, sa, sc in summary:
        tot_all += n_tot
        tot_csdl += n_csdl
        tot_a += n_a
        tot_drop += n_drop
        print(f"{cls_name:<16} {n_tot:>5} {n_csdl:>5} {n_a:>5} {n_drop:>4} {sa:>5} {sc:>8}")
    print("-" * 55)
    print(f"{'TONG':<16} {tot_all:>5} {tot_csdl:>5} {tot_a:>5} {tot_drop:>4}")


if __name__ == "__main__":
    main()
