"""
features.py
Giai doan C - Trich rut 158 gia tri dac trung tu 1 anh BGR bat ky.

Thu tu 158 chieu:
  0..34    : Bo mau (HSV 27 + 5 nhom mau + Lab a, b, bao hoa S) [35 chieu]
  35..51   : Bo anh sang (do sang tb + 2 tuong phan + 5 vung sang manh + luoi 3x3) [17 chieu]
  52..64   : Bo bo cuc (chan troi vi tri & do ro + ti le bau troi + 2 vien troi + 8 huong canh) [13 chieu]
  65..130  : Bo be mat (mat do & do sac canh + do min + hon loan + LBP 59 + GLCM 3) [66 chieu]
  131..157 : Bo mau 3 dai ngang Tren/Giua/Duoi (3 x [5 nhom mau + L, a, b, S]) [27 chieu]
"""
import cv2
import numpy as np
import skimage.feature

import config


def crop_and_resize_16_9(img_bgr: np.ndarray) -> np.ndarray:
    """Cat giua anh bat ky ve ti le 16:9 roi doi kich thuoc ve 320x180 (Muc 4.2 & 5.3)."""
    h, w = img_bgr.shape[:2]
    if h == config.FRAME_HEIGHT and w == config.FRAME_WIDTH:
        return img_bgr

    cur_ratio = w / float(h)
    if cur_ratio > config.TARGET_ASPECT_RATIO:
        new_w = int(round(h * config.TARGET_ASPECT_RATIO))
        x0 = (w - new_w) // 2
        cropped = img_bgr[:, x0 : x0 + new_w]
    elif cur_ratio < config.TARGET_ASPECT_RATIO:
        new_h = int(round(w / config.TARGET_ASPECT_RATIO))
        y0 = (h - new_h) // 2
        cropped = img_bgr[y0 : y0 + new_h, :]
    else:
        cropped = img_bgr

    return cv2.resize(cropped, (config.FRAME_WIDTH, config.FRAME_HEIGHT))


def extract_spatial_3bands_27(
    frame_bgr: np.ndarray,
    hsv: np.ndarray = None,
    lab: np.ndarray = None,
) -> np.ndarray:
    """
    Trich 27 dac trung mau theo 3 dai ngang (Tren: 0..60, Giua: 60..120, Duoi: 120..180).
    Moi dai gom 9 gia tri:
      - 5 ti le nhom mau (do, cam, vang, luc, lam)
      - 4 gia tri TB chuan hoa [0, 1]: L/100, (a+128)/255, (b+128)/255, S/255
    """
    frame = crop_and_resize_16_9(frame_bgr) if (hsv is None or lab is None) else frame_bgr
    h_img, w_img = frame.shape[:2]
    if hsv is None:
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    if lab is None:
        lab = cv2.cvtColor(frame.astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)

    Hd = hsv[:, :, 0].astype(np.float32) * 2.0
    S = hsv[:, :, 1].astype(np.float32)
    V = hsv[:, :, 2].astype(np.float32)

    cuts = [0, h_img // 3, (2 * h_img) // 3, h_img]
    out = []
    for b in range(3):
        r0, r1 = cuts[b], cuts[b + 1]
        Hb = Hd[r0:r1, :]
        Sb = S[r0:r1, :]
        Vb = V[r0:r1, :]
        Lb = lab[r0:r1, :, :]
        Nb = float((r1 - r0) * w_img)

        valid = (Sb >= config.HSV_S_GRAY) & (Vb >= config.HSV_V_DARK)
        red = float(np.sum(valid & ((Hb >= 345.0) | (Hb < 15.0)))) / Nb
        org = float(np.sum(valid & (Hb >= 15.0) & (Hb < 45.0))) / Nb
        yel = float(np.sum(valid & (Hb >= 45.0) & (Hb < 70.0))) / Nb
        grn = float(np.sum(valid & (Hb >= 70.0) & (Hb < 170.0))) / Nb
        blu = float(np.sum(valid & (Hb >= 170.0) & (Hb < 260.0))) / Nb

        l_m = float(np.clip(np.mean(Lb[:, :, 0]) / 100.0, 0.0, 1.0))
        a_m = float(np.clip((np.mean(Lb[:, :, 1]) + 128.0) / 255.0, 0.0, 1.0))
        b_m = float(np.clip((np.mean(Lb[:, :, 2]) + 128.0) / 255.0, 0.0, 1.0))
        s_m = float(np.clip(np.mean(Sb) / 255.0, 0.0, 1.0))
        out.extend([red, org, yel, grn, blu, l_m, a_m, b_m, s_m])
    return np.array(out, dtype=np.float32)


def extract_features_with_intermediates(
    img_bgr: np.ndarray,
    smoothness_k: float = None,
    use_adjusted_horizon: bool = None,
):
    """
    Trich rut vector 158 gia tri (float32) kem cac anh/mang trung gian
    de phuc vu hieu chinh tham so (Muc 5.4) va ve hinh trung gian phong cach Bao cao 1.
    """
    k_val = config.SMOOTHNESS_K if smoothness_k is None else smoothness_k
    adj_horizon = config.USE_ADJUSTED_HORIZON if use_adjusted_horizon is None else use_adjusted_horizon

    frame = crop_and_resize_16_9(img_bgr)
    h_img, w_img = frame.shape[:2]
    N = float(h_img * w_img)  # 57600

    # 6 anh dan xuat (Chuong 2, bang dau chuong)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray_3 = cv2.GaussianBlur(gray, (3, 3), 0)
    gray_5 = cv2.GaussianBlur(gray, (5, 5), 0)
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(frame.astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)

    H = hsv[:, :, 0].astype(np.float32)
    S = hsv[:, :, 1].astype(np.float32)
    V = hsv[:, :, 2].astype(np.float32)
    Hd = H * 2.0  # [0, 360) do

    # -------------------------------------------------------------------------
    # 1. BO MAU (35 gia tri: chi so 0..34)
    # -------------------------------------------------------------------------
    jH = np.floor(((Hd + 15.0) % 360.0) / 30.0).astype(np.int32)
    jS = np.where(S >= config.HSV_S_HIGH, 1, 0)

    col_idx = np.zeros((h_img, w_img), dtype=np.int32)
    mask_dark = V < config.HSV_V_DARK
    mask_gray = (~mask_dark) & (S < config.HSV_S_GRAY) & (V < config.HSV_V_LIGHT)
    mask_light = (~mask_dark) & (S < config.HSV_S_GRAY) & (V >= config.HSV_V_LIGHT)
    mask_color = (~mask_dark) & (S >= config.HSV_S_GRAY)

    col_idx[mask_dark] = 0
    col_idx[mask_gray] = 1
    col_idx[mask_light] = 2
    col_idx[mask_color] = 3 + 2 * jH[mask_color] + jS[mask_color]
    hsv_hist_27 = (np.bincount(col_idx.ravel(), minlength=27) / N).astype(np.float32)

    color_valid = (S >= config.HSV_S_GRAY) & (V >= config.HSV_V_DARK)
    red_m = color_valid & ((Hd >= 345.0) | (Hd < 15.0))
    orange_m = color_valid & (Hd >= 15.0) & (Hd < 45.0)
    yellow_m = color_valid & (Hd >= 45.0) & (Hd < 70.0)
    green_m = color_valid & (Hd >= 70.0) & (Hd < 170.0)
    blue_m = color_valid & (Hd >= 170.0) & (Hd < 260.0)
    color_ratio_5 = np.array(
        [np.sum(red_m), np.sum(orange_m), np.sum(yellow_m), np.sum(green_m), np.sum(blue_m)],
        dtype=np.float32,
    ) / N

    mean_color_3 = np.array(
        [
            (float(np.mean(lab[:, :, 1])) + 128.0) / 255.0,
            (float(np.mean(lab[:, :, 2])) + 128.0) / 255.0,
            float(np.mean(S)) / 255.0,
        ],
        dtype=np.float32,
    )
    vec_color = np.concatenate([hsv_hist_27, color_ratio_5, mean_color_3])  # 35

    # -------------------------------------------------------------------------
    # 2. BO ANH SANG (17 gia tri: chi so 35..51)
    # -------------------------------------------------------------------------
    mean_bright = float(np.mean(gray)) / 255.0
    sigma = float(np.std(gray))
    c_std = min(1.0, 2.0 * sigma / 255.0)
    p5, p95 = np.percentile(gray, [5, 95])
    c_dyn = float(p95 - p5) / 255.0

    glare_cand = (gray_5 >= config.GLARE_GRAY_THRESH) | (
        (S >= config.GLARE_S_THRESH) & (V >= config.GLARE_V_THRESH)
    )
    k_el5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    glare_opened = cv2.morphologyEx(glare_cand.astype(np.uint8) * 255, cv2.MORPH_OPEN, k_el5)
    num_gl, labels_gl, stats_gl, cens_gl = cv2.connectedComponentsWithStats(glare_opened)

    min_glare_px = int(round(config.GLARE_MIN_AREA_RATIO * N))  # ~115
    glare_mask = np.zeros((h_img, w_img), dtype=np.uint8)
    glare_ring = np.zeros((h_img, w_img), dtype=np.uint8)
    glare_centroid = None
    if num_gl <= 1 or stats_gl[1:, cv2.CC_STAT_AREA].max() < min_glare_px:
        glare_5 = [0.0, 0.5, 0.5, 0.0, 0.0]
    else:
        areas = stats_gl[1:, cv2.CC_STAT_AREA]
        max_idx = 1 + int(np.argmax(areas))
        g_area = float(areas[max_idx - 1]) / N
        cx, cy = cens_gl[max_idx]
        glare_centroid = (float(cx), float(cy))
        g_cx = float(cx + 0.5) / float(w_img)
        g_cy = float(cy + 0.5) / float(h_img)
        glare_mask = (labels_gl == max_idx).astype(np.uint8)

        cnts, _ = cv2.findContours(glare_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        g_circ = 0.0
        if cnts:
            cnt = max(cnts, key=cv2.contourArea)
            A = float(cv2.contourArea(cnt))
            P = float(cv2.arcLength(cnt, True))
            g_circ = min(1.0, (4.0 * np.pi * A) / (P * P + 1e-6))

        dil21 = cv2.dilate(glare_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))
        dil41 = cv2.dilate(glare_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
        ring = (dil21 > 0) & (glare_mask == 0)
        glare_ring = ring.astype(np.uint8)
        far_r = dil41 == 0
        if np.any(ring) and np.any(far_r):
            g_halo = max(0.0, min(1.0, float(np.mean(gray[ring]) - np.mean(gray[far_r])) / 255.0))
        else:
            g_halo = 0.0
        glare_5 = [g_area, g_cx, g_cy, g_circ, g_halo]

    u_grid = np.array(
        [
            float(np.mean(cell)) / 255.0
            for row_blk in np.array_split(gray, 3, axis=0)
            for cell in np.array_split(row_blk, 3, axis=1)
        ],
        dtype=np.float32,
    )
    grid_9 = u_grid - float(np.mean(u_grid))

    vec_light = np.array([mean_bright, c_std, c_dyn] + glare_5 + grid_9.tolist(), dtype=np.float32)  # 17

    # -------------------------------------------------------------------------
    # 3. BO BO CUC (13 gia tri: chi so 52..64)
    # -------------------------------------------------------------------------
    Gx = cv2.Sobel(gray_5, cv2.CV_32F, 1, 0, ksize=3)
    Gy = cv2.Sobel(gray_5, cv2.CV_32F, 0, 1, ksize=3)
    G_mag = cv2.magnitude(Gx, Gy)

    p_profile = np.mean(np.abs(Gy), axis=1)
    p_smooth = np.convolve(p_profile, np.ones(5, dtype=np.float32) / 5.0, mode="same")
    h_start = int(0.1 * h_img)
    h_end = int(0.9 * h_img)
    p_roi = p_smooth[h_start:h_end]
    r_best = h_start + int(np.argmax(p_roi))
    horizon_raw = float(r_best + 0.5) / float(h_img)
    p_max = float(np.max(p_roi))
    p_mean = float(np.mean(p_roi))
    horizon_clarity = (p_max - p_mean) / (p_max + 1e-6)
    horizon_adj = 0.5 + (horizon_raw - 0.5) * horizon_clarity
    horizon_pos = horizon_adj if adj_horizon else horizon_raw

    is_green = (Hd >= 70.0) & (Hd < 170.0) & (S >= config.HSV_S_GRAY)
    if mean_bright < config.SKY_DARK_MEAN_THRESH:
        sky_cand = G_mag < config.SKY_GRAD_DARK_THRESH
    else:
        sky_cand = (G_mag < config.SKY_GRAD_THRESH) & (V >= config.SKY_V_MIN) & (~is_green)

    sky_cand_raw = sky_cand.astype(np.uint8) * 255
    k_morph = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    sky_closed = cv2.morphologyEx(sky_cand_raw, cv2.MORPH_CLOSE, k_morph)
    sky_morph = cv2.morphologyEx(sky_closed, cv2.MORPH_OPEN, k_morph)
    num_sky, sky_labels, sky_stats, _ = cv2.connectedComponentsWithStats(sky_morph)

    min_sky_px = int(round(config.SKY_MIN_AREA_RATIO * N))  # 576
    sky_mask = np.zeros_like(sky_morph)
    for lbl in range(1, num_sky):
        if sky_stats[lbl, cv2.CC_STAT_AREA] >= min_sky_px and np.any(sky_labels[0, :] == lbl):
            sky_mask[sky_labels == lbl] = 255
    sky_ratio = float(np.sum(sky_mask > 0)) / N

    y_depth = np.zeros(w_img, dtype=np.float32)
    if sky_ratio < config.SKY_EDGE_MIN_RATIO:
        roughness = 0.0
        jump_ratio = 0.0
    else:
        for c in range(w_img):
            non_sky = np.where(sky_mask[:, c] == 0)[0]
            y_depth[c] = float(non_sky[0]) if len(non_sky) > 0 else float(h_img)
        diffs = np.abs(np.diff(y_depth / float(h_img)))
        roughness = float(np.mean(diffs))
        jump_ratio = float(np.mean(diffs > config.SKY_JUMP_THRESH))

    m_val = float(np.median(gray_5))
    T_low = max(10.0, 0.67 * m_val)
    T_high = max(30.0, 1.33 * m_val)
    canny = cv2.Canny(gray_5, int(T_low), int(T_high), L2gradient=True)
    edge_pts = canny > 0
    n_edges = int(np.sum(edge_pts))
    edge_density = float(n_edges) / N

    canny_sharp_mask = np.zeros((h_img, w_img), dtype=bool)
    edge_orient_map = np.full((h_img, w_img), -1, dtype=np.int8)
    if n_edges == 0:
        edge_hist_8 = np.ones(8, dtype=np.float32) / 8.0
        edge_sharpness = 0.0
    else:
        angles = cv2.cartToPolar(Gx, Gy, angleInDegrees=True)[1] % 180.0
        edge_k = np.floor(((angles[edge_pts] + 11.25) % 180.0) / 22.5).astype(np.int32)
        edge_orient_map[edge_pts] = edge_k.astype(np.int8)
        h_k = np.bincount(edge_k, weights=G_mag[edge_pts], minlength=8).astype(np.float64)
        tot_h = float(np.sum(h_k))
        if tot_h > 1e-6:
            edge_hist_8 = (h_k / (tot_h + 1e-6)).astype(np.float32)
        else:
            edge_hist_8 = np.ones(8, dtype=np.float32) / 8.0
        canny_sharp_mask = edge_pts & (G_mag >= 2.0 * T_high)
        edge_sharpness = float(np.sum(canny_sharp_mask)) / float(n_edges)

    vec_layout = np.array(
        [horizon_pos, horizon_clarity, sky_ratio, roughness, jump_ratio] + edge_hist_8.tolist(),
        dtype=np.float32,
    )  # 13

    # -------------------------------------------------------------------------
    # 4. BO BE MAT (66 gia tri: chi so 65..130)
    # -------------------------------------------------------------------------
    lap = cv2.Laplacian(gray_3.astype(np.float32) / 255.0, cv2.CV_32F, ksize=1)
    lap_var = float(np.var(lap))
    smoothness = 1.0 / (1.0 + k_val * lap_var)

    hist_gray = np.bincount(gray_3.ravel(), minlength=256).astype(np.float64) / N
    p_pos = hist_gray[hist_gray > 0]
    entropy = float(-np.sum(p_pos * np.log2(p_pos)) / 8.0)

    lbp = skimage.feature.local_binary_pattern(
        gray_3, P=config.LBP_POINTS, R=config.LBP_RADIUS, method="nri_uniform"
    )
    lbp_inner = lbp[config.LBP_RADIUS : -config.LBP_RADIUS, config.LBP_RADIUS : -config.LBP_RADIUS].astype(np.int32)
    lbp_59 = (np.bincount(lbp_inner.ravel(), minlength=59) / float(lbp_inner.size)).astype(np.float32)

    step = 256 // config.GLCM_LEVELS
    Q_glcm = (gray_3 // step).astype(np.uint8)
    P_glcm = skimage.feature.graycomatrix(
        Q_glcm,
        distances=[config.GLCM_DISTANCE],
        angles=[0.0, np.pi / 4.0, np.pi / 2.0, 3.0 * np.pi / 4.0],
        levels=config.GLCM_LEVELS,
        symmetric=True,
        normed=True,
    )
    P_avg = np.mean(P_glcm[:, :, 0, :], axis=2)
    i_idx, j_idx = np.indices((config.GLCM_LEVELS, config.GLCM_LEVELS))
    diff_sq = (i_idx - j_idx) ** 2
    max_diff_sq = float((config.GLCM_LEVELS - 1) ** 2)  # 225.0
    glcm_contrast = float(np.sum(P_avg * diff_sq) / max_diff_sq)
    glcm_homogeneity = float(np.sum(P_avg / (1.0 + diff_sq)))
    glcm_energy = float(np.sqrt(np.sum(P_avg ** 2)))

    vec_surface = np.array(
        [edge_density, edge_sharpness, smoothness, entropy]
        + lbp_59.tolist()
        + [glcm_contrast, glcm_homogeneity, glcm_energy],
        dtype=np.float32,
    )  # 66

    # -------------------------------------------------------------------------
    # 5. BO MAU 3 DAI NGANG (27 gia tri: chi so 131..157)
    # -------------------------------------------------------------------------
    vec_spatial = extract_spatial_3bands_27(frame, hsv=hsv, lab=lab)  # 27

    vec_158 = np.concatenate([vec_color, vec_light, vec_layout, vec_surface, vec_spatial]).astype(np.float32)

    intermediates = {
        "frame": frame,
        "gray": gray,
        "gray_3": gray_3,
        "gray_5": gray_5,
        "hsv": hsv,
        "lab": lab,
        "hsv_col_idx": col_idx,
        "color_group_masks": {
            "red": red_m,
            "orange": orange_m,
            "yellow": yellow_m,
            "green": green_m,
            "blue": blue_m,
        },
        "horizon_profile": p_smooth,
        "horizon_row": r_best,
        "horizon_raw": horizon_raw,
        "horizon_adj": horizon_adj,
        "sky_cand_raw": sky_cand_raw,
        "sky_mask": sky_mask,
        "y_depth": y_depth,
        "canny": canny,
        "canny_sharp_mask": canny_sharp_mask,
        "edge_orient_map": edge_orient_map,
        "glare_opened": glare_opened,
        "glare_mask": glare_mask,
        "glare_ring": glare_ring,
        "glare_centroid": glare_centroid,
        "grid_9": grid_9,
        "lap_abs": np.abs(lap),
        "lap_var": lap_var,
        "lbp_map": lbp.astype(np.uint8),
        "Q_glcm": Q_glcm,
        "P_avg": P_avg,
        "hsv_hist_27": hsv_hist_27,
        "color_ratio_5": color_ratio_5,
        "edge_hist_8": edge_hist_8,
        "lbp_59": lbp_59,
        "glcm_3": (glcm_contrast, glcm_homogeneity, glcm_energy),
        "spatial_27": vec_spatial,
    }
    return vec_158, intermediates


def extract_features(
    img_bgr: np.ndarray,
    smoothness_k: float = None,
    use_adjusted_horizon: bool = None,
) -> np.ndarray:
    """Ham chinh: nhan anh BGR bat ky, tra ve vector 158 so float32."""
    vec_158, _ = extract_features_with_intermediates(
        img_bgr,
        smoothness_k=smoothness_k,
        use_adjusted_horizon=use_adjusted_horizon,
    )
    return vec_158
