# Tài liệu phục vụ Báo cáo Phần 2 — Cài đặt Hệ CSDL & Hệ thống Tìm kiếm Video Phong cảnh (Nhóm 11)

*Phạm vi tài liệu: Trình bày trực tiếp phần **cài đặt thực tế** của hệ thống (trích rút đặc trưng 158 chiều, hệ CSDL PostgreSQL + `pgvector`, cơ chế tìm kiếm, kết quả trung gian, đánh giá thực nghiệm và giao diện Demo Web). Mọi số liệu trong tài liệu được trích xuất trực tiếp từ hệ thống đang chạy.*

---

## 1. Tóm tắt phần mở rộng đặc trưng khi cài đặt thực tế

Từ bộ 131 đặc trưng toàn khung ở Phần 1, khi triển khai cài đặt thực tế hệ thống bổ sung thêm một bước **chia khung hình `320×180` thành 3 dải ngang bằng nhau** (dải Trên `0..60`, dải Giữa `60..120`, dải Dưới `120..180`) để giữ lại thông tin phân bố màu theo chiều dọc (bầu trời phía trên, chủ thể ở giữa, mặt đất hoặc mặt nước phía dưới). Mỗi dải trích 9 giá trị (5 tỉ lệ nhóm màu Đỏ/Cam/Vàng/Lục/Lam và 4 trung bình chuẩn hóa $L', a', b', S'$), bổ sung **27 chiều mới** vào cuối vector:

- **Tổng số chiều đặc trưng**: tăng từ `131` lên **`158` chiều** (giữ nguyên toàn bộ thứ tự chiều `0..130`, nối thêm chiều `131..157`).
- **Phân loại theo kiểu giá trị**: **`94` chiều lược đồ** (HSV 27, hướng cạnh 8, LBP 59 — tổng mỗi lược đồ bằng 1) và **`64` chiều vô hướng** (37 chiều cũ + 27 chiều màu 3 dải — được chuẩn hóa theo phân vị 1 và 99 về `[0, 1]`).
- **Tổ chức theo 5 bộ và 16 nhóm con**:
  - 5 bộ đặc trưng: `color` (`35`), `light` (`17`), `layout` (`13`), `surface` (`66`), `spatial` (`27`).
  - 16 nhóm con tự nhiên (mỗi nhóm có thang chuẩn hóa $s_g$ và trọng số $w_g$ riêng, tổng $\sum w_g = 1{,}00$) để tránh nhóm nhiều chiều lấn át nhóm ít chiều và phản ánh đúng độ phân biệt của từng nhóm đặc trưng.

---

## 2. Chương 3: Cài đặt Trích rút Đặc trưng & Hệ Cơ sở Dữ liệu

### 2.1 Kiến trúc ba tầng và môi trường cài đặt

Hệ CSDL đa phương tiện được tổ chức theo mô hình 3 tầng:
1. **Tầng dữ liệu thô**: Tệp video `.mp4` (480p, ~30 giây, H.264, không âm thanh) lưu theo từng lớp trong thư mục `data/<Lớp>/` (tổng 1.399 video CSDL) và ảnh khung hình đại diện `.jpg` (`320×180`) trong `frames/<Lớp>/<clip>/`.
2. **Tầng đặc trưng**: Vector số `158` chiều lưu trực tiếp trong PostgreSQL bằng kiểu dữ liệu `vector(n)` của mở rộng `pgvector`.
3. **Tầng siêu dữ liệu**: Thông tin lớp cảnh, nhóm dễ nhầm, video nguồn YouTube, thông số kỹ thuật video, bảng mô tả chiều/nhóm/bộ đặc trưng và tham số chuẩn hóa (`p01`, `p99`, `scale`, `weight`).

**Môi trường triển khai thực tế**:

| Thành phần | Công cụ / Thư viện | Phiên bản | Vai trò |
| :--- | :--- | :--- | :--- |
| Hệ quản trị CSDL | PostgreSQL + `pgvector` (Docker `csdl-dpt`) | PG `17` / `pgvector 0.8.7` | Lưu 9 bảng, kiểu `vector(n)`, toán tử L1 `<+>`, chỉ mục HNSW |
| Ngôn ngữ xử lý | Python (`.venv`) | `3.12.7` | Cài đặt toàn bộ đường ống trích rút, nạp, truy vấn, đánh giá |
| Xử lý ảnh & video | `opencv-python` + `scikit-image` + `numpy` | `5.1.0.95` / `0.26.0` / `2.5.5` | Cắt 16:9, trích 158 đặc trưng (HSV, Lab, Canny, LBP, GLCM, 3 dải) |
| Kết nối CSDL | `psycopg2-binary` + `pgvector` (Python) | `2.9.13` / `0.5.1` | Kết nối pool đa luồng, ánh xạ trực tiếp mảng NumPy ↔ `vector` |
| Trực quan hóa | `matplotlib` | `3.11.2` | Sinh 17 biểu đồ đặc trưng & các biểu đồ đánh giá |
| Giao diện Demo | `starlette` + `uvicorn` (chính), `streamlit` (dự phòng) | `1.10.0` / `0.55.0` / `1.67.0` | Ứng dụng Web động tìm kiếm, phát video, xem các bước & tải biểu đồ |

Lệnh khởi chạy container PostgreSQL + `pgvector`:

```powershell
docker run -d --name csdl-dpt -e POSTGRES_PASSWORD=dpt -p 5432:5432 pgvector/pgvector:pg17
```

### 2.2 Cài đặt mô-đun trích rút đặc trưng (`keyframes.py`, `features.py`, `extract_all.py`)

Toàn bộ tham số trích rút được khóa tập trung trong tệp `config.py` để mã nguồn và báo cáo khớp tuyệt đối:

- **Chọn khung hình đại diện (`keyframes.py`)**: Lấy mẫu 30 khung/clip tại các thời điểm `0,5s; 1,5s; …; 29,5s` ở kích thước `320×180`. So sai khác độ giao lược đồ HSV 27 ô chia đều (`3×3×3`) với khung mốc; giữ khung mới khi sai khác $\ge \tau = 0{,}20$, giới hạn tối đa `MAX_KF = 5` khung/video. Kết quả trên 1.399 video CSDL thu được **5.010 keyframe** (trung bình **3,58 khung/video**).
- **Trích rút 158 đặc trưng (`features.py`)**: Mọi khung hình CSDL và ảnh truy vấn đều đi qua cùng hàm `extract_features_with_intermediates(img_bgr)`:
  1. Cắt giữa về đúng tỉ lệ `16:9` (ảnh rộng hơn cắt đều 2 bên, ảnh cao hơn cắt đều trên/dưới), đổi kích thước về `320×180`.
  2. Sinh 6 ảnh dẫn xuất: khung màu BGR, ảnh xám, ảnh xám mờ Gauss `3×3`, ảnh xám mờ Gauss `5×5`, không gian HSV và không gian Lab.
  3. Trích 158 giá trị theo đúng thứ tự 5 bộ và 16 nhóm con:

| Bộ | Nhóm con (`subgroup_name`) | Chỉ số | Số chiều | Loại | Mô tả nội dung cài đặt |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `color` (35) | `hsv27` | `0..26` | 27 | Lược đồ | 3 cột vô sắc + 12 sắc độ × 2 mức bão hòa (`S: 40, 130`; `V: 50, 160`) |
| | `color5` | `27..31` | 5 | Vô hướng | Tỉ lệ 5 nhóm màu: Đỏ, Cam, Vàng, Lục, Lam |
| | `mean_col` | `32..34` | 3 | Vô hướng | Trung bình chuẩn hóa Lab `a'`, `b'` và bão hòa `S'` |
| `light` (17) | `bright_con` | `35..37` | 3 | Vô hướng | Độ sáng TB, tương phản độ lệch chuẩn, tương phản dải động `p95 - p5` |
| | `glare` | `38..42` | 5 | Vô hướng | Vùng sáng mạnh: diện tích, tâm ngang, tâm dọc, độ tròn, quầng sáng |
| | `grid9` | `43..51` | 9 | Vô hướng | Độ sáng lưới `3×3` đã trừ trung bình khung |
| `layout` (13) | `horizon` | `52..53` | 2 | Vô hướng | Vị trí chân trời đã hiệu chỉnh theo độ rõ ($y'_h$) và độ rõ ($c_h$) |
| | `sky` | `54..56` | 3 | Vô hướng | Tỉ lệ bầu trời (`SKY_GRAD_THRESH = 20`), độ gồ ghề & tỉ lệ bậc nhảy viền trời |
| | `eoh8` | `57..64` | 8 | Lược đồ | Biểu đồ hướng cạnh 8 góc có trọng số độ lớn gradient |
| `surface` (66) | `edge_stat` | `65..66` | 2 | Vô hướng | Mật độ cạnh Canny và độ sắc cạnh ($G \ge 2 T_{\text{high}}$) |
| | `smooth_ent` | `67..68` | 2 | Vô hướng | Độ mịn Laplace ($K = 667{,}42$) và độ hỗn loạn mức xám (Entropy/8) |
| | `lbp59` | `69..127` | 59 | Lược đồ | LBP `nri_uniform` (`P = 8, R = 1`) trên ảnh xám mờ `3×3` |
| | `glcm3` | `128..130` | 3 | Vô hướng | GLCM 16 mức, trung bình 4 góc: tương phản, đồng nhất, năng lượng |
| `spatial` (27) | `band_top` | `131..139` | 9 | Vô hướng | Dải Trên (`0..60`): 5 nhóm màu + `L'`, `a'`, `b'`, `S'` |
| | `band_mid` | `140..148` | 9 | Vô hướng | Dải Giữa (`60..120`): 5 nhóm màu + `L'`, `a'`, `b'`, `S'` |
| | `band_bot` | `149..157` | 9 | Vô hướng | Dải Dưới (`120..180`): 5 nhóm màu + `L'`, `a'`, `b'`, `S'` |

- **Tệp đệm đặc trưng (`extract_all.py`)**: Lưu toàn bộ 42.535 khung ứng viên (30 khung/clip) × 158 chiều vào `frame_cache.npz` (kiểm tra hợp lệ: `0` giá trị NaN/Inf, sai số tổng 3 lược đồ $\le 1{,}79 \times 10^{-7}$). Hỗ trợ cờ `--append-spatial` chạy đa luồng (8 luồng, mất `105,9` giây cho toàn bộ 42.535 khung) để bổ sung 27 chiều mới mà không cần tính lại LBP/GLCM.

### 2.3 Thiết kế lược đồ CSDL 9 bảng (`sql/01_schema.sql`)

CSDL `csdl_dpt` gồm **9 bảng** chia thành 3 nhóm: dữ liệu media (`scene_class`, `source_video`, `video`, `keyframe`), siêu dữ liệu đặc trưng & chuẩn hóa (`feature_set`, `feature_subgroup`, `feature_dim`), và đánh giá (`query_image`, `query_result`).

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE scene_class (
    class_id    SMALLINT PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    name_vi     TEXT NOT NULL,
    group_name  TEXT
);

CREATE TABLE source_video (
    source_id   TEXT PRIMARY KEY,
    url         TEXT NOT NULL
);

CREATE TABLE video (
    video_id    SERIAL PRIMARY KEY,
    class_id    SMALLINT NOT NULL REFERENCES scene_class(class_id),
    source_id   TEXT NOT NULL REFERENCES source_video(source_id),
    clip_no     SMALLINT NOT NULL,
    file_path   TEXT NOT NULL UNIQUE,
    duration    REAL,
    width       INT,
    height      INT,
    fps         REAL,
    n_keyframes SMALLINT
);

CREATE TABLE keyframe (
    keyframe_id SERIAL PRIMARY KEY,
    video_id    INT NOT NULL REFERENCES video(video_id) ON DELETE CASCADE,
    time_sec    REAL NOT NULL,
    image_path  TEXT NOT NULL,
    f_raw       vector(158) NOT NULL,
    f_color     vector(35),
    f_light     vector(17),
    f_layout    vector(13),
    f_surface   vector(66),
    f_spatial   vector(27),
    f_all       vector(158),
    UNIQUE (video_id, time_sec)
);

CREATE TABLE feature_set (
    set_name    TEXT PRIMARY KEY,
    first_dim   SMALLINT NOT NULL,
    n_dims      SMALLINT NOT NULL,
    scale       REAL,
    weight      REAL
);

CREATE TABLE feature_subgroup (
    subgroup_name TEXT PRIMARY KEY,
    set_name      TEXT NOT NULL REFERENCES feature_set(set_name),
    first_dim     SMALLINT NOT NULL,
    n_dims        SMALLINT NOT NULL,
    scale         REAL,
    weight        REAL
);

CREATE TABLE feature_dim (
    dim_index   SMALLINT PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    set_name    TEXT NOT NULL REFERENCES feature_set(set_name),
    is_hist     BOOLEAN NOT NULL,
    p01         REAL,
    p99         REAL
);

CREATE TABLE query_image (
    query_id    SERIAL PRIMARY KEY,
    class_id    SMALLINT NOT NULL REFERENCES scene_class(class_id),
    query_set   TEXT NOT NULL CHECK (query_set IN ('A', 'B')),
    source_id   TEXT REFERENCES source_video(source_id),
    file_path   TEXT NOT NULL UNIQUE,
    f_raw       vector(158)
);

CREATE TABLE query_result (
    query_id    INT REFERENCES query_image(query_id) ON DELETE CASCADE,
    config      TEXT,
    rank_no     SMALLINT,
    video_id    INT REFERENCES video(video_id) ON DELETE CASCADE,
    dist        REAL,
    PRIMARY KEY (query_id, config, rank_no)
);
```

**Ý nghĩa thiết kế**:
- Tách `keyframe` khỏi `video` theo quan hệ `1–n` (mỗi video có 1–5 khung hình đại diện).
- Giữ `f_raw` (158 chiều gốc) để thay đổi chuẩn hóa hoặc trọng số không phải trích rút lại video; tách 5 cột `f_color`..`f_spatial` để hỗ trợ truy vấn riêng từng bộ hoặc chỉnh trọng số động trong Demo; lưu `f_all` (158 chiều đã nhân $w_g/s_g$) để truy vấn L1 một bước bằng toán tử `<+>`.
- Lưu toàn bộ phân vị (`feature_dim`), thang 5 bộ (`feature_set`) và thang/trọng số 16 nhóm con (`feature_subgroup`) ngay trong CSDL để ảnh truy vấn dùng đúng cùng bộ tham số.

### 2.4 Quy trình nạp, chuẩn hóa, tính thang và dựng chỉ mục (`load_db.py`, `build_index.py`)

1. **`load_db.py --reset`**: Tạo lại 9 bảng, hàm SQL, nạp 17 lớp `scene_class`, 39 nguồn `source_video`, 5 `feature_set`, 16 `feature_subgroup`, 158 `feature_dim`, 1.399 `video`, 5.010 `keyframe.f_raw` và 51 ảnh truy vấn `query_image`.
2. **`build_index.py`** thực hiện 5 bước tự động:
   - Tính phân vị 1 ($\varphi_1$) và phân vị 99 ($\varphi_{99}$) cho 64 chiều vô hướng trên toàn bộ 5.010 keyframe (giữ nguyên `0..1` cho 94 chiều lược đồ; áp quy tắc suy biến nếu $\varphi_{99} - \varphi_1 < 0{,}001$) → lưu vào `feature_dim`.
   - Chuẩn hóa $x' = \min\left(1, \max\left(0, \frac{x - \varphi_1}{\varphi_{99} - \varphi_1}\right)\right)$, tách ghi vào 5 cột `f_color`, `f_light`, `f_layout`, `f_surface`, `f_spatial`.
   - Lấy mẫu 10.000 cặp khung hình khác video (`seed = 42`), tính khoảng cách L1 trung bình làm thang chuẩn hóa $s_b$ cho 5 bộ (`feature_set`) và $s_g$ cho 16 nhóm con (`feature_subgroup`).
   - Dựng vector gộp `f_all` 158 chiều theo 16 nhóm con:
     $$x_{\text{all}} = \left[ \frac{w_1}{s_1} x^{(1)},\ \frac{w_2}{s_2} x^{(2)},\ \ldots,\ \frac{w_{16}}{s_{16}} x^{(16)} \right]$$
   - Chạy `sql/03_index.sql` tạo chỉ mục khóa ngoại (`idx_video_class_id`, `idx_video_source_id`, `idx_keyframe_video_id`) và chỉ mục đồ thị **HNSW** cho khoảng cách L1:
     ```sql
     CREATE INDEX keyframe_f_all_hnsw ON keyframe USING hnsw (f_all vector_l1_ops);
     ```

**Thống kê CSDL thực tế sau khi nạp (`report/tables/table_3_3_db_stats.csv`)**:

| Hạng mục | Giá trị thực tế |
| :--- | :--- |
| Tổng số video trong CSDL / số lớp / số video nguồn | **1.399** video / **17** lớp / **39** nguồn (2–3 nguồn/lớp) |
| Tổng số keyframe / trung bình mỗi video | **5.010** keyframe / **3,58** khung/video |
| Phân bố số keyframe mỗi video (1 / 2 / 3 / 4 / 5 khung) | `158` / `205` / `256` / `226` / `554` |
| Dung lượng CSDL trong PostgreSQL / tệp sao lưu `pg_dump` | **38 MB** / **24,83 MB** (`csdl_dpt_dump.sql`) |
| Thang $s_b$ của 5 bộ (`color / light / layout / surface / spatial`) | `3,1462` / `3,9312` / `1,7567` / `2,1701` / `5,7385` |
| Thời gian trích rút trung bình 158 đặc trưng / 1 ảnh | **21,25 ms** (trung vị **15,28 ms**) |

**Bảng thang $s_g$ và trọng số $w_g$ của 16 nhóm con trong `feature_subgroup`**:

| Nhóm con | Thuộc bộ | Chỉ số | Số chiều | Thang $s_g$ | Trọng số $w_g$ | Hệ số $w_g / s_g$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `hsv27` | `color` | `0..26` | 27 | 1,4561 | 0,13 | 0,0893 |
| `color5` | `color` | `27..31` | 5 | 1,0188 | 0,04 | 0,0393 |
| `mean_col` | `color` | `32..34` | 3 | 0,6713 | 0,05 | 0,0745 |
| `bright_con` | `light` | `35..37` | 3 | 0,8052 | 0,01 | 0,0124 |
| `glare` | `light` | `38..42` | 5 | 1,0500 | 0,01 | 0,0095 |
| `grid9` | `light` | `43..51` | 9 | 2,0760 | 0,08 | 0,0385 |
| `horizon` | `layout` | `52..53` | 2 | 0,5315 | 0,05 | 0,0941 |
| `sky` | `layout` | `54..56` | 3 | 0,6135 | 0,04 | 0,0652 |
| `eoh8` | `layout` | `57..64` | 8 | 0,6116 | 0,12 | 0,1962 |
| `edge_stat` | `surface` | `65..66` | 2 | 0,4716 | 0,01 | 0,0212 |
| `smooth_ent` | `surface` | `67..68` | 2 | 0,5124 | 0,01 | 0,0195 |
| `lbp59` | `surface` | `69..127` | 59 | 0,5005 | 0,19 | 0,3796 |
| `glcm3` | `surface` | `128..130` | 3 | 0,6857 | 0,05 | 0,0729 |
| `band_top` | `spatial` | `131..139` | 9 | 1,8194 | 0,07 | 0,0385 |
| `band_mid` | `spatial` | `140..148` | 9 | 1,9901 | 0,07 | 0,0352 |
| `band_bot` | `spatial` | `149..157` | 9 | 1,9290 | 0,07 | 0,0363 |

**Kết quả 6/6 kiểm tra tính toàn vẹn CSDL (`build_index.py`)**:
1. `video = 1.399` ($\ge 500$), lớp ít nhất `Road = 62` ($\ge 30$) → **ĐẠT**.
2. Số video lệch số keyframe (`1..5` hoặc khác `n_keyframes`): `0` → **ĐẠT**.
3. Số dòng `keyframe` bị `NULL` vector (cả 7 cột vector): `0` → **ĐẠT**.
4. `feature_dim = 158/158`, số chiều lược đồ `94/94`, mọi chiều có `p99 > p01` (`158/158`) → **ĐẠT**.
5. Tự truy vấn 20 khung hình ngẫu nhiên bằng chính `f_all`: **20/20** đứng Top 1 với khoảng cách `dist = 0` → **ĐẠT**.
6. Tổng trọng số 5 bộ = `1,0000`, tổng trọng số 16 nhóm con = `1,0000`; trung bình `L1 / s` trên 2.000 cặp ngẫu nhiên mới nằm gọn trong `[0,9; 1,1]` ở cả 5 bộ (`1,0018..1,0240`) và toàn bộ 16 nhóm con (`0` nhóm lệch) → **ĐẠT**.

### 2.5 Cơ chế tìm kiếm video bằng hàm SQL (`sql/02_functions.sql`)

Với độ đo L1 (`<+>` trong `pgvector`), khoảng cách giữa ảnh truy vấn $Q$ và khung hình $K$ là:

$$D(Q, K) = \sum_{g=1}^{16} w_g \frac{d_1\!\left(x^{(g)}(Q), x^{(g)}(K)\right)}{s_g} = d_1\!\left(x_{\text{all}}(Q), x_{\text{all}}(K)\right)$$

Khoảng cách từ $Q$ tới video $V$ lấy theo khung hình đại diện gần nhất, rồi quy đổi sang độ tương đồng $S \in (0, 1]$:

$$D(Q, V) = \min_{K_j \in V} D(Q, K_j), \qquad S(Q, V) = \frac{1}{1 + D(Q, V)}$$

Hàm SQL `search_videos` thực thi toàn bộ phép so khớp và gom về video trực tiếp trong PostgreSQL:

```sql
CREATE OR REPLACE FUNCTION search_videos(q vector(158), top_k int DEFAULT 5)
RETURNS TABLE (
    video_id int, class_name text, file_path text,
    keyframe_id int, time_sec real, dist double precision
)
LANGUAGE sql STABLE AS $$
    SELECT v.video_id, c.name, v.file_path, b.keyframe_id, b.time_sec, b.dist
    FROM (
        SELECT DISTINCT ON (kf.video_id)
               kf.video_id, kf.keyframe_id, kf.time_sec, kf.f_all <+> q AS dist
        FROM keyframe kf
        ORDER BY kf.video_id, kf.f_all <+> q
    ) b
    JOIN video v ON v.video_id = b.video_id
    JOIN scene_class c ON c.class_id = v.class_id
    ORDER BY b.dist, v.video_id
    LIMIT top_k;
$$;
```

Ngoài ra, hệ thống cài đặt hàm `search_videos_weighted(q_color, ..., q_spatial, w_color, ..., s_spatial, top_k)` để hỗ trợ truy vấn riêng từng bộ hoặc chỉnh trọng số 5 bộ động trên giao diện Demo mà không cần dựng lại cột `f_all`.

---

## 3. Chương 4: Kiến trúc & Quy trình Cài đặt Hệ thống Tìm kiếm

Hệ thống gồm **2 luồng xử lý, 11 khối** dùng chung mô-đun trích rút `features.py` và bộ tham số chuẩn hóa trong PostgreSQL:

| Khối | Luồng | Chức năng cài đặt | Đầu vào → Đầu ra | Tệp mã nguồn |
| :--- | :---: | :--- | :--- | :--- |
| `N1` | Nạp | Thu thập, kiểm tra tự động & chọn lọc tập sạch 1.399 CSDL + 51 Tập A | Video nguồn → `clips_final.csv`, `data/<Lớp>/*.mp4` | `check_clips.py`, `split_dataset.py` |
| `N2` | Nạp | Lấy mẫu 30 khung/clip ở `320×180` | Clip `.mp4` → `frames/<Lớp>/<clip>/t00..t29.jpg` | `check_clips.py` (OpenCV) |
| `N3` | Nạp | Chọn 1–5 keyframe theo độ giao HSV 27 ô ($\tau = 0{,}20$) | 30 khung → `keyframes.csv` (5.010 khung CSDL) | `keyframes.py` |
| `N4` | Nạp | Trích rút 158 đặc trưng (5 bộ, 16 nhóm con) | Khung `320×180` → `frame_cache.npz` (`42.535 × 158`) | `features.py`, `extract_all.py` |
| `N5` | Nạp | Nạp siêu dữ liệu và vector thô `f_raw` vào 9 bảng | CSV + `.npz` → PostgreSQL `csdl_dpt` | `load_db.py` |
| `N6` | Nạp | Chuẩn hóa phân vị 1–99, tính $s_b, s_g$, tạo `f_all`, dựng HNSW | `f_raw` → `f_color..f_spatial`, `f_all`, chỉ mục HNSW | `build_index.py` |
| `T1` | Truy vấn | Đọc ảnh bất kỳ, cắt giữa `16:9`, đổi về `320×180` | Ảnh `.jpg/.png` → Khung `320×180` | `features.py` |
| `T2` | Truy vấn | Trích 158 giá trị gốc (dùng chung hàm với `N4`) | Khung `320×180` → `f_raw` (158 số) | `features.py` |
| `T3` | Truy vấn | Đọc `feature_dim`, `feature_subgroup`; chuẩn hóa & nhân $w_g/s_g$ | `f_raw` + tham số DB → `q_all` (158 số) | `search.py` |
| `T4` | Truy vấn | Gọi `search_videos(q_all, 5)` so khớp L1 `<+>` và gom `min` theo video | `q_all` → 5 video gần nhất kèm `keyframe_id`, `dist` | `sql/02_functions.sql` |
| `T5` | Truy vấn | Quy đổi $S = 1/(1+D)$, trả kết quả + biểu đồ giải thích | Kết quả SQL → CLI / Giao diện Web | `search.py`, `web_app.py` |

**Ví dụ thời gian xử lý thực tế cho 1 truy vấn**: `T1 + T2` ≈ `15–21 ms` (trích 158 chiều), `T3 + T4 + T5` ≈ `3,7–6,4 ms` (truy vấn SQL + trả kết quả JSON) → tổng độ trễ dưới **30 ms/ảnh**.

---

## 4. Chương 5: Cài đặt Xuất Kết quả Trung gian & 17 Biểu đồ Minh họa

Hai script `visualize_features.py` và `explain_query.py` tạo trọn bộ **17 biểu đồ đặc trưng** (đồng nhất phong cách hình minh họa Báo cáo 1) cùng **4 bảng số liệu & 2 lưới ảnh truy vấn** cho bất kỳ ảnh đầu vào nào:

- **17 hình trực quan hóa bước `T1`–`T2`**:
  - `2_1_anh_dan_xuat.png` (8 kênh: màu, xám, mờ 3×3, mờ 5×5, H, S, V, Lab a).
  - `2_2_2_luoc_do_mau_hsv.png` (bản đồ gán 27 ô + biểu đồ 27 cột tô màu HSV thật), `2_2_3_ti_le_nam_nhom_mau.png`, `2_2_4_mau_trung_binh.png` (scatter Lab `a–b` + sao trung bình), **`2_2_5_mau_3_dai_ngang.png`** (chia 3 dải Trên/Giữa/Dưới + biểu đồ 9 chỉ số/dải).
  - `2_3_2_chan_troi.png` (đường chân trời + đồ thị hồ sơ `p(r)`), `2_3_3_ti_le_bau_troi.png`, `2_3_4_do_sang_luoi_3x3.png` (heatmap `RdBu_r`).
  - `2_4_2_do_sang_va_tuong_phan.png`, `2_4_4_vung_sang_manh.png` (vùng chói + vành quầng + tâm `+`).
  - `2_5_cac_dac_trung_canh.png` (Canny cạnh sắc + 8 hướng + hoa hướng cực), `2_5_5_duong_vien_troi.png`.
  - `2_6_2_do_min_be_mat.png` (Laplace `inferno` + đường cong log-sigmoid $K = 667{,}42$), `2_6_3_do_hon_loan_muc_xam.png`, `2_6_4_mau_nhi_phan_cuc_bo.png`, `2_6_5_ma_tran_dong_xuat_hien.png`.
  - **`2_7_bo_gop_158.png`** (toàn bộ vector 158 chiều phân màu theo 5 bộ).
- **Bảng và lưới truy vấn bước `T3`–`T5`**: `B1_chuan_hoa_64.csv`, `B2_nam_bo.csv`, `B2b_16_nhom_con.csv`, `B3_top10_khung.csv`, `H8_top10_khung.png`, `B4_top5_video.csv`, `H9_top5_video.png`.
- Bộ ví dụ đầy đủ đã xuất sẵn tại: `btl-csdl-dpt/report/figures/demo_autumn/`.

---

## 5. Chương 6: Kết quả Thực nghiệm & Đánh giá (`evaluate.py`, `benchmark_opt13.py`)

Toàn bộ kết quả dưới đây chạy ONLINE trực tiếp trên CSDL PostgreSQL (`1.399` video, `5.010` keyframe), khớp **51/51 (100% Top 5)** giữa NumPy và hàm SQL `search_videos` (`sai số max = 1,19e-07`):

### 5.1 Hiệu quả mở rộng 158 chiều + trọng số 16 nhóm con (LOSO 1.399 clip & Tập A khác nguồn)

| Cấu hình | LOSO P@5 | LOSO Top1 | LOSO Hit@5 | LOSO Nhóm | Tập A xSrc P@5 | Tập A xSrc Hit@5 | Tập A xSrc Nhóm |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 131 chiều, 4 bộ (0,35/0,10/0,25/0,30) | 0,2828 | 0,3295 | 0,5647 | 0,3989 | 0,3098 | 0,5490 | 0,4275 |
| 158 chiều, 5 bộ đều (0,20 mỗi bộ) | 0,2869 | 0,3188 | 0,5704 | 0,4119 | 0,3137 | 0,5294 | 0,4235 |
| **158 chiều + 16 nhóm con (đang chạy)** | **0,3185** | **0,3503** | **0,5969** | **0,4289** | **0,3098** | **0,5686** | **0,4431** |

### 5.2 So sánh từng bộ đặc trưng (`E1` — `table_6_2_e1_feature_sets.csv`)

| Cấu hình | Tập A P@5 | Tập A xSrc P@5 | Tập A xSrc Top1 | Tập A xSrc Hit@5 | Tập A xSrc Nhóm |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Riêng `color` (35) | 0,6000 | 0,1922 | 0,2549 | 0,4902 | 0,3529 |
| Riêng `light` (17) | 0,3059 | 0,0314 | 0,0196 | 0,1373 | 0,1373 |
| Riêng `layout` (13) | 0,2941 | 0,0863 | 0,0392 | 0,2745 | 0,1686 |
| Riêng `surface` (66) | 0,4314 | 0,1294 | 0,1373 | 0,2549 | 0,2588 |
| **Riêng `spatial` (27 — màu 3 dải)** | **0,5922** | **0,1843** | **0,1765** | **0,3922** | **0,3843** |
| Gộp 5 bộ đều (`all_equal`) | 0,7451 | 0,3137 | 0,2941 | 0,5294 | 0,4235 |
| **Gộp tối ưu 16 nhóm con (`all_active`)** | **0,7333** | **0,3098** | **0,2941** | **0,5686** | **0,4431** |

Nhận xét nổi bật: Chỉ với 27 chiều, bộ `spatial` đạt `A_xSrc Nhóm = 0,3843` (cao nhất trong 5 bộ đơn lẻ), và khi gộp với 16 nhóm con cho **P@5 gấp 5,3× ngẫu nhiên (~0,059)**, `Hit@5 = 56,86%` và `P@5 theo nhóm = 44,31%`.

### 5.3 Benchmark tốc độ & Chỉ mục HNSW (`E7` — `table_6_8_e7_benchmark.csv`, 100 lần `EXPLAIN ANALYZE`)

| Phép đo | Trung bình | Trung vị | P95 / Min |
| :--- | :---: | :---: | :---: |
| Trích rút 158 đặc trưng / 1 ảnh (ms) | 21,25 | 15,28 | 25,98 |
| Hàm `search_videos` Top 5 (quét tuần tự + `DISTINCT ON`, ms) | 3,68 | 3,61 | 4,37 |
| Top 50 keyframe — Quét tuần tự (ms) | 1,68 | 1,63 | 2,18 |
| Top 50 keyframe — Chỉ mục HNSW (`ef_search = 100`, ms) | **0,35** | **0,32** | **0,48** |
| `Recall@50` giữa HNSW và quét tuần tự | **0,9992** | **1,0000** | 0,9600 |

Các bảng chi tiết khác đã xuất sẵn trong `btl-csdl-dpt/report/tables/`: `table_6_3` (P@5 theo 17 lớp), `table_6_4` (E2 dò lưới 1.001 tổ hợp 5 bộ), `table_6_5` (E3–E4 chuẩn hóa & L1/L2/Cosine), `table_6_6` (E5 ảnh hưởng $\tau$ và `MAX_KF`), `table_6_7` (E6 3 tham số đặc trưng trên 6.847 ảnh), kèm 4 biểu đồ `H1_4`, `H6_1`, `H6_2`, `H6_3` trong `report/figures/`.

---

## 6. Chương 7: Cài đặt Giao diện Demo Web (`web_app.py`)

Ứng dụng Web động cài đặt bằng **Starlette + Uvicorn** (`web_app.py` + `web/index.html`, `styles.css`, `app.js`), kết nối trực tiếp PostgreSQL qua `ThreadedConnectionPool` và hỗ trợ streaming video `HTTP 206 Range`:

- **Hai trang chính**:
  1. **`Tìm kiếm`**: Tải ảnh bất kỳ (kéo thả hoặc chọn tệp), đổi chế độ (`Gộp tối ưu`, riêng từng bộ trong 5 bộ kể cả `Màu 3 dải`, hoặc `Tùy chỉnh` với 5 thanh trượt trọng số).
  2. **`Kho video`**: Duyệt 1.399 video theo 17 lớp, 6 nhóm dễ nhầm, tìm theo tên clip/nguồn YouTube, phát video và bấm **`Tìm`** trực tiếp từ bất kỳ keyframe nào.
- **Hai chế độ hiển thị trong `Tìm kiếm`**:
  - **`Xem bình thường`**: Ảnh đầu vào kèm thanh chỉ số, phía dưới là **Frame khớp & Video** căn đối xứng 16:9 (có nút `Tới X.Xs` tua tới đúng giây khớp), tự động bật cảnh báo đỏ khi ảnh ngoài chủ đề ($S_1 < 0{,}56$).
  - **`Xem các bước`**: Chuyển đồng thời cả **Ảnh đầu vào** lẫn **Frame khớp** thành lưới 6 ảnh trung gian (`T1a`–`T2d`: cắt 16:9, mặt nạ trời, chân trời & viền trời, cạnh Canny, vùng sáng & lưới 3×3) để đối chiếu trực quan ngay cạnh nhau.
- **Cột phải cố định (`sticky`)**: Danh sách gọn **`Top 5 tương đồng`** (có nút **`Copy`** tên clip) và thẻ **`Thông tin video`** bật ngay bên dưới khi bấm chọn từng video trong Top 5.
- **Khung `Thông tin chi tiết` (8 tab tương tác)**:
  - `Tổng quan` (Top 5 đặc trưng giống nhất / khác nhau nhất, bảng so sánh 12 chỉ số, dải keyframe), `Radar 5 bộ`, `Màu sắc (HSV)`, **`Màu 3 dải`** (so sánh Trên/Giữa/Dưới), `Hướng cạnh`, `Lưới sáng 3×3` (3 bản đồ nhiệt Input / Frame / $|\Delta|$), `Kết cấu (LBP)`, và **`Biểu đồ Báo cáo`** (chọn xem và tải PNG cho cả **17 biểu đồ phong cách Báo cáo 1** của Ảnh đầu vào hoặc Frame khớp).

**Lệnh chạy Demo**:
```powershell
cd "d:\A Learning Materials\Multimedia Database System\btl-csdl-dpt"
.\.venv\Scripts\python.exe web_app.py
# Truy cập: http://127.0.0.1:8000
```
*(Bản dự phòng Streamlit vẫn được giữ đồng bộ 158 chiều tại `app.py`: `.\.venv\Scripts\streamlit.exe run app.py`.)*
