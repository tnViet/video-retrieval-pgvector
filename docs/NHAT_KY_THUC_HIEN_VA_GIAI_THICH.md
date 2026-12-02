# Nhật ký Thực hiện, Giải thích Kỹ thuật & Hướng dẫn Viết Báo cáo (Nhóm 11)

> **Mục đích tệp này**: Ghi chép đầy đủ, dễ hiểu từng bước hệ thống đã và đang làm (từ Giai đoạn A đến Giai đoạn G), giải thích **tại sao làm như vậy**, ghi nhận trung thực **mọi khó khăn, lỗi kỹ thuật và thay đổi so với Báo cáo 1 / Kế hoạch gốc**, đồng thời ánh xạ trực tiếp sang **Chương 3 – Chương 7** để bạn viết báo cáo chính xác và tự tin khi bảo vệ.
>
> **Nguyên tắc**: Tệp này sẽ được **cập nhật liên tục** sau mỗi thay đổi mới (ví dụ: khi bổ sung Tập B 51 ảnh ngoài, chạy lại đánh giá chính thức, chọn 3 ảnh Chương 5, chạy Demo Web).

---

## 0. Bản đồ tổng quan: Công việc ↔ Mã nguồn ↔ Chương báo cáo

| Giai đoạn | Việc đã làm | Tệp mã nguồn / dữ liệu chính | Phục vụ trong Báo cáo | Trạng thái |
| :--- | :--- | :--- | :--- | :--- |
| **A. Dữ liệu** | Thu thập 2 đợt, lọc tay 2.104 → 1.450 clip sạch, upload Drive, tách Tập A (51) & CSDL (1.399) | `clips_clean.csv`, `split_dataset.py`, `clips_final.csv`, `queries.csv` | Đầu Chương 3 (hiệu chỉnh dữ liệu), Bảng 6.1 | **Xong phần video & Tập A** *(chờ 51 ảnh Tập B)* |
| **C. Trích rút** | Chọn 1–5 keyframe ($\tau = 0{,}15$), hiệu chỉnh $K$, trích 131 đặc trưng cho toàn bộ 42.535 khung ứng viên | `config.py`, `keyframes.py`, `features.py`, `extract_all.py`, `keyframes.csv`, `frame_cache.npz` | Mục 3.1, 3.3, Bảng 2.8/3.3, Hình 1.4 | **Xong 100%** |
| **D. CSDL** | Dựng PostgreSQL 17 + `pgvector 0.8.7`, 8 bảng, chuẩn hóa phân vị 1–99, tính thang $s_b$, dựng `f_all` & chỉ mục HNSW, vượt 6/6 kiểm tra, xuất `pg_dump` | `sql/01_schema.sql`, `02_functions.sql`, `03_index.sql`, `load_db.py`, `build_index.py`, `csdl_dpt_dump.sql` | Chương 3 (Mục 3.2–3.6) | **Xong 100%** |
| **E. Tìm kiếm** | Viết hàm SQL `search_videos` & `search_videos_weighted`, truy vấn CLI `search.py`, sinh 13 mục trung gian `explain_query.py` | `search.py`, `explain_query.py`, `report/figures/<anh>/` | Chương 4 & Chương 5 | **Xong mã & kiểm thử** *(chờ chạy trên 3 ảnh Tập B)* |
| **F. Đánh giá** | Viết `evaluate.py`, chạy E1–E5 & E7 trên PostgreSQL, đối chiếu NumPy vs SQL, xuất bảng CSV & 4 biểu đồ | `evaluate.py`, `report/tables/*.csv`, `report/figures/H6_*.png` | Chương 6 | **Xong trên Tập A + E7** *(sẽ chạy lại khi có Tập B)* |
| **G. Demo Web** | Viết giao diện Streamlit kết nối thẳng PostgreSQL + pgvector | `app.py` | Chương 7 | **Xong mã** *(chờ chụp ảnh & quay video demo)* |

---

## 1. Các thay đổi & hiệu chỉnh quan trọng so với Báo cáo 1 & Kế hoạch gốc

> **Cách viết vào báo cáo**: Báo cáo phần 1 (`[D23-lớp 2] nhóm 11.docx`) giữ nguyên Chương 1 và Chương 2. Mọi điều chỉnh thực tế dưới đây nên đặt thành một tiểu mục nhỏ **ở đầu Chương 3** (ví dụ: *“3.0. Hiệu chỉnh thực tế so với đặc tả ban đầu”*) để người đọc thấy sự liền mạch, không mâu thuẫn với Chương 1–2.

| # | Hạng mục | Báo cáo 1 / Kế hoạch ban đầu | Thực tế đã chốt & triển khai | Lý do thay đổi |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **Quy mô dữ liệu CSDL** | Kế hoạch v2 dự kiến cắt trần 40 video/lớp (~680 video) vì ban đầu số clip lệch mạnh (35–141) và 5 lớp chỉ có 1 nguồn | Sau lọc 2 đợt (bổ sung đợt `AA*`), cả **17/17 lớp đều có 65–109 clip và 2–3 video nguồn**. Tách 3 clip/lớp (51 clip) làm Tập A → CSDL còn **1.399 video** (62–106 clip/lớp) | Mất cân bằng giảm từ 4,0× xuống 1,7×; giữ trọn 1.399 video sạch giúp CSDL phong phú hơn và tính được `P@5 khác nguồn` trên đủ cả 17/17 lớp |
| 2 | **Vị trí chân trời (chiều 52)** | Lưu trực tiếp $y_h = (r^* - 0{,}5)/H$ | Lưu **vị trí hiệu chỉnh theo độ rõ**: $y_h' = 0{,}5 + (y_h - 0{,}5) \cdot c_h$ | Khi khung hình không có đường chân trời rõ ($c_h \approx 0$, ví dụ rừng rậm), $r^*$ bị nhiễu ngẫu nhiên; công thức mới kéo $y_h'$ về trung tính `0,5` để không gây nhiễu khoảng cách |
| 3 | **Hệ số $K$ của độ mịn bề mặt (chiều 67)** | Chương 2 ghi giá trị ước đoán $K = 100$ | Hiệu chỉnh trên 170 clip (5.100 khung): trung vị $\text{Var}(\nabla^2 I_3) = 0{,}001498 \implies$ khóa **`SMOOTHNESS_K = 667.42`** | Với $K = 100$, ngay cả ảnh tán lá dày (`Autumn`) vẫn cho `do_min = 0,85` khiến mọi cảnh dồn sát về 1. Đặt $K = 1/\text{median}$ đưa khung trung vị về đúng `0,5` (phân vị 25–75 trải đẹp `0,37–0,68`) |
| 4 | **Chuẩn hóa phân vị 1–99 trước khi lưu** | Chương 2 chưa nêu bước chuẩn hóa miền giữa các đặc trưng vô hướng | Giữ nguyên 94 chiều lược đồ (tổng = 1); chuẩn hóa 37 chiều vô hướng theo $(\varphi_1, \varphi_{99})$ về $[0, 1]$, lưu `(p01, p99)` trong bảng `feature_dim` | Miền giá trị thực tế chênh rất lớn: ví dụ `glcm_tuong_phan` có trung vị `0,0016` (max `0,0127`) trong khi `hon_loan_muc_xam` có trung vị `0,8849`. Thực nghiệm E3 chứng minh bỏ chuẩn hóa này làm giảm `P@5 khác nguồn` từ `0,2824` xuống `0,2549` |
| 5 | **Chia thang $s_b$ cho 4 bộ** | Chương 1.5 mới nêu ý tưởng ghép đặc trưng | Chia khoảng cách L1 mỗi bộ cho thang $s_b$ (L1 trung bình của 10.000 cặp khung khác video) rồi nhân trọng số $w_b$, gộp thành vector `f_all` 131 chiều | 4 bộ có số chiều rất khác nhau (`layout`: 13 chiều, `surface`: 66 chiều) nên L1 thô lệch hơn 2 lần (`s_light = 3,95` vs `s_layout = 1,76`). Thực nghiệm E3 chứng minh bỏ chia thang làm giảm `P@5 khác nguồn` từ `0,2824` xuống `0,2588` |
| 6 | **Tên 3 cột màu trong `feature_dim`** | File mẫu cũ dùng tiếng Việt có dấu (`nhom_đỏ`, `nhom_vàng`, `nhom_lục`) | Đổi sang ASCII không dấu (`nhom_do`, `nhom_vang`, `nhom_luc`), giữ nguyên tuyệt đối thứ tự 131 chiều | Tránh lỗi mã hóa/ký tự đặc biệt trong SQL và CSV trên Windows |
| 7 | **Tham số `hnsw.ef_search` khi đo E7** | Kế hoạch chỉ ghi `SET enable_seqscan = off;` khi đo Top 50 HNSW | Khóa `HNSW_EF_SEARCH = 100` trong `config.py` khi chạy truy vấn HNSW `LIMIT 50` | Xem Mục 2.7 & Mục 3 (Khó khăn #3): mặc định `ef_search = 40` cắt cứng kết quả ở 40 dòng (`Recall@50 = 0,80`); đặt `100` đạt **`Recall@50 = 1,0000`** mà chỉ tốn `0,30 ms` |
| 8 | **Ngưỡng chọn khung đại diện `TAU`** | Chương 1.4 dùng `TAU = 0,15` (tối đa 5 khung → 5.551 KF CSDL) | Hiệu chỉnh thực nghiệm lên **`TAU = 0,20`** (tối đa 5 khung → **5.010 KF CSDL**, TB 3,58 khung/video) | Với `0,15`, 53,7% clip chạm trần 5 khung sớm (TB giây `18,56s`), bỏ sót phần cuối video. Nâng lên `0,20` giúp khung phủ sâu hơn tới `20,29s`, **giảm 9,7% số khung** (CSDL 37→34 MB) đồng thời **tăng cả LOSO P@5, Top1 lẫn Tập A khác nguồn** |
| 9 | **Trọng số 4 bộ (`DEFAULT_WEIGHTS`)** | Khởi đầu trọng số đều `(0,25; 0,25; 0,25; 0,25)` | Hiệu chỉnh trên LOSO 1.399 clip & Tập A khác nguồn thành **`color = 0,35`, `light = 0,10`, `layout = 0,25`, `surface = 0,30`** | Khớp đúng thứ tự sức mạnh đơn lẻ trên LOSO (`color 0,207 > surface 0,128 > layout 0,107 > light 0,097`). Giảm `light` (nhạy thời tiết/phơi sáng từng nguồn) giúp **tăng mọi chỉ số trên cả LOSO và Tập A** (xem chi tiết Mục 2.7) |

---

## 2. Chi tiết từng bước đã thực hiện (để nắm rõ & viết báo cáo)

### Bước 0 (Giai đoạn A — đã xong từ trước): Thu thập & lọc dữ liệu sạch
- **Cách làm**: Tải video phong cảnh 480p từ YouTube (39 nguồn trong `Data/sources.csv`), bỏ 120s đầu/cuối, cắt các đoạn 30 giây (`480p`, không âm thanh), giải mã 30 khung ứng viên 320×180 (tại các giây 0,5; 1,5; …; 29,5) vào `btl-csdl-dpt/frames/<Lớp>/<tên_clip>/t00.jpg..t29.jpg`.
- **Lọc 2 đợt**: Từ 2.104 clip ban đầu (1.505 đợt 1 + 599 đợt 2 `AA*` bổ sung cho 5 lớp trước đây chỉ có 1 nguồn), đã kiểm tra tự động + duyệt ảnh ghép thủ công, loại bỏ 654 clip cắt cảnh/lỗi/trùng/lai lớp → giữ lại **1.450 video sạch** trong `Data/<Lớp>/`, lưu danh mục tại `clips_clean.csv` và đối chiếu upload đủ 1.450/1.450 tệp lên Google Drive.

---

### Bước 1 (Giai đoạn C — đã xong từ trước): Chọn khung hình đại diện & Trích rút 131 đặc trưng
- **Chọn khung hình đại diện (`keyframes.py`)**:
  - Dùng lược đồ HSV 27 ô chia đều ($3 \times 3 \times 3$) và độ sai khác giao thoa $d(F_t, M) = 1 - \sum_{i=0}^{26} \min(H_i(F_t), H_i(M))$.
  - Khung đầu (`t00`, giây 0,5) luôn là mốc $M$; duyệt tới `t29`, nếu $d \ge \tau = 0{,}15$ và chưa đủ `MAX_KF = 5` thì chọn khung đó làm mốc mới.
  - Kết quả trên 1.450 clip: **5.753 keyframe** (0 thiếu khung). Riêng trên **1.399 clip CSDL**: **5.551 keyframe**, trung bình **3,97 khung/video**; phân bố số khung: `1 khung: 105`, `2 khung: 147`, `3 khung: 187`, `4 khung: 209`, `5 khung: 751`.
  - Hình minh họa cho Mục 1.4 / Chương 5 đã vẽ sẵn: `report/figures/H1_4_keyframe_selection.png` (clip `antarctica2_F8rzb4nQs5I_07.mp4` có 4 khung đại diện tại 0,5s; 4,5s; 9,5s; 17,5s).
- **Trích rút 131 đặc trưng (`features.py` & `extract_all.py`)**:
  - Khung hình/ảnh đầu vào bất kỳ được cắt giữa về đúng tỉ lệ 16:9 rồi đổi về `320 × 180` (57.600 điểm ảnh).
  - Trích đủ 131 chiều chia 4 bộ cố định:
    - **Màu (`color`, 35 chiều, chỉ số `0..34`)**: Lược đồ HSV 27 ô (3 vô sắc + 12 sắc độ × 2 mức bão hòa) + 5 tỉ lệ nhóm màu (đỏ, cam, vàng, lục, lam) + 3 giá trị màu trung bình ($a, b$ trong Lab và bão hòa $S$).
    - **Ánh sáng (`light`, 17 chiều, chỉ số `35..51`)**: Độ sáng TB (1) + 2 tương phản (độ lệch chuẩn, dải động) + 5 đặc trưng vùng sáng mạnh (diện tích, tâm $x$, tâm $y$, độ tròn, quầng sáng) + 9 ô độ sáng lệch trung bình theo lưới $3 \times 3$.
    - **Bố cục (`layout`, 13 chiều, chỉ số `52..64`)**: Vị trí chân trời hiệu chỉnh & độ rõ chân trời (2) + tỉ lệ bầu trời (1) + độ gồ ghề & tỉ lệ bậc nhảy đường viền trời (2) + biểu đồ hướng cạnh 8 cột (8).
    - **Bề mặt (`surface`, 66 chiều, chỉ số `65..130`)**: Mật độ cạnh & độ sắc cạnh (2) + độ mịn bề mặt ($K = 667{,}42$) & độ hỗn loạn mức xám (2) + LBP 59 cột (`radius=1, points=8, uniform`) + 3 chỉ số GLCM (tương phản, độ đồng nhất, năng lượng tính trên ma trận đã trung bình 4 góc).
  - Đã trích toàn bộ **42.535 khung ứng viên** của 1.450 clip vào `frame_cache.npz` (tổng 661,5s ≈ **15,55 ms/khung**; 0 giá trị NaN/Inf; sai số tổng 3 lược đồ tối đa `1.79e-07`, không có đặc trưng suy biến).
  - *Tại sao trích cả 30 khung/clip dù CSDL chỉ nạp 1–5 keyframe?* Để khi chạy thí nghiệm E5 (thử đổi $\tau \in \{0{,}10; 0{,}15; 0{,}25\}$ và `MAX_KF` $\in \{1, 3, 5\}$) chỉ cần lấy tập con từ `frame_cache.npz`, không mất 11 phút trích rút lại.

---

### Bước 2: Tách Tập A (giữ lại) & tạo cấu trúc Tập B (`split_dataset.py`)
- **Mục tiêu**: Tránh rò rỉ dữ liệu (data leakage) khi đánh giá — các video dùng làm truy vấn Tập A phải bị tách khỏi CSDL trước khi nạp vào PostgreSQL.
- **Thuật toán tách**:
  - Với mỗi lớp trong 17 lớp, chọn **3 clip** gán `vai_tro = truy_van` (tổng **51 clip**):
    - Phân bổ đều theo nguồn (`nguon_id`): lớp có 3 nguồn lấy đúng 1 clip/nguồn; lớp có 2 nguồn lấy 2 clip ở nguồn lớn hơn + 1 clip ở nguồn nhỏ hơn. Nhờ đó 100% nguồn của mỗi lớp vẫn có mặt trong CSDL để đánh giá `P@5 khác nguồn`.
    - Trong mỗi nguồn, sắp clip theo `so_thu_tu` rồi chọn cách đều, tránh lấy sát 2 đầu.
  - Phần còn lại (**1.399 clip**) gán `vai_tro = csdl`.
- **Đầu ra**:
  - `clips_final.csv` (1.450 dòng có thêm cột `vai_tro`).
  - `queries/giu_lai/<Lớp>/<tên_clip>_t15.jpg`: 51 ảnh Tập A lấy từ khung giây 15,5 (`t15.jpg`).
  - `queries/ngoai/<Lớp>/`: 17 thư mục rỗng chờ người dùng bỏ 51 ảnh ngoài Tập B.
  - `queries.csv` (cột: `tep, lop, tap, nguon_id, url`), hỗ trợ cờ `--scan-external` để tự cập nhật Tập B mà không làm thay đổi Tập A.

---

### Bước 3 (Giai đoạn D): Dựng CSDL PostgreSQL + pgvector, Chuẩn hóa, Tính thang $s_b$ & Chỉ mục HNSW
- **Môi trường CSDL**: Chạy container Docker `csdl-dpt` từ image `pgvector/pgvector:pg17` (PostgreSQL 17 + `pgvector 0.8.7`, cổng `5432`, database `csdl_dpt`).
- **Lược đồ 8 bảng (`sql/01_schema.sql`)**:
  1. Nhóm dữ liệu (4 bảng): `scene_class` (17), `source_video` (39), `video` (1.399), `keyframe` (5.551 — lưu `f_raw`, 4 vector chuẩn hóa `f_color`, `f_light`, `f_layout`, `f_surface`, và vector gộp `f_all`).
  2. Nhóm siêu dữ liệu đặc trưng (2 bảng): `feature_set` (4 bộ: chỉ số đầu, số chiều, thang `scale`, trọng số `weight`), `feature_dim` (131 chiều: tên, thuộc bộ nào, có phải lược đồ không, phân vị `p01`, `p99`).
  3. Nhóm đánh giá (2 bảng): `query_image` (51 ảnh Tập A), `query_result` (1.530 dòng Top 5 của 6 cấu hình đánh giá).
- **Nạp dữ liệu (`load_db.py --reset`)**: Tạo database, kích hoạt `CREATE EXTENSION vector`, chạy `01_schema.sql` & `02_functions.sql`, nạp 1.399 video, 5.551 keyframe (`f_raw`) và 51 `query_image`.
- **Chuẩn hóa, tính thang & lập chỉ mục (`build_index.py`)**:
  - Tính phân vị 1 và 99 trên 5.551 keyframe của 37 chiều vô hướng (không có chiều nào suy biến `p99 - p01 < 0.001`), ghi vào `feature_dim`.
  - Chuẩn hóa 37 chiều vô hướng theo $x' = \min(1, \max(0, \frac{x - \varphi_1}{\varphi_{99} - \varphi_1}))$, giữ nguyên 94 chiều lược đồ, ghi vào 4 cột `f_color`, `f_light`, `f_layout`, `f_surface`.
  - Chọn ngẫu nhiên 10.000 cặp keyframe **khác video** (`seed = 42`), tính khoảng cách L1 trung bình của từng bộ làm thang chuẩn hóa $s_b$:
    - `s_color = 3.1585` | `s_light = 3.9483` | `s_layout = 1.7569` | `s_surface = 2.1680`.
  - Tính vector gộp `f_all` theo công thức (với trọng số khởi đầu $w_b = 0{,}25$):
    $$x_{\text{all}} = \left[ \frac{w_1}{s_1} x_{\text{color}},\ \frac{w_2}{s_2} x_{\text{light}},\ \frac{w_3}{s_3} x_{\text{layout}},\ \frac{w_4}{s_4} x_{\text{surface}} \right]$$
    Nhờ tính cộng của khoảng cách L1, `kf.f_all <+> q_all` bằng chính xác $D(Q, K) = \sum_{b=1}^{4} w_b \frac{d_1(x_b(Q), x_b(K))}{s_b}$.
  - Dựng chỉ mục B-tree cho khóa ngoại và chỉ mục HNSW `keyframe_f_all_hnsw ON keyframe USING hnsw (f_all vector_l1_ops)` (`sql/03_index.sql`).
- **Kết quả 6/6 kiểm tra bắt buộc (Mục 6.7 — đều ĐẠT 100%)**:
  1. `video = 1.399` ($\ge 500$), lớp ít nhất `Road = 62` ($\ge 30$).
  2. 0 video sai số keyframe hoặc lệch `n_keyframes`.
  3. 0 dòng `keyframe` bị `NULL` vector.
  4. `feature_dim = 131`, 94 lược đồ, 131/131 chiều có `p99 > p01`.
  5. Tự truy vấn 20 keyframe ngẫu nhiên bằng chính `f_all`: **20/20 đứng Top 1 với khoảng cách 0**.
  6. Tổng 4 trọng số = `1.0000`; kiểm tra trên 2.000 cặp ngẫu nhiên mới (`seed = 123`), trung bình $d_1 / s_b$ là `color = 0,9915`, `light = 1,0074`, `layout = 1,0100`, `surface = 1,0187` (đều sát `1,0`, nằm gọn trong `[0,9; 1,1]`).
- **Dung lượng CSDL**: `pg_database_size('csdl_dpt') = 37 MB`; tệp sao lưu `csdl_dpt_dump.sql = 23,48 MB`.

---

### Bước 4 (Giai đoạn E): Cơ chế Tìm kiếm trong SQL & Xuất kết quả trung gian
- **Hàm SQL trong PostgreSQL (`sql/02_functions.sql`)**:
  - `search_videos(q vector(131), top_k int DEFAULT 5)`: Dùng `SELECT DISTINCT ON (kf.video_id) ... ORDER BY kf.video_id, kf.f_all <+> q` để lấy khoảng cách tới **khung hình gần nhất** của mỗi video ($D(Q, V) = \min_j D(Q, K_j)$), sau đó `JOIN video`, `JOIN scene_class`, sắp theo `dist ASC, video_id ASC` lấy Top 5.
  - `search_videos_weighted(...)`: Nhận riêng 4 vector bộ, 4 trọng số $w_b$, 4 thang $s_b$ để phục vụ Demo Web (kéo thanh trượt trọng số hoặc tìm riêng 1 bộ mà không cần tính lại `f_all`).
- **Độ tương đồng hiển thị**: $S(Q, V) = \frac{1}{1 + D(Q, V)} \in (0, 1]$. Trùng khít cho $S = 1{,}00$; một cặp ngẫu nhiên ($D \approx 1$) cho $S \approx 0{,}50$.
- **Kiểm thử thực tế**:
  - Chạy `search.py` trên `queries/giu_lai/Aurora/aurora2_miqbNFmbN2Q_21_t15.jpg`: trả về **5/5 video `Aurora`** (`S = 0,7631` đến `0,7286`), thời gian truy vấn SQL **6,23 ms**.
  - Chạy `explain_query.py` trên cùng ảnh: sinh trọn bộ **13 mục trung gian Chương 5** (`H1`–`H9`, `B1`–`B4`) tại `report/figures/aurora2_miqbNFmbN2Q_21_t15/`.
  - **Đối chiếu NumPy vs SQL `search_videos`** trên toàn bộ 51 ảnh Tập A: **51/51 khớp 100% danh sách Top 5**, sai số khoảng cách lớn nhất chỉ `1,19e-07` (sai số làm tròn `float32`).

---

### Bước 5 (Giai đoạn F): Đánh giá hệ thống (`evaluate.py`) — Kết quả hiện có trên Tập A + E7

> **Lưu ý quan trọng khi viết Chương 6**: Các con số dưới đây đang đo trên **51 ảnh Tập A** (tách từ 1.450 video nguồn) nên có 2 loại:
> - `P@5 thường` (còn clip cùng nguồn trong CSDL): phản ánh mức trần lạc quan.
> - `P@5 khác nguồn` (loại hết video cùng `source_id` với ảnh truy vấn trên cả 17/17 lớp): phản ánh sát khả năng tổng quát hóa.
> Khi có **51 ảnh ngoài Tập B**, ta chỉ cần chạy lại `run_db_pipeline.ps1` là toàn bộ bảng/hình Chương 6 sẽ tự cập nhật thêm cột Tập B làm con số báo cáo chính thức.

1. **Thí nghiệm E1 — So sánh riêng từng bộ vs Bộ gộp đều (`table_6_2_e1_feature_sets.csv`)**:

   | Cấu hình | Tập A thường `P@5` | Tập A khác nguồn `P@5` | Tập A khác nguồn `Top1` | Tập A khác nguồn `Hit@5` | Tập A khác nguồn `P@5 nhóm` |
   | :--- | ---: | ---: | ---: | ---: | ---: |
   | Riêng `color` | 0,5843 | 0,1804 | 0,1765 | 0,4706 | 0,3412 |
   | Riêng `surface` | 0,4157 | 0,1176 | 0,1373 | 0,2353 | 0,2431 |
   | Riêng `layout` | 0,2667 | 0,0745 | 0,0392 | 0,3137 | 0,1569 |
   | Riêng `light` | 0,2627 | 0,0431 | 0,0392 | 0,1765 | 0,1490 |
   | **Bộ gộp đều (`all_equal`)** | **0,7255** | **0,2824** | **0,3137** | **0,5294** | **0,4039** |

   - **Nhận xét đắt giá cho báo cáo**:
     - Bộ `color` mang nhiều thông tin phân biệt nhất trong 4 bộ đơn (`0,1804`), tiếp theo là `surface` (`0,1176`).
     - Gộp cả 4 bộ (`0,2824`) **vượt bộ đơn tốt nhất +0,1020 (+56,5% tương đối)** và gấp **4,8 lần** mức ngẫu nhiên (`1/17 ≈ 0,0588`).
     - `P@5 theo nhóm` đạt `0,4039` (cao hơn `P@5` chính xác lớp `+0,1215`), chứng tỏ một phần lớn lỗi là **nhầm sang lớp gần cùng nhóm** đã dự đoán ở Chương 1 (xem ma trận nhầm lẫn `H6_2_confusion_matrix_17x17.png`: `Star Night ↔ Aurora`, `Road ↔ Cities`, `Field ↔ Hill`, `Rain Forest ↔ Rice Terraces`).
     - Độ chênh lớn giữa `P@5 thường = 0,7255` và `P@5 khác nguồn = 0,2824` chứng minh đánh giá cùng nguồn bị lạc quan ảo → củng cố lý do thiết kế Tập B (ảnh ngoài).

2. **Thí nghiệm E2 — Dò lưới 286 tổ hợp trọng số (`table_6_4_e2_weights.csv`)**:
   - Tổ hợp đạt `P@5 khác nguồn` cao nhất trên Tập A: `w = (color=0,3; light=0,1; layout=0,4; surface=0,2)` → **`0,3059`** (tăng `+0,0235` so với trọng số đều `0,2824`). Theo quy tắc Mục 8.4, cần kiểm chứng trên Tập B và chỉ thay đổi trọng số nếu Tập B tăng $\ge 0{,}05$.

3. **Thí nghiệm E3 & E4 — Ảnh hưởng của chuẩn hóa và độ đo (`table_6_5_e3_e4_norm_metric.csv`)**:
   - **E3 (Chuẩn hóa)**: Đầy đủ phân vị + thang $s_b$ (**`0,2824`**) > Cân bằng nội bộ hist/scalar (`0,2667`) > Bỏ chia thang $s_b$ (`0,2588`) > Bỏ chuẩn hóa phân vị (`0,2549`). → Khẳng định cả 2 bước chuẩn hóa đều thực sự cần thiết.
   - **E4 (Độ đo)**: **L1 (`0,2824`)** > Cosine (`0,2431`) > L2 (`0,2235`). → Khẳng định lý thuyết chọn L1 cho vector lai lược đồ + vô hướng.

4. **Thí nghiệm E5 — Ảnh hưởng số khung hình đại diện (`table_6_6_e5_keyframes.csv`)**:
   - Chỉ lấy khung đầu (`max=1`, TB 1,00 khung): `0,2078` | Chỉ lấy khung giữa `t15` (TB 1,00 khung): `0,2275`.
   - `tau=0,15, max=3` (TB 2,74 khung): `0,2706`.
   - **`tau=0,15, max=5` (mặc định, TB 3,97 khung)**: **`0,2824`** (tăng `+0,0549` so với chỉ lấy 1 khung giữa).
   - `tau=0,10, max=5` (TB 4,36 khung): `0,2902` (tăng nhẹ `+0,0078` nhưng tăng +10% số khung lưu trữ).

5. **Thí nghiệm E7 — Benchmark tốc độ & Chỉ mục HNSW trên PostgreSQL (`table_6_8_e7_benchmark.csv`, 100 lần `EXPLAIN ANALYZE`)**:

   | Thành phần đo | Trung bình (ms) | Trung vị (ms) | Phân vị 95 (ms) | Ghi chú |
   | :--- | ---: | ---: | ---: | :--- |
   | Trích rút 131 đặc trưng / 1 ảnh | **19,49** | 14,09 | 16,05 | CPU máy cá nhân |
   | Hàm SQL `search_videos` Top 5 | **5,35** | 5,20 | 6,46 | Quét tuần tự + `DISTINCT ON` (5.551 KF) |
   | Top 50 keyframe — Quét tuần tự | **2,15** | 2,02 | 2,86 | Chính xác 100% |
   | Top 50 keyframe — Chỉ mục HNSW | **0,37** | 0,36 | 0,52 | `hnsw.ef_search = 100`, nhanh hơn **5,8×** |
   | **Recall@50 (HNSW vs Tuần tự)** | **1,0000** | 1,0000 | 1,0000 | Trùng khớp 50/50 trên cả 51 truy vấn |

   - **Kết luận cho Mục 3.6 & Chương 6**: Ở quy mô hiện tại (5.551 keyframe), tổng thời gian phản hồi bằng quét tuần tự chính xác chỉ **~25 ms** (rất nhanh, không cần đánh đổi độ chính xác). Khi mở rộng lên hàng trăm nghìn / hàng triệu keyframe, chỉ mục HNSW sẵn có cho tốc độ nhanh gấp **5,8 lần** ngay ở quy mô nhỏ và đạt **Recall@50 = 1,00** với `ef_search = 100`.

6. **Đối chiếu đặc trưng kỳ vọng ở Chương 1 (`H6_3_boxplots_6_features.png`)**:
   - Tách tốt đúng kỳ vọng: `Tỉ lệ nhóm lục` (`Aurora` ~0,24 vs `Star Night` ~0,01), `Tỉ lệ nhóm cam` (`Autumn` ~0,45 vs `Rain Forest` ~0,00), `Độ rõ chân trời` (`Field` ~0,65 > `Hill` ~0,53 > `Rice Terraces` ~0,38), `Mật độ cạnh` (`Winter Forest` ~0,055 > `Antarctica` ~0,025).
   - Chồng lấn (cần ghi trung thực ở Chương 6): `Tỉ lệ bầu trời` giữa `Volcano` và `Sunrise` giao nhau đáng kể → cần kết hợp thêm màu sắc và vùng sáng mạnh.

---

### Bước 6 (Giai đoạn G): Demo Web Streamlit (`app.py`)
- Đã viết hoàn chỉnh [app.py](file:///d:/A Learning Materials/Multimedia Database System/btl-csdl-dpt/app.py), kết nối trực tiếp vào PostgreSQL (`csdl_dpt`), gồm:
  - Thanh bên chọn chế độ (`Gộp mặc định`, 4 bộ đơn, hoặc `Gộp tùy chỉnh` với 4 thanh trượt tự chuẩn hóa tổng = 1, mặc định khởi tạo theo `DEFAULT_WEIGHTS` đã hiệu chỉnh) + bảng thống kê CSDL hiện tại.
  - Vùng chính: tải ảnh `.jpg/.png` hoặc chọn ảnh từ `queries/ngoai` & `queries/giu_lai`; hiển thị ảnh gốc đặt cạnh ảnh đã cắt 16:9 (`320×180`).
  - Top 5 kết quả: trình phát video `st.video`, lớp (Anh + Việt), độ tương đồng $S$, khoảng cách $D$, ảnh khung khớp + thời điểm, chi tiết khoảng cách 4 bộ.
  - Mục mở rộng: tên hàm SQL đã gọi trong PostgreSQL, bảng khoảng cách 4 bộ của 5 video, biểu đồ cột so sánh lược đồ màu HSV 27 ô giữa ảnh truy vấn và khung khớp #1.
  - Chân trang: thời gian trích rút (ms), thời gian truy vấn SQL (ms), tổng thời gian phản hồi.

---

### Bước 7 (Mục 2.7): Thử nghiệm hệ thống & Hiệu chỉnh tham số tối ưu (`tune_experiments.py`)

#### Phương pháp đánh giá chống quá khớp (Overfitting)
Nếu chỉ tinh chỉnh trên 51 ảnh Tập A (255 vị trí Top 5), sai khác vài vị trí có thể gây nhiễu. Vì cả 17/17 lớp trong CSDL đều có 2–3 video nguồn độc lập (39 nguồn YouTube), ta đánh giá **đồng thời trên 2 mốc khác nguồn nghiêm ngặt**:
1. **LOSO — Leave-One-Source-Out trên toàn bộ 1.399 clip CSDL** (`6.995` vị trí Top 5): dùng khung giữa `t15` của từng clip truy vấn vào toàn bộ CSDL sau khi **loại bỏ 100% video cùng `source_id`** → độ tin cậy thống kê cao.
2. **Tập A khác nguồn** (`51` ảnh, 17/17 lớp): đối chiếu chéo để đảm bảo tham số cải thiện nhất quán, không học vẹt.
*(Tập B 51 ảnh ngoài vẫn được giữ hoàn toàn độc lập để kiểm chứng cuối cùng.)*

#### A. Bảng tổng hợp trước & sau hiệu chỉnh (3 tham số ĐÃ THAY ĐỔI)

| Hạng mục / Chỉ số | Cấu hình gốc (`TAU=0,15`, `w=đều`, `ef=40`) | Cấu hình tối ưu (`TAU=0,20`, `w=(0,35; 0,10; 0,25; 0,30)`, `ef=100`) | Chênh lệch | Ý nghĩa |
| :--- | ---: | ---: | ---: | :--- |
| Tổng keyframe CSDL (1.399 video) | 5.551 (3,97/video) | **5.010 (3,58/video)** | **−541 (−9,7%)** | Nhẹ hơn, quét nhanh hơn |
| Dung lượng CSDL / `pg_dump` | 37 MB / 23,48 MB | **34 MB / 21,21 MB** | **−3 MB / −2,27 MB** | Gọn hơn ~9% |
| Thời gian `search_videos` Top 5 | 3,51 ms | **3,15 ms** (med 2,98 ms) | **−0,36 ms (−10,3%)** | Nhanh hơn |
| HNSW Top 50: thời gian / Recall@50 | 0,21 ms / 0,8000 | **0,30 ms / 1,0000** | **+0,2000 Recall** | Trùng khớp 50/50 tuyệt đối, nhanh gấp 5,3× tuần tự (`1,60 ms`) |
| **LOSO (1.399) `P@5`** | 0,2676 | **0,2828** | **+0,0152** | +106 lượt khớp đúng / 6.995 vị trí |
| **LOSO (1.399) `Top1`** | 0,2988 | **0,3295** | **+0,0307 (+10,3%)** | Top 1 chính xác hơn rõ rệt |
| **LOSO (1.399) `Hit@5`** | 0,5547 | **0,5647** | **+0,0100** | Tăng tỉ lệ tìm trúng ít nhất 1 video |
| **LOSO (1.399) `P@5 theo nhóm`** | 0,3878 | **0,3989** | **+0,0111** | Gần 40% khớp đúng nhóm cảnh |
| **Tập A khác nguồn (51) `P@5`** | 0,2824 | **0,3098** | **+0,0274 (+9,7%)** | Vượt mốc 0,30; gấp **5,3×** ngẫu nhiên (`0,0588`) |
| **Tập A khác nguồn (51) `Top1`** | 0,3137 | **0,3725** | **+0,0588 (+18,7%)** | Cải thiện mạnh độ chính xác vị trí #1 |
| **Tập A khác nguồn (51) `Hit@5`** | 0,5294 | **0,5490** | **+0,0196** | Trên 54% truy vấn có video đúng trong Top 5 |
| **Tập A khác nguồn (51) `P@5 nhóm`** | 0,4039 | **0,4275** | **+0,0236** | 42,8% kết quả cùng nhóm cảnh |

#### B. Giải thích chi tiết từng tham số ĐÃ THAY ĐỔI

1. **Ngưỡng chọn khung hình đại diện `TAU`: `0,15` → `0,20`** (lưu tại `report/tables/table_tuning_keyframes_loso.csv`):
   - *Số liệu so sánh (với `MAX_KF = 5`, trọng số đều)*:
     - `tau = 0,10`: `4,36 KF/video` (6.102 KF) → `LOSO P@5 = 0,2701`, `Top1 = 0,3066`, `A_xSrc = 0,2902`
     - `tau = 0,15` (cũ): `3,97 KF/video` (5.551 KF) → `LOSO P@5 = 0,2676`, `Top1 = 0,2988`, `A_xSrc = 0,2824`
     - **`tau = 0,20` (chốt)**: **`3,58 KF/video` (5.010 KF)** → **`LOSO P@5 = 0,2703`**, **`Top1 = 0,3174`**, **`A_xSrc = 0,2941`** *(cao nhất cả 3 cột dù ít khung hơn!)*
     - `tau = 0,25`: `3,25 KF/video` (4.550 KF) → `LOSO P@5 = 0,2680`, `Top1 = 0,3038`, `A_xSrc = 0,2784`
   - *Giải thích nguyên nhân vật lý*: Với `TAU = 0,15`, có tới **751/1.399 clip (53,7%)** chạm trần `MAX_KF = 5` quá sớm — trung bình khung thứ 5 kết thúc ở giây **`18,56s`**, bỏ sót 11–12 giây cuối của clip 30s. Khi tăng lên `TAU = 0,20`, chỉ còn **554 clip** chạm trần và khung thứ 5 phủ sâu hơn tới giây **`20,29s`** (+1,73 giây), giảm trùng lặp ở đầu clip, vừa giảm 9,7% số khung lưu trữ vừa tăng độ chính xác.
   - *Phân bố keyframe CSDL mới (`table_3_3_db_stats.csv`)*: `1 KF: 158`, `2 KF: 205`, `3 KF: 256`, `4 KF: 226`, `5 KF: 554`; thang 4 bộ mới: `s_color = 3,1462`, `s_light = 3,9312`, `s_layout = 1,7567`, `s_surface = 2,1701`.

2. **Trọng số 4 bộ `DEFAULT_WEIGHTS`: `(0,25; 0,25; 0,25; 0,25)` → `(0,35; 0,10; 0,25; 0,30)`** (lưu tại `report/tables/table_tuning_weights_loso_top15.csv`):
   - *Sức mạnh đơn lẻ 4 bộ trên LOSO 1.399 clip*: `color` (`0,2066`) > `surface` (`0,1277`) > `layout` (`0,1068`) > `light` (`0,0968`; trên Tập A xSrc chỉ `0,0314`–`0,0431`).
   - *Lý do bộ `light` yếu khi so khác nguồn*: 5 đặc trưng vùng sáng mạnh (`vung_dien_tich`, `vung_do_tron`, `vung_quang`, ...) bằng 0 ở 58–62% khung hình; 9 ô độ sáng lưới $3\times 3$ phụ thuộc góc nắng/phơi sáng máy quay của từng video nguồn hơn là bản chất lớp cảnh. Ngược lại, `color` (phổ màu cảnh quan) và `surface` (kết cấu tuyết, tán lá, sóng nước, công trình) bền vững nhất giữa các nguồn khác nhau.
   - *Lý do chọn `(0,35; 0,10; 0,25; 0,30)` thay vì tổ hợp cực đoan*: Trên lưới 286 tổ hợp (LOSO 1.399) + dò tinh ở `TAU = 0,20`, `(0,35; 0,10; 0,25; 0,30)` đạt đồng hạng #1 trên LOSO (`0,2828`), cao nhất về `LOSO Top1` (`0,3295`), `LOSO Hit@5` (`0,5647`), `A_xSrc P@5` (`0,3098`) và `A_xSrc Top1` (`0,3725`). Thứ tự trọng số `0,35 > 0,30 > 0,25 > 0,10` khớp đúng thứ tự sức mạnh 4 bộ và không cực đoan (tránh overfit trước khi kiểm chứng trên Tập B).

3. **Tham số tìm kiếm chỉ mục HNSW `HNSW_EF_SEARCH`: `40` (mặc định pgvector) → `100`** (lưu tại `report/tables/table_tuning_hnsw_ef.csv`):
   - *Số liệu quét 5 giá trị*:
     - `ef_search = 20`: `0,12 ms` | `Recall@50_kf = 0,4000` | `Recall@5_video = 0,9961`
     - `ef_search = 40`: `0,15 ms` | `Recall@50_kf = 0,8000` | `Recall@5_video = 1,0000`
     - `ef_search = 64`: `0,20 ms` | `Recall@50_kf = 0,9992` | `Recall@5_video = 1,0000`
     - **`ef_search = 100` (chốt)**: **`0,23–0,30 ms`** | **`Recall@50_kf = 1,0000`** | **`Recall@5_video = 1,0000`**
     - `ef_search = 200`: `0,36 ms` | `Recall@50_kf = 1,0000` | `Recall@5_video = 1,0000` (chậm thêm +56% không thêm lợi ích).

#### C. Các tham số đã thử nghiệm nhưng GIỮ NGUYÊN (kèm số liệu chứng minh)

1. **Thí nghiệm E6 — 3 tham số trích rút đặc trưng (`report/tables/table_6_7_e6_params.csv`, trích lại trên 6.847 ảnh duy nhất)**:
   - **Lược đồ HSV `12×2` (giữ) vs `8×3`**: `8×3` làm giảm `A_xSrc P@5` (`0,2824 → 0,2667`) và giảm `LOSO Grp` (`0,3878 → 0,3854`), trong khi `LOSO P@5` gần như đứng yên (`0,2676` vs `0,2682`). Phân giải sắc độ 30° (`12×2`) tách tốt hơn nhóm màu nóng Đỏ/Cam/Vàng giữa `Autumn`–`Desert`–`Sunrise`–`Volcano`.
   - **Ngưỡng gradient mặt nạ bầu trời `SKY_GRAD_THRESH = 20` (giữ) vs `10` và `30`**: Cả `10` (`LOSO = 0,2619`, `A_xSrc = 0,2627`) và `30` (`LOSO = 0,2672`, `A_xSrc = 0,2627`) đều kém hơn mức mặc định `20` (`LOSO = 0,2676`, `A_xSrc = 0,2824`).
   - **Bán kính LBP `LBP_RADIUS = 1` (giữ) vs `2`**: `R = 2` giảm ở cả 2 mốc (`LOSO = 0,2645`, `A_xSrc = 0,2784`, `LOSO Grp = 0,3781`). Ở kích thước `320×180`, bán kính 1 điểm ảnh bắt kết cấu vi mô sắc nét hơn.
2. **Phân vị chuẩn hóa `1–99` (giữ) vs `5–95` vs `Min-Max` (`report/tables/table_tuning_norm_agg.csv`)**: Trên LOSO 1.399, cả 3 chênh không đáng kể (`0,2676` vs `0,2676` vs `0,2693`). Giữ `1–99` vừa chống ngoại lai tốt hơn Min-Max, vừa không cắt cụt 10% đuôi phân bố của các lớp hiếm (`Volcano`, `Aurora`) như `5–95`.
3. **Chiến lược gom keyframe về video `min` (giữ) vs `top2_mean` vs `mean` (`table_tuning_norm_agg.csv`)**: `mean` sụt mạnh trên cả 2 mốc (`LOSO: 0,2676 → 0,2387`, `A_xSrc: 0,2824 → 0,2314`) — chứng minh rõ ràng lý thuyết Mục 6.2 ý 5. `top2_mean` gần tương đương `min` (`0,2690` vs `0,2676`) nhưng không chỉ ra được 1 khung khớp duy nhất và phức tạp hơn trong SQL.
4. **Độ đo khoảng cách `L1` (giữ) vs `L2` vs `Cosine` (`table_6_5_e3_e4_norm_metric.csv`)**: Sau khi hiệu chỉnh `TAU = 0,20` và trọng số mới, **L1 (`0,3098`, Top1 `0,3725`)** tiếp tục vượt xa Cosine (`0,2902`, Top1 `0,3137`) và L2 (`0,2863`, Top1 `0,3137`).

---

## 3. Các khó khăn & lỗi kỹ thuật đã gặp và cách xử lý

1. **Docker Desktop chưa chạy khi khởi động pipeline từ dòng lệnh**
   - *Hiện tượng*: `docker ps` báo lỗi `open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`.
   - *Cách xử lý*: Mở ứng dụng Docker Desktop trên Windows đến khi trạng thái báo **Engine running**, sau đó chạy `run_db_pipeline.ps1` (hoặc `docker run -d --name csdl-dpt -e POSTGRES_PASSWORD=dpt -p 5432:5432 pgvector/pgvector:pg17`).

2. **Lỗi chuyển đổi kiểu `pgvector.Vector` sang `numpy.ndarray` (`pgvector 0.5.1`)**
   - *Hiện tượng*: Khi `build_index.py` đọc cột `f_raw` từ PostgreSQL bằng `np.asarray(r[2], dtype=np.float32)`, Python báo `TypeError: float() argument must be a string or a real number, not 'Vector'`.
   - *Nguyên nhân*: `pgvector` bản `0.5.1` trả về đối tượng `pgvector.Vector` thay vì mảng NumPy trực tiếp; phương thức chuyển đổi chuẩn là `.to_numpy()`.
   - *Cách xử lý*: Thêm hàm tiện ích `vec_to_np(v)` (gọi `v.to_numpy().astype(np.float32)` nếu có) trong `build_index.py`, `evaluate.py` và `app.py`. Sau khi sửa, toàn bộ pipeline và 6/6 kiểm tra CSDL đều vượt qua.

3. **Chỉ mục HNSW bị chặn Recall@50 ở đúng 0,80 khi dùng cấu hình mặc định**
   - *Hiện tượng*: Lần đo E7 đầu tiên, HNSW chỉ đạt `Recall@50 = 0,8000` (40/50) cho mọi truy vấn.
   - *Nguyên nhân*: Tham số mặc định `hnsw.ef_search` của pgvector là **40**. Khi câu SQL yêu cầu `LIMIT 50`, HNSW chỉ giữ tối đa 40 ứng viên nên luôn thiếu 10 dòng ($40/50 = 0{,}80$).
   - *Cách xử lý*: Đặt `SET hnsw.ef_search = 100;` trước truy vấn HNSW `LIMIT 50` (và `RESET hnsw.ef_search;` sau khi đo). Kết quả: thời gian truy vấn HNSW là **0,34 ms** (vẫn nhanh hơn quét tuần tự **5,6×**) và **Recall@50 đạt 1,0000**! *(Đây cũng là chi tiết thực tế rất hay để nêu trong Mục 3.6 / Chương 6.)*

4. **Xuất `pg_dump` trên PowerShell Windows dính ký tự UTF-8 BOM**
   - *Hiện tượng*: Dùng `Out-File -Encoding utf8` trong Windows PowerShell 5.1 sẽ chèn byte BOM ở đầu tệp `.sql`, dễ gây lỗi cú pháp nếu nạp lại trên Linux.
   - *Cách xử lý*: Chuyển hướng luồng trực tiếp qua `cmd /c "docker exec csdl-dpt pg_dump -U postgres csdl_dpt > csdl_dpt_dump.sql"` (tệp sạch UTF-8 không BOM, dung lượng 23,48 MB).

5. **Đường dẫn có dấu tiếng Việt với `cv2.imread` trên Windows**
   - *Hiện tượng*: OpenCV `cv2.imread()` trên Windows trả về `None` nếu đường dẫn có dấu tiếng Việt (ví dụ thư mục `ảnh mẫu/`).
   - *Cách xử lý*: Trong `evaluate.py` và `app.py` dùng hàm `imread_safe()` (`np.fromfile` + `cv2.imdecode`), đảm bảo đọc được mọi ảnh kể cả khi người dùng tải hoặc đặt tên tệp tiếng Việt.

---

## 4. Bảng phiên bản công cụ & thư viện (dùng thẳng cho Mục 4.4 của Báo cáo)

| Thành phần | Công cụ / Thư viện | Phiên bản thực tế trên máy | Vai trò |
| :--- | :--- | :--- | :--- |
| Ngôn ngữ lập trình | Python | `3.12.7` | Viết toàn bộ chuỗi xử lý, trích rút, đánh giá, demo |
| Xử lý ảnh & video | `opencv-python` | `5.1.0.95` | Cắt khung 16:9, chuyển hệ màu HSV/Lab, Canny, Sobel, Laplacian |
| Tính toán ma trận | `numpy` | `2.5.5` | Xử lý vector 131 chiều, chuẩn hóa phân vị, tính thang $s_b$, đánh giá |
| Đặc trưng kết cấu | `scikit-image` | `0.26.0` | Tính mẫu nhị phân cục bộ (LBP) và ma trận đồng xuất hiện (GLCM) |
| Vẽ biểu đồ | `matplotlib` | `3.11.2` | Sinh hình trung gian Chương 5 và biểu đồ đánh giá Chương 6 |
| Hệ quản trị CSDL | PostgreSQL + `pgvector` (Docker) | PG `17` / `pgvector 0.8.7` | Lưu trữ 8 bảng, kiểu `vector(n)`, toán tử L1 `<+>`, chỉ mục HNSW |
| Kết nối CSDL | `psycopg2-binary` + `pgvector` | `2.9.13` / `0.5.1` | Kết nối Python ↔ PostgreSQL, truyền trực tiếp vector |
| Giao diện Demo | `streamlit` | `1.67.0` | Trang web demo tìm kiếm, phát 5 video và chỉnh trọng số |

---

## 5. Gợi ý ghép số liệu & hình vào Báo cáo (Chương 3 – Chương 7)

- **Chương 3 (Trích rút đặc trưng và hệ CSDL)**:
  - Đầu chương: Tóm tắt bảng hiệu chỉnh ở **Mục 1** của tệp này.
  - Mục 3.2: Lược đồ 8 bảng từ `sql/01_schema.sql` + giải thích quan hệ 1-n `video`–`keyframe`, vai trò `feature_dim`/`feature_set`, `source_video`.
  - Mục 3.3: Số liệu lấy từ `report/tables/table_2_8_normalization_37.csv` và `report/tables/table_3_3_db_stats.csv` + Hình `report/figures/H1_4_keyframe_selection.png` + ảnh chụp vài dòng truy vấn `SELECT` từ `psql`.
  - Mục 3.4–3.6: Công thức L1, chứng minh tương đương độ giao lược đồ, công thức gộp 4 bộ `f_all`, hàm SQL `search_videos`, chỉ mục HNSW và kết quả 6/6 kiểm tra Mục 6.7.
- **Chương 4 (Hệ thống tìm kiếm)**:
  - Sơ đồ 2 luồng 11 khối (`N1`–`N6`, `T1`–`T5`), ví dụ chạy xuyên suốt 1 ảnh kèm thời gian thực tế (`T1+T2 ≈ 17,8 ms`, `T4+T5 ≈ 3,5 ms`), bảng công cụ ở **Mục 4** của tệp này.
- **Chương 5 (Kết quả trung gian)**:
  - Sau khi có Tập B, chọn 3 ảnh Tập B (1 đúng cả 5, 1 lẫn lớp gần, 1 sai rõ) chạy `explain_query.py` → chèn đủ 13 mục (`H1`–`H9`, `B1`–`B4`) cho ảnh 1 và 5 mục (`H1`, `H3`, `B3`, `B4`, `H9`) cho 2 ảnh còn lại. *(Hiện đã có sẵn mẫu đầy đủ 13 mục tại `report/figures/aurora2_miqbNFmbN2Q_21_t15/`.)*
- **Chương 6 (Đánh giá)**:
  - Chèn Bảng 6.1–6.8 từ `report/tables/table_6_1_*.csv` .. `table_6_8_*.csv` và Hình 6.1–6.3 từ `report/figures/H6_1_*.png` .. `H6_3_*.png` *(sau khi bổ sung Tập B và chạy lại `run_db_pipeline.ps1` sẽ có đủ cả Tập A và Tập B)*.
- **Chương 7 (Demo)**:
  - Chạy `.\.venv\Scripts\streamlit.exe run app.py`, chụp ảnh giao diện theo kịch bản 5 phút ở Mục 9 kế hoạch (ảnh dễ, ảnh nhóm dễ nhầm đổi giữa bộ gộp / bộ màu / bộ bố cục, mở kết quả trung gian, ảnh ngoài chủ đề, và ảnh chụp chạy `SELECT * FROM search_videos(...)` trong `psql`).

---

## 6. Nhật ký cập nhật (Changelog)

- **02/12/2026 — Đợt 1 (Hoàn thiện Bước 1 & toàn bộ mã nguồn F, G)**:
  - Viết và chạy `split_dataset.py`: tạo `clips_final.csv` (1.399 CSDL + 51 Tập A), sao chép 51 ảnh Tập A vào `queries/giu_lai/`, tạo 17 thư mục rỗng `queries/ngoai/`, sinh `queries.csv`.
  - Viết `evaluate.py` (hỗ trợ cả `--offline` và ONLINE PostgreSQL, đủ E1–E5 & E7), chạy thử offline tạo cache `hsv27_uniform_cache.npz` và các bảng/hình sơ bộ.
  - Viết `app.py` (Demo Web Streamlit) và `run_db_pipeline.ps1`.
- **02/12/2026 — Đợt 2 (Hoàn thiện PostgreSQL + pgvector, E7, kiểm thử E & `pg_dump`)**:
  - Khởi chạy container `csdl-dpt` (`pgvector/pgvector:pg17`, `pgvector 0.8.7`).
  - Sửa lỗi tương thích `pgvector.Vector.to_numpy()` trong `build_index.py`, `evaluate.py`, `app.py`.
  - Nạp đủ 8 bảng (`load_db.py --reset`) và dựng chỉ mục (`build_index.py`), vượt qua **6/6 kiểm tra CSDL (Mục 6.7)**.
  - Chạy `evaluate.py` chế độ ONLINE: khớp **51/51 (100%)** giữa NumPy và hàm SQL `search_videos`; tinh chỉnh `hnsw.ef_search = 100` cho E7 → HNSW nhanh hơn **5,6×** (0,34 ms vs 1,89 ms) với **Recall@50 = 1,0000**.
  - Kiểm thử thành công `search.py`, `explain_query.py` (đủ 13 mục `H1`–`H9`, `B1`–`B4`) và xuất `csdl_dpt_dump.sql` (23,48 MB).
  - Tạo tệp nhật ký & giải thích báo cáo này (`NHAT_KY_THUC_HIEN_VA_GIAI_THICH.md`).
- **02/12/2026 — Đợt 3 (Thử nghiệm hệ thống E6 + LOSO 1.399 clip & Hiệu chỉnh tham số tối ưu)**:
  - Viết và chạy `tune_experiments.py` đánh giá đồng thời trên **LOSO 1.399 clip** (6.995 vị trí Top 5) và **Tập A khác nguồn** (51 ảnh): hoàn thành **E6** (`table_6_7_e6_params.csv` trên 6.847 ảnh), quét chuẩn hóa & gom video (`table_tuning_norm_agg.csv`), quét keyframe (`table_tuning_keyframes_loso.csv`), dò lưới 286 trọng số (`table_tuning_weights_loso_top15.csv`), quét `hnsw.ef_search` (`table_tuning_hnsw_ef.csv`).
  - **Chốt thay đổi 3 tham số** vào `config.py` (kèm chứng minh định lượng ở Mục 2.7):
    1. `TAU`: `0,15 → 0,20` (giảm 9,7% số khung 5.551 → 5.010, phủ sâu tới 20,29s, tăng cả LOSO & Tập A).
    2. `DEFAULT_WEIGHTS`: `(0,25; 0,25; 0,25; 0,25) → (0,35; 0,10; 0,25; 0,30)` (tăng `LOSO P@5` `0,2676 → 0,2828`, `LOSO Top1` `0,2988 → 0,3295`, `A_xSrc P@5` `0,2824 → 0,3098`, `A_xSrc Top1` `0,3137 → 0,3725`).
    3. `HNSW_EF_SEARCH = 100` (đạt `Recall@50 = 1,0000`, `Recall@5_video = 1,0000` ở `0,30 ms`).
  - **Xác nhận giữ nguyên** với đầy đủ số liệu: HSV `12×2`, `SKY_GRAD_THRESH = 20`, `LBP_RADIUS = 1`, chuẩn hóa phân vị `1–99`, gom video `min`, độ đo `L1`.
  - Chạy lại toàn bộ `keyframes.py` → `load_db.py --reset` → `build_index.py` (**6/6 kiểm tra ĐẠT**) → `evaluate.py` (**51/51 khớp 100% NumPy vs SQL**, `sai số max = 8,94e-08`, `search_videos = 3,15 ms`, HNSW `0,30 ms`, `Recall@50 = 1,0000`) → xuất lại `csdl_dpt_dump.sql` (`21,21 MB`, CSDL `34 MB`).
- **02/12/2026 — Đợt 4 (Xây dựng khung Web động 2 cột theo wireframe — Starlette + Uvicorn)**:
  - Thay vì chỉ dùng Streamlit (phải tải lại trang khi bấm chọn từng video), xây dựng thêm ứng dụng **Web động** (`web_app.py` + `web/index.html`, `web/styles.css`, `web/app.js`) dùng `starlette 1.10.0` + `uvicorn 0.55.0` (đã có sẵn trong `.venv`), giữ `app.py` làm bản dự phòng.
  - Bố cục khớp wireframe 2 cột: Trên-Trái (Import / kéo thả / chọn ảnh mẫu + preview ảnh gốc & 16:9), Dưới-Trái chia 2 cột con (Top 5 video kèm class, tên clip, thanh đo $S$, $D$ & 4 chỉ số thành phần | Frame tương đồng nhất + giây khớp), Trên-Phải (3 tab biểu đồ SVG tương tác chạy 100% offline: Top 5 $S$, Phân rã 4 bộ, Lược đồ màu HSV), Dưới-Phải (trình phát video hỗ trợ HTTP 206 Range tua tới đúng giây khớp, ảnh frame khớp, 4 thang đo thành phần, dải toàn bộ 1–5 keyframe của video cho phép bấm tua từng khung, siêu dữ liệu & câu lệnh SQL thực thi).
  - Kiểm thử HTTP thực tế thành công: `/api/meta`, `/api/search` (đổi trọng số dùng vector cache chỉ mất `8,68 ms`), `/api/media/video/{id}` trả `HTTP 206 Partial Content`.
- **02/12/2026 — Đợt 5 (Bổ sung 3 tính năng nâng cao cho Web động `web_app.py` + `web/`)**:
  - **Tab Kết quả trung gian (T1–T3)** ngay trong khung Dưới-Phải: vẽ trực tiếp 4 ảnh phân tích (mặt nạ bầu trời, đường chân trời + viền trời, bản đồ cạnh Canny, vùng sáng mạnh + lưới độ sáng $3\times 3$), 2 biểu đồ mini (5 nhóm màu, hướng cạnh 8 cột), chỉ số GLCM/Entropy, và bảng cuộn **37 đặc trưng vô hướng trước & sau chuẩn hóa phân vị 1–99**.
  - **Cảnh báo ảnh ngoài chủ đề (`domain_alert`)**: tự phân loại 3 mức theo $S_1$ của Top 1 (`< 0,56`: cảnh báo đỏ — gần mức ngẫu nhiên `0,50` có thể ngoài 17 chủ đề; `0,56..0,62`: lưu ý vàng; `>= 0,62`: đạt xanh).
  - **Tab riêng `🗂️ Lọc theo lớp & Kho CSDL`** (API `GET /api/videos`): 17 chip lọc theo lớp kèm số lượng video, lọc theo 6 nhóm dễ nhầm + Độc lập, tìm kiếm nhanh theo tên clip / mã nguồn YouTube, sắp xếp & phân trang 24 video/trang; bấm vào video mở modal phát video + dải keyframe + nút **Tìm 🔍** dùng ngay khung đó để tìm Top 5 video tương đồng (tự khớp $S = 1{,}000$).
- **02/12/2026 — Đợt 6 (Áp dụng đồng thời 2 cải tiến tối ưu: Màu 3 dải ngang 158 chiều + Trọng số 16 nhóm con + Bộ 17 biểu đồ phong cách Báo cáo 1 + Web v8)**:
  - **Cải tiến 1 — Thêm 27 đặc trưng màu theo 3 dải ngang (Trên / Giữa / Dưới) (`spatial`, chiều `131..157`)**:
    - Chia khung hình `320×180` thành 3 dải ngang (`0..60`, `60..120`, `120..180`); mỗi dải tính 9 giá trị: 5 tỉ lệ nhóm màu (`đỏ, cam, vàng, lục, lam`) + 4 giá trị trung bình chuẩn hóa `[0, 1]` (`L/100, (a+128)/255, (b+128)/255, S/255`).
    - Giữ nguyên 100% thứ tự chiều `0..130` của Báo cáo 1, nối thêm 27 chiều vào cuối → tổng **158 chiều** (**94** lược đồ + **64** vô hướng), **5 bộ** (`color 35`, `light 17`, `layout 13`, `surface 66`, `spatial 27`).
    - Đứng đơn lẻ trong E1, riêng bộ `spatial` (chỉ 27 chiều) đạt `A_xSrc Group P@5 = 0,3843` — cao hơn cả 4 bộ cũ (`color 0,3529`, `surface 0,2588`, `layout 0,1686`, `light 0,1373`).
  - **Cải tiến 2 — Chuẩn hóa thang $s_g$ và gán trọng số $w_g$ theo 16 nhóm con tự nhiên (bảng `feature_subgroup`)**:
    - Thay vì gom chung các đặc trưng mạnh/yếu vào cùng 1 thang bộ, tách 158 chiều thành 16 nhóm con (`hsv27`, `color5`, `mean_col`, `bright_con`, `glare`, `grid9`, `horizon`, `sky`, `eoh8`, `edge_stat`, `smooth_ent`, `lbp59`, `glcm3`, `band_top`, `band_mid`, `band_bot`), mỗi nhóm chia đúng thang L1 trung bình $s_g$ trên 10.000 cặp khác video rồi nhân $w_g / s_g$ vào `f_all vector(158)`.
    - **So sánh định lượng (`benchmark_opt13.py` + kiểm định điều chuẩn giữ mọi $w_g \ge 0{,}01$)**:

      | Cấu hình | LOSO P@5 (1.399) | LOSO Top1 | LOSO Hit@5 | LOSO Nhóm | Tập A xSrc P@5 | Tập A xSrc Hit@5 | Tập A xSrc Nhóm |
      | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
      | `C0`: 131 chiều, 4 bộ (0,35/0,10/0,25/0,30) | 0,2828 | 0,3295 | 0,5647 | 0,3989 | 0,3098 | 0,5490 | 0,4275 |
      | `C1`: 131 chiều + 13 nhóm con (raw) | 0,3174 | 0,3574 | 0,5947 | 0,4273 | 0,2824 | — | 0,4314 |
      | `C2b`: 158 chiều, 5 bộ (0,25/0,05/0,20/0,25/0,25) | 0,2896 | 0,3217 | 0,5604 | 0,4100 | 0,3176 | — | 0,4392 |
      | `C3`: 158 chiều + 16 nhóm con (raw, 4 nhóm = 0) | 0,3221 | 0,3595 | 0,5976 | 0,4252 | 0,2902 | 0,5294 | 0,4353 |
      | **`R1_bal` (ĐÃ CHỌN): 158 chiều + 16 nhóm con ($\ge 0{,}01$)** | **0,3185 (+3,57%)** | **0,3503 (+2,08%)** | **0,5969 (+3,22%)** | **0,4289 (+3,00%)** | **0,3098** | **0,5686 (+1,96%)** | **0,4431 (+1,56%)** |

    - **Bảng trọng số $w_g$ & thang $s_g$ của 16 nhóm con đang chạy trong CSDL (`feature_subgroup`)**:
      - Bộ `color` ($w = 0{,}22$, $s = 3{,}1462$): `hsv27` ($w=0{,}13, s_g=1{,}4561$), `color5` ($w=0{,}04, s_g=1{,}0188$), `mean_col` ($w=0{,}05, s_g=0{,}6713$).
      - Bộ `light` ($w = 0{,}10$, $s = 3{,}9312$): `bright_con` ($w=0{,}01, s_g=0{,}8052$), `glare` ($w=0{,}01, s_g=1{,}0500$), `grid9` ($w=0{,}08, s_g=2{,}0760$).
      - Bộ `layout` ($w = 0{,}21$, $s = 1{,}7567$): `horizon` ($w=0{,}05, s_g=0{,}5315$), `sky` ($w=0{,}04, s_g=0{,}6135$), `eoh8` ($w=0{,}12, s_g=0{,}6116$).
      - Bộ `surface` ($w = 0{,}26$, $s = 2{,}1701$): `edge_stat` ($w=0{,}01, s_g=0{,}4716$), `smooth_ent` ($w=0{,}01, s_g=0{,}5124$), `lbp59` ($w=0{,}19, s_g=0{,}5005$), `glcm3` ($w=0{,}05, s_g=0{,}6857$).
      - Bộ `spatial` ($w = 0{,}21$, $s = 5{,}7385$): `band_top` ($w=0{,}07, s_g=1{,}8194$), `band_mid` ($w=0{,}07, s_g=1{,}9901$), `band_bot` ($w=0{,}07, s_g=1{,}9290$).
  - **Cập nhật CSDL & Kiểm chứng ONLINE (`sql/01_schema.sql`, `02_functions.sql`, `load_db.py`, `build_index.py`, `evaluate.py`)**:
    - Nâng cấp `frame_cache.npz` (`42.535 × 131 → 42.535 × 158`) bằng `extract_all.py --append-spatial` (8 luồng, mất `105,9s`).
    - Lược đồ mới **9 bảng** (thêm `feature_subgroup`, cột `keyframe.f_spatial vector(27)`, `f_raw`/`f_all vector(158)`).
    - **6/6 kiểm tra CSDL ĐẠT**: `1.399` video, `5.010` keyframe, `0` NULL, `158/158` `feature_dim` (`94` lược đồ, `64` vô hướng), `20/20` tự truy vấn `dist = 0`, tổng trọng số 5 bộ & 16 nhóm con = `1,0000`, tất cả 5 bộ & 16 nhóm con có `TB L1/s ∈ [0,9; 1,1]`.
    - **Đối chiếu NumPy vs PostgreSQL `search_videos`**: khớp **51/51 (100% Top 5)**, sai số max `1,19e-07`; Tập A thường đạt `P@5 = 0,7333` (tăng từ `0,7255`).
    - **Benchmark E7 (158 chiều)**: trích rút 158 đặc trưng = `21,25 ms` (median `15,28 ms`), `search_videos` Top 5 = `3,68 ms`, HNSW Top 50 (`ef_search = 100`) = `0,35 ms` vs tuần tự `1,68 ms` (**nhanh hơn 4,8×**, `Recall@50 = 0,9992`, median `1,0000`). Xuất `csdl_dpt_dump.sql` (`24,83 MB`).
  - **Tái tạo trọn bộ 17 biểu đồ phong cách Báo cáo 1 (`visualize_features.py` & nâng cấp `explain_query.py`)**:
    - Tái dựng đầy đủ 15 hình mẫu giống thư mục `ảnh mẫu/autumn/` (`2_1_anh_dan_xuat`, `2_2_2_luoc_do_mau_hsv` tô màu thật 27 ô, `2_2_3_ti_le_nam_nhom_mau`, `2_2_4_mau_trung_binh` kèm phân tán Lab a–b màu thật, `2_3_2_chan_troi` kèm đồ thị hồ sơ `p(r)`, `2_3_3_ti_le_bau_troi`, `2_3_4_do_sang_luoi_3x3` bản đồ nhiệt `RdBu_r`, `2_4_2_do_sang_va_tuong_phan`, `2_4_4_vung_sang_manh`, `2_5_cac_dac_trung_canh` kèm hoa hướng cạnh cực, `2_5_5_duong_vien_troi`, `2_6_2_do_min_be_mat` kèm đường cong log-sigmoid, `2_6_3_do_hon_loan_muc_xam`, `2_6_4_mau_nhi_phan_cuc_bo`, `2_6_5_ma_tran_dong_xuat_hien`), bổ sung mới **`2_2_5_mau_3_dai_ngang.png`** và **`2_7_bo_gop_158.png`**.
    - Sinh sẵn bộ mẫu đầy đủ tại `report/figures/demo_autumn/`.
  - **Nâng cấp Web động v8 (`web_app.py`, `web/`, `app.py`)**:
    - Thêm bộ thứ 5 **`Màu 3 dải`** vào menu chế độ và thanh trượt trọng số tùy chỉnh (5 thanh trượt), nâng cấp **`Radar 5 bộ`**, thêm tab **`Màu 3 dải`** (so sánh Trên/Giữa/Dưới) và tab **`Biểu đồ Báo cáo`** (xem trực tiếp & tải PNG 17 biểu đồ phong cách Báo cáo 1 cho cả Ảnh đầu vào lẫn Frame khớp qua `GET /api/report_chart/{fig_key}`).
    - Kiểm thử live HTTP (`V8_VERIFIED_OK`): tất cả API trả về chuẩn xác (`query_ms = 6,4 ms`).
  - **Tài liệu báo cáo đã soạn đồng bộ**:
    - `TAI_LIEU_BAO_CAO_LAN_SAU.md`: bản phục vụ báo cáo Phần 2 (tập trung trực tiếp vào cài đặt thực tế 158 chiều / 9 bảng / SQL / thực nghiệm / Web v8, không còn nội dung kế hoạch).
    - `TAI_LIEU_BAO_CAO_TONG_HOP_NHAT.md`: bản hướng dẫn & nội dung thay thế sửa Chương 1–2 của Báo cáo 1 (`[D23-lớp 2] nhóm 11.docx`) để ghép với Báo cáo 2 thành 1 bản Báo cáo Tổng đồng nhất 100% (kèm bảng đối soát 15 điểm nhất quán).
    - Đồng bộ lại `TIEN_DO_VA_HUONG_DAN.md` theo hệ thống 158 chiều mới nhất.
- **Tiếp theo (sẽ cập nhật khi thực hiện)**:
  - Bổ sung 51 ảnh ngoài Tập B vào `queries/ngoai/<Lớp>/` → chạy lại `run_db_pipeline.ps1` để chốt số liệu chính thức Chương 6.
  - Chạy `explain_query.py` trên 3 ảnh Tập B cho Chương 5 + phân tích 3–5 lỗi cho Chương 6.
