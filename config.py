"""
config.py
Tham so chung cho du an BTL CSDL Da phuong tien - Nhom 11.
Moi script doc tham so tu day de bao cao va ma nguon dong bo.
Cap nhat Dot 6:
  - 158 chieu dac trung (131 chieu goc + 27 chieu mau 3 dai ngang Tren/Giua/Duoi)
  - 5 bo dac trung (color, light, layout, surface, spatial)
  - 16 nhom con co thang s_g va trong so w_g rieng (tong = 1.00, moi nhom >= 0.01)
"""
import os
from pathlib import Path

# =============================================================================
# 1. DUONG DAN THU MUC VA TEP
# =============================================================================
PROJECT_DIR = Path(__file__).resolve().parent
WORKSPACE_DIR = PROJECT_DIR.parent
RAW_DATA_DIR = WORKSPACE_DIR / "Data"
SOURCES_CSV = RAW_DATA_DIR / "sources.csv"

# Giai doan A: loc du lieu (nam gon trong btl-csdl-dpt/)
FRAMES_DIR = PROJECT_DIR / "frames"
REVIEW_DIR = PROJECT_DIR / "review"
CLIPS_CSV = PROJECT_DIR / "clips.csv"
CLIPS_CLEAN_CSV = PROJECT_DIR / "clips_clean.csv"
CLIPS_FINAL_CSV = PROJECT_DIR / "clips_final.csv"
CLEAN_DATA_DIR = PROJECT_DIR / "data"

# Giai doan C: trich rut dac trung
KEYFRAMES_CSV = PROJECT_DIR / "keyframes.csv"
FRAME_CACHE_NPZ = PROJECT_DIR / "frame_cache.npz"

# Giai doan D, E, F: SQL, truy van, hinh bao cao
SQL_DIR = PROJECT_DIR / "sql"
QUERIES_DIR = PROJECT_DIR / "queries"
QUERIES_CSV = PROJECT_DIR / "queries.csv"
REPORT_FIGURES_DIR = PROJECT_DIR / "report" / "figures"

# Bo qua thu muc nay khi quet RAW_DATA_DIR
SKIP_FOLDERS = {"480p", "raw"}

# =============================================================================
# 2. CHUAN HOA KHUNG HINH & CHON KHUNG HINH DAI DIEN (Muc 1.4 & 5.2)
# =============================================================================
FRAME_WIDTH = 320
FRAME_HEIGHT = 180
TOTAL_PIXELS = FRAME_WIDTH * FRAME_HEIGHT  # 57600
TARGET_ASPECT_RATIO = 16.0 / 9.0

SAMPLE_START_SEC = 0.5
SAMPLE_STEP_SEC = 1.0
MAX_CANDIDATE_FRAMES = 30

# Hieu chinh thuc nghiem E5 tren LOSO 1.399 clip: TAU=0.20 giam 9.7% keyframe (5551->5010),
# phu sau hon ve cuoi clip (20.29s vs 18.56s) va tang dong thoi LOSO P@5, Top1 va Tap A xSrc.
TAU = 0.20
MAX_KF = 5

# =============================================================================
# 3. NGUONG GAN CO TU DONG GIAI DOAN A (Muc 3.3 & 3.4)
# =============================================================================
MIN_DURATION_SEC = 28.0
MAX_DURATION_SEC = 31.0
EXPECTED_HEIGHT = 480

FLAG_JUMP_MAX = 0.35          # cat_canh: buoc nhay lon nhat >= 0.35
FLAG_MIN_KEYFRAMES = 6        # doi_nhieu: so khung duoc chon >= 6
FLAG_START_END_DIFF = 0.60    # doi_nhieu: sai khac dau cuoi >= 0.60
FLAG_MIN_BRIGHTNESS = 0.03    # toi: do sang trung binh nho nhat < 0.03
FLAG_NEAR_DUP_DIST = 0.05     # gan_trung: khoang cach luoc do TB cung lop < 0.05

REVIEW_FRAME_INDICES = [2, 7, 12, 17, 22, 27]
REVIEW_CLIPS_PER_PAGE = 8
REVIEW_THUMB_W = 240
REVIEW_THUMB_H = 135

# =============================================================================
# 4. THAM SO TRICH RUT 158 DAC TRUNG
# =============================================================================
# Mau HSV 27 o (12 sac do x 2 muc bao hoa + 3 cot vo sac)
HSV_V_DARK = 50
HSV_S_GRAY = 40
HSV_V_LIGHT = 160
HSV_S_HIGH = 130

# Mat na bau troi (Muc 2.3.3)
SKY_GRAD_THRESH = 20.0
SKY_GRAD_DARK_THRESH = 10.0
SKY_DARK_MEAN_THRESH = 0.25
SKY_V_MIN = 80
SKY_MIN_AREA_RATIO = 0.01
SKY_EDGE_MIN_RATIO = 0.02
SKY_JUMP_THRESH = 0.05

# Vi tri chan troi hieu chinh theo do ro (Muc 4.3 & 5.3)
USE_ADJUSTED_HORIZON = True

# Vung sang manh (Muc 2.4.4)
GLARE_GRAY_THRESH = 240
GLARE_S_THRESH = 150
GLARE_V_THRESH = 200
GLARE_MIN_AREA_RATIO = 0.002

# Ket cau (Muc 2.6)
SMOOTHNESS_K = 667.42
LBP_POINTS = 8
LBP_RADIUS = 1
GLCM_LEVELS = 16
GLCM_DISTANCE = 1

# =============================================================================
# 5. CAU HINH CSDL POSTGRESQL + PGVECTOR & CHUAN HOA
# =============================================================================
DB_HOST = os.getenv("PGHOST", "localhost")
DB_PORT = int(os.getenv("PGPORT", "5432"))
DB_NAME = os.getenv("PGDATABASE", "csdl_dpt")
DB_USER = os.getenv("PGUSER", "postgres")
DB_PASSWORD = os.getenv("PGPASSWORD", "dpt")

DB_DSN = f"host={DB_HOST} port={DB_PORT} dbname={DB_NAME} user={DB_USER} password={DB_PASSWORD}"

NORM_MIN_SPREAD = 0.001
SCALE_NUM_PAIRS = 10000
SCALE_RANDOM_SEED = 42
HNSW_EF_SEARCH = 100

# Trong so 16 nhom con da hieu chinh co dieu chuan (moi nhom >= 0.01, tong = 1.00)
# LOSO 1.399: P@5 = 0.3185 (+3.57%), Top1 = 0.3503 (+2.08%), Hit@5 = 0.5969 (+3.22%), Grp = 0.4289 (+3.00%)
# Tap A xSrc: P@5 = 0.3098, Hit@5 = 0.5686 (+1.96%), Grp = 0.4431 (+1.56%)
SUBGROUP_WEIGHTS = {
    "hsv27": 0.13,
    "color5": 0.04,
    "mean_col": 0.05,
    "bright_con": 0.01,
    "glare": 0.01,
    "grid9": 0.08,
    "horizon": 0.05,
    "sky": 0.04,
    "eoh8": 0.12,
    "edge_stat": 0.01,
    "smooth_ent": 0.01,
    "lbp59": 0.19,
    "glcm3": 0.05,
    "band_top": 0.07,
    "band_mid": 0.07,
    "band_bot": 0.07,
}

# Trong so 5 bo (tong cac nhom con trong tung bo, dung cho che do tuy chinh 5 thanh truot)
DEFAULT_WEIGHTS = {
    "color": 0.22,
    "light": 0.10,
    "layout": 0.21,
    "surface": 0.26,
    "spatial": 0.21,
}

# =============================================================================
# 6. SIEU DU LIEU 17 LOP, 5 BO, 16 NHOM CON VA 158 CHIEU DAC TRUNG
# =============================================================================
SCENE_CLASSES = [
    (1, "Antarctica", "Nam Cực", "Băng tuyết và mùa đông"),
    (2, "Aurora", "Cực quang", "Bầu trời đêm"),
    (3, "Autumn", "Mùa thu", "Thảm thực vật dày đặc"),
    (4, "Beach", "Bãi biển", None),
    (5, "Cities", "Thành phố", "Cảnh quan nhân tạo"),
    (6, "Desert", "Sa mạc", None),
    (7, "Field", "Cánh đồng", "Địa hình thảm thực vật"),
    (8, "Hill", "Đồi", "Địa hình thảm thực vật"),
    (9, "Mountain", "Núi", None),
    (10, "Rain Forest", "Rừng mưa nhiệt đới", "Thảm thực vật dày đặc"),
    (11, "Rice Terraces", "Ruộng bậc thang", "Địa hình thảm thực vật"),
    (12, "River", "Sông", None),
    (13, "Road", "Con đường", "Cảnh quan nhân tạo"),
    (14, "Star Night", "Đêm sao", "Bầu trời đêm"),
    (15, "Sunrise", "Bình minh", "Nguồn sáng mạnh trên nền tối"),
    (16, "Volcano", "Núi lửa", "Nguồn sáng mạnh trên nền tối"),
    (17, "Winter Forest", "Rừng mùa đông", "Băng tuyết và mùa đông"),
]

# 5 bo dac trung: (set_name, first_dim, n_dims)
FEATURE_SETS = [
    ("color", 0, 35),
    ("light", 35, 17),
    ("layout", 52, 13),
    ("surface", 65, 66),
    ("spatial", 131, 27),
]

# 16 nhom con tu nhien: (subgroup_name, set_name, first_dim, n_dims)
FEATURE_SUBGROUPS = [
    ("hsv27", "color", 0, 27),
    ("color5", "color", 27, 5),
    ("mean_col", "color", 32, 3),
    ("bright_con", "light", 35, 3),
    ("glare", "light", 38, 5),
    ("grid9", "light", 43, 9),
    ("horizon", "layout", 52, 2),
    ("sky", "layout", 54, 3),
    ("eoh8", "layout", 57, 8),
    ("edge_stat", "surface", 65, 2),
    ("smooth_ent", "surface", 67, 2),
    ("lbp59", "surface", 69, 59),
    ("glcm3", "surface", 128, 3),
    ("band_top", "spatial", 131, 9),
    ("band_mid", "spatial", 140, 9),
    ("band_bot", "spatial", 149, 9),
]

_BAND_SPECS = [
    ("dai_tren", 131),
    ("dai_giua", 140),
    ("dai_duoi", 149),
]
_BAND_FIELDS = ["do", "cam", "vang", "luc", "lam", "l", "a", "b", "s"]

# Danh sach dung thu tu 158 chieu: (dim_index, name, set_name, is_hist)
FEATURE_DIMS = (
    [(i, f"hsv_{i}", "color", True) for i in range(27)]
    + [
        (27, "nhom_do", "color", False),
        (28, "nhom_cam", "color", False),
        (29, "nhom_vang", "color", False),
        (30, "nhom_luc", "color", False),
        (31, "nhom_lam", "color", False),
        (32, "mau_a", "color", False),
        (33, "mau_b", "color", False),
        (34, "mau_bao_hoa", "color", False),
        (35, "do_sang_tb", "light", False),
        (36, "tuong_phan_lech_chuan", "light", False),
        (37, "tuong_phan_dai_dong", "light", False),
        (38, "vung_dien_tich", "light", False),
        (39, "vung_tam_ngang", "light", False),
        (40, "vung_tam_doc", "light", False),
        (41, "vung_do_tron", "light", False),
        (42, "vung_quang", "light", False),
    ]
    + [(43 + i, f"luoi_{i + 1}", "light", False) for i in range(9)]
    + [
        (52, "chan_troi_vi_tri", "layout", False),
        (53, "chan_troi_do_ro", "layout", False),
        (54, "ti_le_bau_troi", "layout", False),
        (55, "vien_troi_gho_ghe", "layout", False),
        (56, "vien_troi_bac_nhay", "layout", False),
    ]
    + [(57 + i, f"huong_{i}", "layout", True) for i in range(8)]
    + [
        (65, "mat_do_canh", "surface", False),
        (66, "do_sac_canh", "surface", False),
        (67, "do_min", "surface", False),
        (68, "hon_loan_muc_xam", "surface", False),
    ]
    + [(69 + i, f"lbp_{i}", "surface", True) for i in range(59)]
    + [
        (128, "glcm_tuong_phan", "surface", False),
        (129, "glcm_dong_nhat", "surface", False),
        (130, "glcm_nang_luong", "surface", False),
    ]
    + [
        (base + j, f"{prefix}_{field}", "spatial", False)
        for prefix, base in _BAND_SPECS
        for j, field in enumerate(_BAND_FIELDS)
    ]
)

N_DIMS = len(FEATURE_DIMS)
N_HIST_DIMS = sum(1 for _, _, _, is_h in FEATURE_DIMS if is_h)
N_SCALAR_DIMS = N_DIMS - N_HIST_DIMS

assert N_DIMS == 158
assert N_HIST_DIMS == 94
assert N_SCALAR_DIMS == 64
assert abs(sum(SUBGROUP_WEIGHTS.values()) - 1.0) < 1e-6
assert abs(sum(DEFAULT_WEIGHTS.values()) - 1.0) < 1e-6
