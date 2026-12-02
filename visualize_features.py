"""
visualize_features.py
Sinh tron bo 17 bieu do va anh minh hoa dac trung theo dung phong cach Bao cao 1
(tuong duong bo anh mau trong thu muc anh mau/autumn/, bo sung them 2_2_5_mau_3_dai_ngang
va 2_7_bo_gop_158 cho vector 158 chieu).

Co the chay doc lap:
  python visualize_features.py <duong_dan_anh> [--out-dir <thu_muc>]
Hoac goi tu explain_query.py / web_app.py.
"""
import argparse
import io
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np

import config
from features import extract_features_with_intermediates


def imread_safe(path: Path) -> np.ndarray:
    buf = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def bgr_to_rgb(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def hsv_bin_palette_rgb() -> np.ndarray:
    """Bang 27 mau RGB dai dien cho 27 o luoc do HSV (0..2 vo sac, 3..26 co mau)."""
    palette = np.zeros((27, 3), dtype=np.uint8)
    palette[0] = [28, 28, 28]
    palette[1] = [132, 132, 132]
    palette[2] = [228, 228, 228]
    for jH in range(12):
        h_cv = int(round((jH * 30.0) / 2.0)) % 180
        for jS in range(2):
            s_cv = 95 if jS == 0 else 235
            v_cv = 200 if jS == 0 else 220
            px = np.uint8([[[h_cv, s_cv, v_cv]]])
            rgb = cv2.cvtColor(px, cv2.COLOR_HSV2RGB)[0, 0]
            palette[3 + 2 * jH + jS] = rgb
    return palette


def _save_or_bytes(fig, out_path: Path = None, dpi: int = 150):
    if out_path is not None:
        fig.savefig(out_path, dpi=dpi, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        return out_path
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def plot_2_1_derived(inter: dict, out_path: Path = None, dpi: int = 150):
    fig, axes = plt.subplots(2, 4, figsize=(15, 6.6))
    hsv = inter["hsv"]
    lab_a = inter["lab"][:, :, 1]
    a_lim = max(30.0, float(np.max(np.abs(lab_a))))

    items = [
        ("Khung màu 320x180", bgr_to_rgb(inter["frame"]), None, {}),
        ("Ảnh xám", inter["gray"], "gray", {"vmin": 0, "vmax": 255}),
        ("Ảnh xám mờ 3x3", inter["gray_3"], "gray", {"vmin": 0, "vmax": 255}),
        ("Ảnh xám mờ 5x5", inter["gray_5"], "gray", {"vmin": 0, "vmax": 255}),
        ("HSV - kênh sắc độ H", hsv[:, :, 0], "hsv", {"vmin": 0, "vmax": 179}),
        ("HSV - kênh bão hòa S", hsv[:, :, 1], "gray", {"vmin": 0, "vmax": 255}),
        ("HSV - kênh giá trị V", hsv[:, :, 2], "gray", {"vmin": 0, "vmax": 255}),
        ("Lab - kênh a (xanh đến đỏ)", lab_a, "RdYlGn_r", {"vmin": -a_lim, "vmax": a_lim}),
    ]
    for ax, (title, img, cmap, kw) in zip(axes.ravel(), items):
        ax.imshow(img, cmap=cmap, **kw)
        ax.set_title(title, fontsize=11)
        ax.axis("off")

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_2_2_hsv_hist(inter: dict, out_path: Path = None, dpi: int = 150):
    palette = hsv_bin_palette_rgb()
    quant_rgb = palette[inter["hsv_col_idx"]]
    bar_colors = palette.astype(np.float32) / 255.0

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.3), gridspec_kw={"width_ratios": [1.05, 1.05, 1.55]})
    axes[0].imshow(bgr_to_rgb(inter["frame"]))
    axes[0].set_title("Ảnh đầu vào", fontsize=11)
    axes[0].axis("off")

    axes[1].imshow(quant_rgb)
    axes[1].set_title("Gán mỗi điểm ảnh vào 1 trong 27 ô", fontsize=11)
    axes[1].axis("off")

    hist = inter["hsv_hist_27"]
    axes[2].bar(np.arange(27), hist, color=bar_colors, edgecolor="#333333", linewidth=0.5)
    axes[2].axvline(2.5, color="#555555", linestyle="--", linewidth=1.0)
    axes[2].set_title("Lược đồ màu HSV 27 ô (0..2 vô sắc, 3..26 có màu)", fontsize=11)
    axes[2].set_xlabel("Chỉ số ô màu")
    axes[2].set_ylabel("Tỉ lệ điểm ảnh")
    axes[2].set_xticks(range(0, 27, 2))
    axes[2].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_2_3_five_colors(inter: dict, out_path: Path = None, dpi: int = 150):
    h, w = inter["frame"].shape[:2]
    vis = np.full((h, w, 3), 48, dtype=np.uint8)
    group_specs = [
        ("red", "Đỏ", [228, 61, 48]),
        ("orange", "Cam", [245, 133, 24]),
        ("yellow", "Vàng", [242, 208, 39]),
        ("green", "Lục", [46, 158, 68]),
        ("blue", "Lam", [43, 116, 201]),
    ]
    masks = inter["color_group_masks"]
    for key, _, rgb in group_specs:
        vis[masks[key]] = rgb

    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.2), gridspec_kw={"width_ratios": [1.05, 1.05, 1.25]})
    axes[0].imshow(bgr_to_rgb(inter["frame"]))
    axes[0].set_title("Ảnh đầu vào", fontsize=11)
    axes[0].axis("off")

    axes[1].imshow(vis)
    axes[1].set_title("Điểm ảnh thuộc 5 nhóm màu (nền xám là nhóm khác)", fontsize=11)
    axes[1].axis("off")

    ratios = inter["color_ratio_5"]
    labels = [lbl for _, lbl, _ in group_specs]
    bar_cols = [np.array(rgb) / 255.0 for _, _, rgb in group_specs]
    bars = axes[2].bar(labels, ratios, color=bar_cols, edgecolor="#333333", linewidth=0.6)
    ymax = max(0.25, float(np.max(ratios)) * 1.22)
    axes[2].set_ylim(0, ymax)
    for b, v in zip(bars, ratios):
        axes[2].text(b.get_x() + b.get_width() / 2.0, v + ymax * 0.025, f"{v * 100:.1f}%", ha="center", va="bottom", fontsize=9.5)
    axes[2].set_title("Tỉ lệ 5 nhóm màu", fontsize=11)
    axes[2].set_ylabel("Tỉ lệ điểm ảnh")
    axes[2].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_2_4_mean_color(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    frame_rgb = bgr_to_rgb(inter["frame"])
    lab = inter["lab"]
    a_flat = lab[:, :, 1].ravel()
    b_flat = lab[:, :, 2].ravel()
    rgb_flat = frame_rgb.reshape(-1, 3).astype(np.float32) / 255.0

    rng = np.random.default_rng(42)
    idx = rng.choice(len(a_flat), size=min(4500, len(a_flat)), replace=False)
    mean_a = float(np.mean(a_flat))
    mean_b = float(np.mean(b_flat))

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.3), gridspec_kw={"width_ratios": [1.05, 1.25, 1.1]})
    axes[0].imshow(frame_rgb)
    axes[0].set_title("Ảnh đầu vào", fontsize=11)
    axes[0].axis("off")

    axes[1].scatter(a_flat[idx], b_flat[idx], c=rgb_flat[idx], s=5, alpha=0.55, edgecolors="none")
    axes[1].axhline(0, color="#666666", linestyle="--", linewidth=0.9)
    axes[1].axvline(0, color="#666666", linestyle="--", linewidth=0.9)
    axes[1].scatter([mean_a], [mean_b], marker="*", s=220, color="#e11d48", edgecolors="black", linewidths=0.8,
                    zorder=5, label=f"TB ({mean_a:.1f}, {mean_b:.1f})")
    axes[1].set_xlabel("Lab a (xanh → đỏ)")
    axes[1].set_ylabel("Lab b (lam → vàng)")
    axes[1].set_title("Phân bố (a, b) trong không gian Lab", fontsize=11)
    axes[1].legend(loc="best", fontsize=9)
    axes[1].grid(alpha=0.25)

    vals = [float(vec[32]), float(vec[33]), float(vec[34])]
    lbls = ["Lab a'\n(trung tính 0.5)", "Lab b'\n(trung tính 0.5)", "Bão hòa S'\n(độ đậm màu)"]
    bars = axes[2].bar(lbls, vals, color=["#e45756", "#f58518", "#4c78a8"], edgecolor="#333333", linewidth=0.6)
    axes[2].axhline(0.5, color="#555555", linestyle="--", linewidth=1.0, label="Mốc 0.5")
    axes[2].set_ylim(0, 1.08)
    for b, v in zip(bars, vals):
        axes[2].text(b.get_x() + b.get_width() / 2.0, v + 0.025, f"{v:.3f}", ha="center", va="bottom", fontsize=9.5)
    axes[2].set_title("3 giá trị màu trung bình chuẩn hóa", fontsize=11)
    axes[2].set_ylabel("Giá trị [0, 1]")
    axes[2].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_2_5_spatial_3bands(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    frame_rgb = bgr_to_rgb(inter["frame"])
    h, w = frame_rgb.shape[:2]
    b_top = vec[131:140]
    b_mid = vec[140:149]
    b_bot = vec[149:158]

    fig, axes = plt.subplots(1, 2, figsize=(15.5, 4.5), gridspec_kw={"width_ratios": [1.05, 1.55]})
    axes[0].imshow(frame_rgb)
    for y_cut in (h // 3, (2 * h) // 3):
        axes[0].axhline(y_cut, color="white", linestyle="--", linewidth=1.8)
    band_labels = [
        (h // 6, f"Dải Trên (L={b_top[5]:.2f}, S={b_top[8]:.2f})"),
        (h // 2, f"Dải Giữa (L={b_mid[5]:.2f}, S={b_mid[8]:.2f})"),
        (5 * h // 6, f"Dải Dưới (L={b_bot[5]:.2f}, S={b_bot[8]:.2f})"),
    ]
    for yc, txt in band_labels:
        axes[0].text(8, yc, txt, color="white", fontsize=9.5, fontweight="bold", va="center",
                     bbox=dict(boxstyle="round,pad=0.25", facecolor="black", alpha=0.58, edgecolor="none"))
    axes[0].set_title("Chia 3 dải ngang (Trên / Giữa / Dưới)", fontsize=11)
    axes[0].axis("off")

    feat_lbls = ["Đỏ", "Cam", "Vàng", "Lục", "Lam", "Sáng L'", "Lab a'", "Lab b'", "Bão hòa S'"]
    x = np.arange(len(feat_lbls))
    bw = 0.26
    axes[1].bar(x - bw, b_top, width=bw, color="#3b82f6", label="Dải Trên (0–60)")
    axes[1].bar(x, b_mid, width=bw, color="#10b981", label="Dải Giữa (60–120)")
    axes[1].bar(x + bw, b_bot, width=bw, color="#f59e0b", label="Dải Dưới (120–180)")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(feat_lbls, fontsize=9)
    axes[1].set_ylim(0, 1.05)
    axes[1].set_ylabel("Giá trị [0, 1]")
    axes[1].set_title("So sánh 27 đặc trưng màu theo 3 dải ngang (9 giá trị / dải)", fontsize=11)
    axes[1].legend(loc="upper right", fontsize=9)
    axes[1].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_3_2_horizon(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    frame_rgb = bgr_to_rgb(inter["frame"])
    h = frame_rgb.shape[0]
    p_smooth = inter["horizon_profile"]
    r_best = int(inter["horizon_row"])
    h_start, h_end = int(0.1 * h), int(0.9 * h)
    p_mean = float(np.mean(p_smooth[h_start:h_end]))

    fig, axes = plt.subplots(1, 2, figsize=(13.8, 4.4), gridspec_kw={"width_ratios": [1.15, 1.2]})
    axes[0].imshow(frame_rgb)
    axes[0].axhline(r_best, color="#e11d48", linewidth=2.2, label=f"Hàng cực đại y = {inter['horizon_raw']:.3f}")
    axes[0].axhline(inter["horizon_adj"] * h, color="#f59e0b", linestyle="--", linewidth=1.6,
                    label=f"Hiệu chỉnh y' = {inter['horizon_adj']:.3f}")
    axes[0].set_title(f"Đường chân trời (y' = {vec[52]:.3f}, độ rõ = {vec[53]:.3f})", fontsize=11)
    axes[0].legend(loc="lower right", fontsize=8.5)
    axes[0].axis("off")

    rows = np.arange(h)
    axes[1].axhspan(h_start, h_end, color="#fef08a", alpha=0.35, label="Vùng xét 10%..90%")
    axes[1].plot(p_smooth, rows, color="#2563eb", linewidth=1.8, label="Hồ sơ p(r) đã làm trơn")
    axes[1].axhline(r_best, color="#e11d48", linewidth=1.8, label=f"Hàng chọn r = {r_best}")
    axes[1].axvline(p_mean, color="#64748b", linestyle="--", linewidth=1.3, label=f"Trung bình = {p_mean:.1f}")
    axes[1].invert_yaxis()
    axes[1].set_ylim(h - 1, 0)
    axes[1].set_xlabel("Cường độ cạnh ngang trung bình |Gy|")
    axes[1].set_ylabel("Chỉ số hàng (trên → dưới)")
    axes[1].set_title("Hồ sơ cạnh ngang p(r) tìm chân trời", fontsize=11)
    axes[1].legend(loc="lower right", fontsize=8.5)
    axes[1].grid(alpha=0.25)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_3_3_sky(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    frame_rgb = bgr_to_rgb(inter["frame"])
    overlay = frame_rgb.copy().astype(np.float32)
    mask = inter["sky_mask"] > 0
    if np.any(mask):
        overlay[mask] = overlay[mask] * 0.45 + np.array([56, 189, 248], dtype=np.float32) * 0.55
    overlay = np.clip(overlay, 0, 255).astype(np.uint8)

    fig, axes = plt.subplots(1, 4, figsize=(16.5, 3.8))
    panels = [
        ("Ảnh đầu vào", frame_rgb, None),
        ("Ứng viên ban đầu", inter["sky_cand_raw"], "gray"),
        ("Sau đóng/mở & chạm đỉnh", inter["sky_mask"], "gray"),
        (f"Phủ mặt nạ trời (tỉ lệ = {vec[54] * 100:.1f}%)", overlay, None),
    ]
    for ax, (title, img, cmap) in zip(axes, panels):
        ax.imshow(img, cmap=cmap)
        ax.set_title(title, fontsize=10.5)
        ax.axis("off")

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_3_4_grid3x3(inter: dict, out_path: Path = None, dpi: int = 150):
    frame_rgb = bgr_to_rgb(inter["frame"])
    h, w = frame_rgb.shape[:2]
    grid = inter["grid_9"].reshape(3, 3)

    fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.4), gridspec_kw={"width_ratios": [1.2, 1.0]})
    axes[0].imshow(frame_rgb)
    for k in (1, 2):
        axes[0].axvline(w * k / 3.0, color="white", linestyle="--", linewidth=1.6)
        axes[0].axhline(h * k / 3.0, color="white", linestyle="--", linewidth=1.6)
    axes[0].set_title("Khung hình chia lưới 3x3", fontsize=11)
    axes[0].axis("off")

    vmax = max(0.25, float(np.max(np.abs(grid))))
    im = axes[1].imshow(grid, cmap="RdBu_r", vmin=-vmax, vmax=vmax)
    for r in range(3):
        for c in range(3):
            v = grid[r, c]
            txt_col = "white" if abs(v) > vmax * 0.55 else "black"
            axes[1].text(c, r, f"{v:+.3f}", ha="center", va="center", color=txt_col, fontsize=11, fontweight="bold")
    axes[1].set_xticks([0, 1, 2])
    axes[1].set_yticks([0, 1, 2])
    axes[1].set_xticklabels(["Trái", "Giữa", "Phải"])
    axes[1].set_yticklabels(["Trên", "Giữa", "Dưới"])
    axes[1].set_title("Độ sáng lưới 3x3 đã trừ trung bình", fontsize=11)
    fig.colorbar(im, ax=axes[1], fraction=0.046, pad=0.04)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_4_2_brightness_contrast(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    gray = inter["gray"]
    hist = np.bincount(gray.ravel(), minlength=256)
    mean_g = float(np.mean(gray))
    std_g = float(np.std(gray))
    p5, p95 = np.percentile(gray, [5, 95])

    fig, axes = plt.subplots(1, 2, figsize=(14.0, 4.2), gridspec_kw={"width_ratios": [0.95, 1.55]})
    axes[0].imshow(gray, cmap="gray", vmin=0, vmax=255)
    axes[0].set_title("Ảnh xám", fontsize=11)
    axes[0].axis("off")

    axes[1].bar(np.arange(256), hist, width=1.0, color="#7f7f7f", edgecolor="none")
    axes[1].axvspan(max(0, mean_g - std_g), min(255, mean_g + std_g), color="red", alpha=0.14,
                    label=f"trung bình cộng trừ sigma = {std_g:.1f}")
    axes[1].axvline(mean_g, color="red", linewidth=1.8, label=f"trung bình = {mean_g:.1f}")
    axes[1].axvline(p5, color="blue", linestyle="--", linewidth=1.6, label=f"phân vị 5 = {p5:.1f}")
    axes[1].axvline(p95, color="green", linestyle="--", linewidth=1.6, label=f"phân vị 95 = {p95:.1f}")
    axes[1].set_xlabel("Mức xám")
    axes[1].set_ylabel("Số điểm ảnh")
    axes[1].set_title(
        f"Độ sáng TB = {vec[35]:.3f}, tương phản theo độ lệch chuẩn = {vec[36]:.3f}, theo dải động = {vec[37]:.3f}",
        fontsize=10.5,
    )
    axes[1].legend(loc="upper left", fontsize=8.8)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_4_4_glare(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    frame_rgb = bgr_to_rgb(inter["frame"])
    overlay = frame_rgb.copy().astype(np.float32)
    gmask = inter["glare_mask"] > 0
    ring = inter["glare_ring"] > 0
    if np.any(ring):
        overlay[ring] = overlay[ring] * 0.4 + np.array([239, 68, 68], dtype=np.float32) * 0.6
    if np.any(gmask):
        overlay[gmask] = overlay[gmask] * 0.25 + np.array([250, 204, 21], dtype=np.float32) * 0.75
    overlay = np.clip(overlay, 0, 255).astype(np.uint8)

    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.2))
    axes[0].imshow(frame_rgb)
    axes[0].set_title("Ảnh đầu vào", fontsize=11)
    axes[0].axis("off")

    axes[1].imshow(inter["glare_opened"], cmap="gray")
    axes[1].set_title("Mặt nạ sau phép mở (5x5)", fontsize=11)
    axes[1].axis("off")

    axes[2].imshow(overlay)
    if inter["glare_centroid"] is not None:
        cx, cy = inter["glare_centroid"]
        axes[2].plot(cx, cy, marker="+", markersize=14, markeredgewidth=2.2, color="#22d3ee")
    axes[2].set_title(
        f"Vùng sáng (vàng), quầng (đỏ): S={vec[38] * 100:.2f}%, tròn={vec[41]:.2f}, quầng={vec[42]:.2f}",
        fontsize=9.8,
    )
    axes[2].axis("off")

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_5_edges(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    h, w = inter["gray_5"].shape
    canny = inter["canny"] > 0
    sharp = inter["canny_sharp_mask"]
    sharp_vis = np.zeros((h, w, 3), dtype=np.uint8)
    sharp_vis[canny] = [235, 235, 235]
    sharp_vis[sharp] = [239, 68, 68]

    dir_colors = np.array([
        [239, 68, 68],
        [249, 115, 22],
        [234, 179, 8],
        [34, 197, 94],
        [6, 182, 212],
        [59, 130, 246],
        [139, 92, 246],
        [236, 72, 153],
    ], dtype=np.uint8)
    orient_vis = np.zeros((h, w, 3), dtype=np.uint8)
    omap = inter["edge_orient_map"]
    for k in range(8):
        orient_vis[omap == k] = dir_colors[k]

    fig = plt.figure(figsize=(16.5, 4.1))
    ax0 = fig.add_subplot(1, 4, 1)
    ax0.imshow(inter["gray_5"], cmap="gray", vmin=0, vmax=255)
    ax0.set_title("Ảnh xám mờ 5x5", fontsize=10.5)
    ax0.axis("off")

    ax1 = fig.add_subplot(1, 4, 2)
    ax1.imshow(sharp_vis)
    ax1.set_title(f"Cạnh Canny (đỏ = cạnh sắc)\nmật độ={vec[65]:.4f}, sắc={vec[66]:.3f}", fontsize=10)
    ax1.axis("off")

    ax2 = fig.add_subplot(1, 4, 3)
    ax2.imshow(orient_vis)
    ax2.set_title("Hướng cạnh theo 8 nhóm góc", fontsize=10.5)
    ax2.axis("off")

    ax3 = fig.add_subplot(1, 4, 4, projection="polar")
    e8 = inter["edge_hist_8"]
    thetas_180 = np.deg2rad(np.arange(8) * 22.5)
    thetas = np.concatenate([thetas_180, thetas_180 + np.pi])
    radii = np.concatenate([e8, e8])
    cols_16 = np.vstack([dir_colors, dir_colors]).astype(np.float32) / 255.0
    ax3.bar(thetas, radii, width=np.deg2rad(20.0), color=cols_16, alpha=0.88, edgecolor="#333333", linewidth=0.5)
    ax3.set_title("Hoa hướng cạnh 8 hướng", fontsize=10.5, pad=10)
    ax3.tick_params(labelsize=8)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_5_5_sky_contour(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    frame_rgb = bgr_to_rgb(inter["frame"])
    h, w = frame_rgb.shape[:2]
    y_depth = inter["y_depth"]

    fig, axes = plt.subplots(1, 2, figsize=(13.8, 4.2), gridspec_kw={"width_ratios": [1.1, 1.3]})
    axes[0].imshow(frame_rgb)
    if np.max(y_depth) > 0:
        axes[0].plot(np.arange(w), y_depth, color="#ef4444", linewidth=2.0)
    axes[0].set_title("Đường viền dưới của bầu trời", fontsize=11)
    axes[0].axis("off")

    axes[1].plot(np.arange(w), y_depth, color="#2563eb", linewidth=1.6)
    axes[1].fill_between(np.arange(w), 0, y_depth, color="#93c5fd", alpha=0.35)
    axes[1].set_ylim(h, 0)
    axes[1].set_xlim(0, w - 1)
    axes[1].set_xlabel("Chỉ số cột x")
    axes[1].set_ylabel("Độ sâu y_c (điểm ảnh)")
    axes[1].set_title(f"Độ sâu đường viền trời (gồ ghề = {vec[55]:.4f}, bậc nhảy = {vec[56]:.3f})", fontsize=10.5)
    axes[1].grid(alpha=0.25)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_6_2_smoothness(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    lap_abs = inter["lap_abs"]
    lap_var = float(inter["lap_var"])
    smooth = float(vec[67])

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.2), gridspec_kw={"width_ratios": [1.0, 1.05, 1.35]})
    axes[0].imshow(inter["gray_3"], cmap="gray", vmin=0, vmax=255)
    axes[0].set_title("Ảnh xám mờ 3x3", fontsize=11)
    axes[0].axis("off")

    vmax = max(0.05, float(np.percentile(lap_abs, 99)))
    axes[1].imshow(lap_abs, cmap="inferno", vmin=0, vmax=vmax)
    axes[1].set_title(f"Độ lớn Laplace |ΔI| (Var = {lap_var:.5f})", fontsize=10.5)
    axes[1].axis("off")

    xs = np.logspace(-5, -1, 250)
    ys = 1.0 / (1.0 + config.SMOOTHNESS_K * xs)
    axes[2].semilogx(xs, ys, color="#2563eb", linewidth=2.0, label=f"1 / (1 + {config.SMOOTHNESS_K:.1f}·Var)")
    axes[2].scatter([max(lap_var, 1e-5)], [smooth], color="#e11d48", s=75, zorder=5,
                    label=f"Ảnh này: mịn = {smooth:.3f}")
    axes[2].set_ylim(-0.04, 1.06)
    axes[2].set_xlabel("Phương sai Laplace Var(ΔI) (thang log)")
    axes[2].set_ylabel("Độ mịn [0, 1]")
    axes[2].set_title(f"Độ mịn bề mặt = {smooth:.3f}", fontsize=11)
    axes[2].legend(loc="upper right", fontsize=9)
    axes[2].grid(alpha=0.28)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_6_3_entropy(inter: dict, vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    gray_3 = inter["gray_3"]
    probs = np.bincount(gray_3.ravel(), minlength=256).astype(np.float64) / float(gray_3.size)
    ent_norm = float(vec[68])
    H_bits = ent_norm * 8.0

    fig, axes = plt.subplots(1, 2, figsize=(14.0, 4.2), gridspec_kw={"width_ratios": [0.95, 1.55]})
    axes[0].imshow(gray_3, cmap="gray", vmin=0, vmax=255)
    axes[0].set_title("Ảnh xám mờ 3x3", fontsize=11)
    axes[0].axis("off")

    axes[1].bar(np.arange(256), probs, width=1.0, color="#7f7f7f", edgecolor="none")
    axes[1].set_xlabel("Mức xám")
    axes[1].set_ylabel("p của mức")
    axes[1].set_title(f"Lược đồ 256 mức: H = {H_bits:.3f} bit, độ hỗn loạn = H chia 8 = {ent_norm:.3f}", fontsize=10.8)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_6_4_lbp(inter: dict, out_path: Path = None, dpi: int = 150):
    lbp_map = inter["lbp_map"]
    lbp_59 = inter["lbp_59"]

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.2), gridspec_kw={"width_ratios": [1.0, 1.0, 1.45]})
    axes[0].imshow(inter["gray_3"], cmap="gray", vmin=0, vmax=255)
    axes[0].set_title("Ảnh xám mờ 3x3", fontsize=11)
    axes[0].axis("off")

    axes[1].imshow(lbp_map, cmap="turbo", vmin=0, vmax=58)
    axes[1].set_title("Bản đồ nhãn LBP (0..58)", fontsize=11)
    axes[1].axis("off")

    cols = ["#4c78a8"] * 58 + ["#e11d48"]
    axes[2].bar(np.arange(59), lbp_59, color=cols, edgecolor="none", width=0.85)
    axes[2].set_title("Lược đồ LBP 59 ô (ô 58 không đồng đều tô đỏ)", fontsize=10.5)
    axes[2].set_xlabel("Nhãn LBP (0..58)")
    axes[2].set_ylabel("Tần suất")
    axes[2].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_6_5_glcm(inter: dict, out_path: Path = None, dpi: int = 150):
    Q_glcm = inter["Q_glcm"]
    P_avg = inter["P_avg"]
    glcm_3 = inter["glcm_3"]

    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.2), gridspec_kw={"width_ratios": [1.1, 1.15, 1.0]})
    axes[0].imshow(Q_glcm, cmap="gray", vmin=0, vmax=config.GLCM_LEVELS - 1)
    axes[0].set_title(f"Ảnh xám lượng tử {config.GLCM_LEVELS} mức", fontsize=11)
    axes[0].axis("off")

    log_p = np.log10(P_avg + 1e-6)
    im = axes[1].imshow(log_p, cmap="viridis")
    axes[1].set_title("Ma trận GLCM trung bình 4 góc (log10)", fontsize=10.5)
    axes[1].set_xlabel("Mức xám j")
    axes[1].set_ylabel("Mức xám i")
    fig.colorbar(im, ax=axes[1], fraction=0.046, pad=0.04)

    lbls = ["Tương phản", "Đồng nhất", "Năng lượng"]
    bars = axes[2].bar(lbls, glcm_3, color=["#e45756", "#54a24b", "#4c78a8"], edgecolor="#333333", linewidth=0.6)
    axes[2].set_ylim(0, max(1.08, max(glcm_3) + 0.16))
    for b, v in zip(bars, glcm_3):
        axes[2].text(b.get_x() + b.get_width() / 2.0, v + 0.025, f"{v:.4f}", ha="center", va="bottom", fontsize=9.5)
    axes[2].set_title("3 chỉ số GLCM", fontsize=11)
    axes[2].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


def plot_2_7_combined_vector(vec: np.ndarray, out_path: Path = None, dpi: int = 150):
    n_dim = len(vec)
    set_colors = {
        "color": "#ef4444",
        "light": "#f59e0b",
        "layout": "#2563eb",
        "surface": "#10b981",
        "spatial": "#8b5cf6",
    }
    set_vi = {
        "color": "Màu sắc (35)",
        "light": "Ánh sáng (17)",
        "layout": "Bố cục (13)",
        "surface": "Bề mặt (66)",
        "spatial": "Màu 3 dải (27)",
    }

    bar_cols = []
    for _, _, sname, _ in config.FEATURE_DIMS[:n_dim]:
        bar_cols.append(set_colors.get(sname, "#64748b"))

    fig, ax = plt.subplots(figsize=(16, 4.6))
    ax.bar(np.arange(n_dim), vec, color=bar_cols, width=0.85, edgecolor="none")
    ax.axhline(0.0, color="#334155", linewidth=0.8)

    y_top = max(1.05, float(np.max(vec)) * 1.15)
    y_bot = min(-0.08, float(np.min(vec)) * 1.15)
    ax.set_ylim(y_bot, y_top)

    legend_handles = []
    for sname, fdim, ndim in config.FEATURE_SETS:
        if fdim >= n_dim:
            continue
        if fdim > 0:
            ax.axvline(fdim - 0.5, color="#475569", linestyle="--", linewidth=1.1)
        mid_x = fdim + ndim / 2.0
        ax.text(mid_x, y_top * 0.94, set_vi.get(sname, sname), ha="center", va="top",
                fontsize=9.5, fontweight="bold", color=set_colors.get(sname, "#1e293b"))
        legend_handles.append(Patch(facecolor=set_colors.get(sname, "#64748b"), label=set_vi.get(sname, sname)))

    ax.set_xlim(-1, n_dim)
    ax.set_xlabel(f"Chỉ số chiều đặc trưng (0..{n_dim - 1})")
    ax.set_ylabel("Giá trị thô")
    ax.set_title(f"Vector gộp {n_dim} đặc trưng chia theo {len(config.FEATURE_SETS)} bộ", fontsize=11.5)
    ax.grid(axis="y", alpha=0.25)

    fig.tight_layout()
    return _save_or_bytes(fig, out_path, dpi)


FIGURE_SPECS = [
    ("2_1_anh_dan_xuat", "2.1 Ảnh dẫn xuất (8 kênh)", lambda inter, vec, p, dpi: plot_2_1_derived(inter, p, dpi)),
    ("2_2_2_luoc_do_mau_hsv", "2.2.2 Lược đồ màu HSV 27 ô", lambda inter, vec, p, dpi: plot_2_2_2_hsv_hist(inter, p, dpi)),
    ("2_2_3_ti_le_nam_nhom_mau", "2.2.3 Tỉ lệ năm nhóm màu", lambda inter, vec, p, dpi: plot_2_2_3_five_colors(inter, p, dpi)),
    ("2_2_4_mau_trung_binh", "2.2.4 Màu trung bình (Lab và Bão hòa)", lambda inter, vec, p, dpi: plot_2_2_4_mean_color(inter, vec, p, dpi)),
    ("2_2_5_mau_3_dai_ngang", "2.2.5 Màu theo 3 dải ngang (Trên, Giữa, Dưới)", lambda inter, vec, p, dpi: plot_2_2_5_spatial_3bands(inter, vec, p, dpi)),
    ("2_3_2_chan_troi", "2.3.2 Đường chân trời và hồ sơ cạnh ngang", lambda inter, vec, p, dpi: plot_2_3_2_horizon(inter, vec, p, dpi)),
    ("2_3_3_ti_le_bau_troi", "2.3.3 Mặt nạ và tỉ lệ bầu trời", lambda inter, vec, p, dpi: plot_2_3_3_sky(inter, vec, p, dpi)),
    ("2_3_4_do_sang_luoi_3x3", "2.3.4 Độ sáng theo lưới 3×3", lambda inter, vec, p, dpi: plot_2_3_4_grid3x3(inter, p, dpi)),
    ("2_4_2_do_sang_va_tuong_phan", "2.4.2 Độ sáng và độ tương phản", lambda inter, vec, p, dpi: plot_2_4_2_brightness_contrast(inter, vec, p, dpi)),
    ("2_4_4_vung_sang_manh", "2.4.4 Vùng sáng mạnh quanh nguồn chói", lambda inter, vec, p, dpi: plot_2_4_4_glare(inter, vec, p, dpi)),
    ("2_5_cac_dac_trung_canh", "2.5 Cạnh Canny và hoa hướng cạnh 8 góc", lambda inter, vec, p, dpi: plot_2_5_edges(inter, vec, p, dpi)),
    ("2_5_5_duong_vien_troi", "2.5.5 Đường viền dưới của bầu trời", lambda inter, vec, p, dpi: plot_2_5_5_sky_contour(inter, vec, p, dpi)),
    ("2_6_2_do_min_be_mat", "2.6.2 Độ mịn bề mặt (Toán tử Laplace)", lambda inter, vec, p, dpi: plot_2_6_2_smoothness(inter, vec, p, dpi)),
    ("2_6_3_do_hon_loan_muc_xam", "2.6.3 Độ hỗn loạn mức xám (Entropy)", lambda inter, vec, p, dpi: plot_2_6_3_entropy(inter, vec, p, dpi)),
    ("2_6_4_mau_nhi_phan_cuc_bo", "2.6.4 Mẫu nhị phân cục bộ (LBP 59 ô)", lambda inter, vec, p, dpi: plot_2_6_4_lbp(inter, p, dpi)),
    ("2_6_5_ma_tran_dong_xuat_hien", "2.6.5 Ma trận đồng xuất hiện (GLCM)", lambda inter, vec, p, dpi: plot_2_6_5_glcm(inter, p, dpi)),
    ("2_7_bo_gop_158", "2.7 Vector gộp 158 đặc trưng", lambda inter, vec, p, dpi: plot_2_7_combined_vector(vec, p, dpi)),
]


def generate_all_report_figures(img_bgr: np.ndarray, out_dir: Path, dpi: int = 150) -> list:
    out_dir.mkdir(parents=True, exist_ok=True)
    vec, inter = extract_features_with_intermediates(img_bgr)
    saved = []
    for key, _, fn in FIGURE_SPECS:
        p = out_dir / f"{key}.png"
        fn(inter, vec, p, dpi)
        saved.append(p)
    return saved


def render_figure_bytes(img_bgr: np.ndarray, fig_key: str, dpi: int = 135) -> bytes:
    vec, inter = extract_features_with_intermediates(img_bgr)
    for key, _, fn in FIGURE_SPECS:
        if key == fig_key:
            return fn(inter, vec, None, dpi)
    raise KeyError(f"Unknown figure key: {fig_key}")


def main():
    parser = argparse.ArgumentParser(description="Sinh tron bo 17 bieu do minh hoa dac trung phong cach Bao cao 1.")
    parser.add_argument("image", type=str, help="Duong dan tep anh (.jpg/.png)")
    parser.add_argument("--out-dir", type=Path, default=None, help="Thu muc luu PNG")
    parser.add_argument("--dpi", type=int, default=150)
    args = parser.parse_args()

    img_path = Path(args.image)
    img = imread_safe(img_path)
    if img is None:
        raise FileNotFoundError(f"Khong doc duoc anh: {img_path}")
    out_dir = args.out_dir or (config.REPORT_FIGURES_DIR / f"baocao1_{img_path.stem}")
    saved = generate_all_report_figures(img, out_dir, dpi=args.dpi)
    print(f"Da sinh {len(saved)} hinh minh hoa phong cach Bao cao 1 tai: {out_dir}")


if __name__ == "__main__":
    main()
