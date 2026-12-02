"""
explain_query.py
Giai doan E - Sinh tron bo bieu do minh hoa dac trung phong cach Bao cao 1 (17 hinh:
2_1..2_7) va cac bang/luoi truy van (B1..B4, H8, H9) cho 1 anh truy van bat ky
vao thu muc report/figures/<ten_anh>/.
"""
import argparse
import csv
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psycopg2
from pgvector.psycopg2 import register_vector

import config
from features import extract_features_with_intermediates
from search import search_by_image, search_top_keyframes_detail
from visualize_features import FIGURE_SPECS, bgr_to_rgb, imread_safe


def save_b1_b2(f_raw: np.ndarray, q_norm: np.ndarray, params: dict, out_dir: Path):
    """B1: 64 gia tri vo huong truoc/sau chuan hoa; B2: Thang & trong so 5 bo + 16 nhom con."""
    with open(out_dir / "B1_chuan_hoa_64.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["chi_so", "ten_dac_trung", "gia_tri_goc", "p01", "p99", "sau_chuan_hoa"])
        for i in range(config.N_DIMS):
            if params["is_hist"][i]:
                continue
            w.writerow([
                i,
                params["dim_names"][i],
                round(float(f_raw[i]), 6),
                round(float(params["p01"][i]), 6),
                round(float(params["p99"][i]), 6),
                round(float(q_norm[i]), 6),
            ])

    with open(out_dir / "B2_nam_bo.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["bo", "so_chieu", "thang_s", "trong_so_w", "he_so_w_chia_s"])
        for sname, _, ndims in config.FEATURE_SETS:
            s_val = params["scales"][sname]
            w_val = params["weights"][sname]
            w.writerow([sname, ndims, round(s_val, 6), round(w_val, 4), round(w_val / s_val, 6)])

    with open(out_dir / "B2b_16_nhom_con.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["nhom_con", "bo", "tu_chieu", "so_chieu", "thang_sg", "trong_so_wg", "he_so_wg_chia_sg"])
        for gname, sname, fdim, ndim in config.FEATURE_SUBGROUPS:
            sg = params["subgroup_scales"][gname]
            wg = params["subgroup_weights"][gname]
            w.writerow([gname, sname, fdim, ndim, round(sg, 6), round(wg, 4), round(wg / sg, 6)])


def save_b3_h8(frame_norm: np.ndarray, top10_kf: list, out_dir: Path):
    """B3 & H8: 10 khung hinh gan nhat kem khoang cach 5 bo."""
    with open(out_dir / "B3_top10_khung.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([
            "hang", "keyframe_id", "video_id", "lop", "video", "thoi_diem",
            "d_mau_chia_s", "d_sang_chia_s", "d_bo_cuc_chia_s", "d_be_mat_chia_s",
            "d_3dai_chia_s", "d_tong",
        ])
        for rank, item in enumerate(top10_kf, start=1):
            w.writerow([
                rank, item["keyframe_id"], item["video_id"], item["class_name"],
                Path(item["video_path"]).name, item["time_sec"],
                round(item["d_color"], 4), round(item["d_light"], 4),
                round(item["d_layout"], 4), round(item["d_surface"], 4),
                round(item["d_spatial"], 4), round(item["d_total"], 4),
            ])

    fig, axes = plt.subplots(2, 6, figsize=(16, 5.5))
    axes_flat = axes.ravel()
    axes_flat[0].imshow(bgr_to_rgb(frame_norm))
    axes_flat[0].set_title("ẢNH TRUY VẤN", color="#1d4ed8", fontsize=9.5, fontweight="bold")
    axes_flat[0].axis("off")

    for i in range(1, 12):
        ax = axes_flat[i]
        ax.axis("off")
        if i - 1 < len(top10_kf):
            item = top10_kf[i - 1]
            kf_img = imread_safe(Path(item["image_path"]))
            if kf_img is not None:
                ax.imshow(bgr_to_rgb(kf_img))
            ax.set_title(
                f"#{i} {item['class_name']}\nD={item['d_total']:.3f} (t={item['time_sec']:.1f}s)",
                fontsize=8.5,
            )

    fig.tight_layout()
    fig.savefig(out_dir / "H8_top10_khung.png", dpi=150)
    plt.close(fig)


def save_b4_h9(frame_norm: np.ndarray, top5_videos: list, out_dir: Path):
    """B4 & H9: 5 video ket qua sau khi gom theo video."""
    with open(out_dir / "B4_top5_video.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["hang", "video_id", "video", "lop", "keyframe_id", "thoi_diem", "khoang_cach", "do_tuong_dong"])
        for item in top5_videos:
            w.writerow([
                item["rank"], item["video_id"], Path(item["file_path"]).name,
                item["class_name"], item["keyframe_id"], item["time_sec"],
                round(item["dist"], 4), round(item["similarity"], 4),
            ])

    fig, axes = plt.subplots(1, 6, figsize=(16, 3.2))
    axes[0].imshow(bgr_to_rgb(frame_norm))
    axes[0].set_title("ẢNH TRUY VẤN", color="#1d4ed8", fontsize=9.5, fontweight="bold")
    axes[0].axis("off")

    for i in range(5):
        ax = axes[i + 1]
        ax.axis("off")
        if i < len(top5_videos):
            item = top5_videos[i]
            kf_img = imread_safe(Path(item["keyframe_path"]))
            if kf_img is not None:
                ax.imshow(bgr_to_rgb(kf_img))
            ax.set_title(
                f"#{item['rank']} {item['class_name']}\nS={item['similarity']:.3f} (t={item['time_sec']:.1f}s)",
                fontsize=8.5,
            )

    fig.tight_layout()
    fig.savefig(out_dir / "H9_top5_video.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Sinh bo 17 bieu do phong cach Bao cao 1 + bang/luoi truy van (B1..B4, H8, H9).")
    parser.add_argument("image", type=str, help="Duong dan anh truy van")
    parser.add_argument("--out-dir", type=Path, default=None, help="Thu muc luu hinh (mac dinh report/figures/<ten_anh>)")
    args = parser.parse_args()

    img_path = Path(args.image)
    img_orig = imread_safe(img_path)
    if img_orig is None:
        raise FileNotFoundError(f"Khong doc duoc tep anh: {img_path}")

    out_dir = args.out_dir or (config.REPORT_FIGURES_DIR / img_path.stem)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Sinh 17 hinh minh hoa phong cach Bao cao 1
    vec_158, inter = extract_features_with_intermediates(img_orig)
    for key, _, fn in FIGURE_SPECS:
        fn(inter, vec_158, out_dir / f"{key}.png", 150)

    # 2. Truy van CSDL va xuat bang B1..B4 + H8, H9
    conn = psycopg2.connect(config.DB_DSN)
    register_vector(conn)
    try:
        search_out = search_by_image(str(img_path), top_k=5, mode="all", conn=conn)
        top10_kf = search_top_keyframes_detail(
            conn,
            search_out["q_sets"],
            search_out["q_all"],
            search_out["params"]["scales"],
            top_n=10,
        )
    finally:
        conn.close()

    save_b1_b2(search_out["f_raw"], search_out["q_norm"], search_out["params"], out_dir)
    save_b3_h8(inter["frame"], top10_kf, out_dir)
    save_b4_h9(inter["frame"], search_out["results"], out_dir)

    print(f"Da sinh 17 bieu do Bao cao 1 + B1..B4 + H8, H9 tai: {out_dir}")


if __name__ == "__main__":
    main()
