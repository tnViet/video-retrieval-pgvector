# Tài liệu phục vụ Báo cáo Tổng (Hợp nhất Báo cáo 1 + Báo cáo 2 — Đồng bộ 100%)

*Mục tiêu tài liệu: Cung cấp đầy đủ **bảng sửa từng mục của Báo cáo 1** (`[D23-lớp 2] nhóm 11.docx`), **toàn bộ đoạn văn/công thức/bảng thay thế sẵn để chép vào Chương 1–2**, và **quy tắc ghép liền mạch với Chương 3–7** (`TAI_LIEU_BAO_CAO_LAN_SAU.md`) để bản Báo cáo Tổng cuối cùng không lệch bất kỳ con số, tham số, tên gọi hay công thức nào giữa hai phần.*

---

## Phần A — Bảng kiểm soát các vị trí cần sửa trong Báo cáo 1 (`[D23-lớp 2] nhóm 11.docx`)

### A.1 Chương 1 — Mô tả dữ liệu

| Mục trong Báo cáo 1 | Nội dung cũ cần sửa | Cách sửa cho Báo cáo Tổng |
| :--- | :--- | :--- |
| **Mở đầu** | Nêu số lượng chung chung / "131 đặc trưng, 4 bộ" (nếu có) | Cập nhật đúng hệ thống cuối: **1.399 video CSDL** (+ 51 video giữ lại Tập A = 1.450 video sạch, 17 lớp, 39 nguồn), **5.010 khung hình đại diện**, **158 đặc trưng** (5 bộ, 16 nhóm con), PostgreSQL + `pgvector`. |
| **1.1 Đặc điểm chung** | Ghi "mỗi lớp tối thiểu 30 clip", "vẫn được cập nhật thêm", chưa có quy trình thu thập & lọc | Thay bằng **Bảng 1.1 chính thức** (số video CSDL, số nguồn, số keyframe của cả 17 lớp) + đoạn mô tả quy trình thu thập (480p, 30s, H.264) và 7 tiêu chí lọc sạch + ghi nhận hạn chế 2–3 nguồn/lớp. |
| **1.2 Mô tả từng lớp** | Kiểm tra ảnh mẫu lớp `Beach` (nếu có ảnh từ nguồn tạm bị loại) | Giữ nguyên mô tả 17 lớp; đảm bảo ảnh mẫu thuộc tập video đã giữ trong `data/<Lớp>/`. |
| **1.3 Phân tích điểm giống và khác giữa các lớp** | Mới phủ 13 lớp thuộc 6 nhóm dễ nhầm, thiếu 4 lớp độc lập và bảng nối đặc trưng | Thêm **Bảng 1.2** cho 4 lớp độc lập (`Beach`, `Desert`, `Mountain`, `River`) và **Bảng 1.3** nối 6 nhóm dễ nhầm với đặc trưng kỳ vọng phân biệt (sẽ kiểm chứng lại ở Chương 6). |
| **1.4 Trích xuất khung hình đại diện** | Thiếu giới hạn 5 khung trong bảng tham số; ngưỡng `τ = 0,15`; chưa phân biệt rõ 2 lược đồ HSV 27 ô; chưa chốt lưới `2×2` | Chốt **`τ = 0,20`**, **`MAX_KF = 5`**; thêm câu phân biệt HSV `3×3×3` chia đều (dùng chọn khung) với HSV `3 + 12×2` (Chương 2); bổ sung **Bảng 1.4 phân bố 1–5 keyframe** (`5.010` khung, TB `3,58`) và **Hình 1.4** (`H1_4_keyframe_selection.png`). Ghi rõ chọn khung dùng lược đồ toàn khung. |
| **1.5 Cách thức lưu trữ và tìm kiếm** | Mô tả sơ bộ bảng và công thức `max` trước khi có CSDL thật | **Chuyển toàn bộ sang Chương 3** (nơi trình bày lược đồ 9 bảng PostgreSQL + `pgvector` và công thức `min` khoảng cách L1). Chương 1 kết thúc ở **Mục 1.4**. |

### A.2 Chương 2 — Đặc tả nhóm đặc trưng

| Mục trong Báo cáo 1 | Nội dung cũ cần sửa | Cách sửa cho Báo cáo Tổng |
| :--- | :--- | :--- |
| **Đầu Chương 2** | Chưa nêu cách cắt ảnh truy vấn khác tỉ lệ `16:9` | Thêm 1 đoạn ngắn về quy tắc **cắt giữa về tỉ lệ `16:9`** rồi đổi kích thước về `320×180` trước khi tạo 6 ảnh dẫn xuất. |
| **2.1 Bảng tổng hợp các đặc trưng** | Chỉ liệt kê 131 đặc trưng, chưa có cột Bộ, Nhóm con và Vị trí chỉ số | Thay bằng **Bảng 2.1 đầy đủ 158 đặc trưng** (5 bộ, 16 nhóm con, chỉ số `0..157`, 94 lược đồ + 64 vô hướng) — khớp tuyệt đối bảng `feature_dim` trong CSDL. |
| **2.2.2 Lược đồ màu HSV** | Mâu thuẫn giữa `12×2` và dòng "dự kiến 8×3"; lặp lời giải thích | Chốt cố định **`12 sắc độ × 2 mức bão hòa + 3 cột vô sắc`** (`S: 40, 130`; `V: 50, 160`). Cấu hình `8×3` đã được kiểm chứng ở thí nghiệm E6 (Chương 6). |
| **2.2.3 Tỉ lệ năm nhóm màu** | Câu "Phần tím, hồng (từ 260 đến dưới 345)" bị cụt | Hoàn chỉnh câu: phần tím, hồng (260° đến dưới 345°) không nằm trong 5 nhóm này mà đã được phản ánh đầy đủ qua lược đồ màu HSV 27 ô. |
| **2.2.5 (MỚI) Màu sắc theo 3 dải ngang** | Chưa có trong Báo cáo 1 | **Thêm mới Mục 2.2.5** (27 chiều `131..157`: Dải Trên / Giữa / Dưới, mỗi dải 5 nhóm màu + `L', a', b', S'`) kèm **Hình `2_2_5_mau_3_dai_ngang.png`**. |
| **2.3.2 Vị trí & độ rõ chân trời** | Chưa có equation; lưu vị trí thô ngay cả khi độ rõ thấp | Bổ sung 2 equation (`p(r)`, $r^*$, $y_h$, $c_h$) và chốt lưu **vị trí hiệu chỉnh theo độ rõ** $y'_h = 0{,}5 + (y_h - 0{,}5)c_h$ ở chỉ số `52`. |
| **2.3.3 Tỉ lệ bầu trời** | Ghi "dự kiến" ngưỡng gradient | Chốt cố định `SKY_GRAD_THRESH = 20` (cảnh tối `mean_bright < 0,25` dùng `10`), `V >= 80`, diện tích tối thiểu `1%`, bỏ chữ "dự kiến" (đã kiểm chứng E6 ở Chương 6). |
| **2.4.4 Vùng sáng mạnh** | Ghi câu điều kiện "chỉ tính khác biệt vị trí nếu cả hai có vùng chói" (không hợp lệ với vector) | Bổ sung equation tập $B$ và 5 đại lượng $(A_M, x_M, y_M, C_M, Q_M)$; bỏ câu điều kiện trên, giải thích giữ tâm mặc định `(0,5; 0,5)` khi không có vùng chói vì diện tích/độ tròn/quầng đã phân biệt. |
| **2.5.3, 2.5.4, 2.5.5** | Mới diễn giải bằng lời, thiếu equation | Bổ sung đầy đủ equation cho hướng cạnh 8 cột ($O_k$), độ sắc cạnh ($S_E$), độ gồ ghề ($R_g$) và tỉ lệ bậc nhảy viền trời ($R_b$). |
| **2.6.2 Độ mịn bề mặt** | Tham số cũ `K = 100` làm ảnh lá dày vẫn đạt `0,85` | Chốt **`K = 667,42`** (tính từ $1 / \operatorname{median}(\operatorname{Var}(\nabla^2 I_3))$ trên 5.100 khung hiệu chỉnh để khung trung vị có độ mịn $\approx 0{,}50$), bổ sung equation $M_s$. |
| **2.6.3, 2.6.4, 2.6.5** | Thiếu equation; `LBP` còn ghi dự kiến bán kính; GLCM chưa giải thích miền rất nhỏ | Bổ sung equation $E_g$, $\text{LBP}(p)$ (chốt `P = 8, R = 1`, `nri_uniform`), và 3 chỉ số GLCM trên ma trận trung bình 4 góc; ghi rõ tương phản GLCM có miền gốc nhỏ (`p01 = 0,00027`, `p99 = 0,00603`) nên được kéo giãn ở Mục 2.8. |
| **2.7 Ghép các đặc trưng thành bộ** | Chỉ ghép 4 bộ, 131 chiều (`2_7_bo_gop_131.png`) | Cập nhật thành **5 bộ, 16 nhóm con, vector gộp 158 chiều**, thay hình bằng **`2_7_bo_gop_158.png`**, và nêu rõ vector lưu chính thức trong CSDL là vector sau chuẩn hóa ở Mục 2.8. |
| **2.8 (MỚI) Chuẩn hóa đặc trưng trước khi lưu** | Chưa có trong Báo cáo 1 | **Thêm mới Mục 2.8**: chuẩn hóa phân vị 1–99 cho **64 đặc trưng vô hướng**, giữ nguyên **94 đặc trưng lược đồ**, quy tắc suy biến `< 0,001`, dẫn bảng `table_2_8_normalization_64.csv`. |

---

## Phần B — Nội dung viết sẵn để thay thế / bổ sung vào Chương 1 & Chương 2 (Báo cáo Tổng)

### B.1 Thay thế Mục 1.1 (Quy trình thu thập, lọc dữ liệu & Bảng 1.1 chính thức)

**Quy trình thu thập và lọc dữ liệu**: Video nguồn được tải từ YouTube ở độ phân giải tối đa 480p. Với mỗi video dài, bỏ 120 giây đầu và 120 giây cuối (tránh tiêu đề và phần kết), chia phần còn lại thành các đoạn đều nhau và cắt mỗi đoạn một clip dài 30 giây, mã hóa H.264, chiều cao 480 điểm ảnh, bỏ âm thanh. Toàn bộ clip trải qua bước lọc tự động (`check_clips.py`) và duyệt ảnh ghép 6 khung theo 7 tiêu chí: đúng thời lượng 28–31 giây và cao 480p; một cảnh liền mạch không cắt cảnh; không có khung đen; góc quay ngoài trời toàn cảnh; đúng duy nhất một lớp; không chữ/logo/viền đen lớn; không gần trùng với clip khác cùng lớp.

Sau lọc thu được **1.450 video sạch** từ **39 video nguồn** (mọi lớp đều có **2 đến 3 nguồn độc lập**). Hệ thống tách riêng 3 clip/lớp (**51 video**) làm nguồn ảnh truy vấn giữ lại (Tập A) và đưa **1.399 video** còn lại vào CSDL chính:

**Bảng 1.1 — Phân bố 1.399 video CSDL, số nguồn và 5.010 khung hình đại diện theo 17 lớp**:

| TT | Lớp (Tiếng Anh) | Tên tiếng Việt | Nhóm dễ nhầm | Số video CSDL | Số nguồn | Số keyframe |
| :-: | :--- | :--- | :--- | :-: | :-: | :-: |
| 1 | Antarctica | Nam Cực | Băng tuyết và mùa đông | 101 | 2 | 347 |
| 2 | Aurora | Cực quang | Bầu trời đêm | 95 | 2 | 409 |
| 3 | Autumn | Mùa thu | Thảm thực vật dày đặc | 70 | 2 | 204 |
| 4 | Beach | Bãi biển | Độc lập | 94 | 2 | 361 |
| 5 | Cities | Thành phố | Cảnh quan nhân tạo | 67 | 2 | 287 |
| 6 | Desert | Sa mạc | Độc lập | 75 | 2 | 274 |
| 7 | Field | Cánh đồng | Địa hình thảm thực vật | 91 | 3 | 264 |
| 8 | Hill | Đồi | Địa hình thảm thực vật | 69 | 2 | 200 |
| 9 | Mountain | Núi | Độc lập | 106 | 3 | 410 |
| 10 | Rain Forest | Rừng mưa nhiệt đới | Thảm thực vật dày đặc | 67 | 3 | 206 |
| 11 | Rice Terraces | Ruộng bậc thang | Địa hình thảm thực vật | 101 | 3 | 399 |
| 12 | River | Sông | Độc lập | 87 | 3 | 237 |
| 13 | Road | Con đường | Cảnh quan nhân tạo | 62 | 2 | 132 |
| 14 | Star Night | Đêm sao | Bầu trời đêm | 78 | 2 | 339 |
| 15 | Sunrise | Bình minh | Nguồn sáng mạnh trên nền tối | 89 | 2 | 399 |
| 16 | Volcano | Núi lửa | Nguồn sáng mạnh trên nền tối | 75 | 2 | 358 |
| 17 | Winter Forest | Rừng mùa đông | Băng tuyết và mùa đông | 72 | 2 | 184 |
| | **Tổng cộng** | **17 lớp** | **6 nhóm + 4 lớp độc lập** | **1.399** | **39** | **5.010** |

*Hạn chế dữ liệu*: Mỗi lớp đến từ 2–3 video nguồn dài nên các clip cùng nguồn có độ tương đồng về ánh sáng và tông màu cao hơn dữ liệu thu từ nhiều nguồn rời rạc; do đó phần đánh giá ở Chương 6 luôn tách theo nguồn (khác nguồn) và dùng thêm bộ ảnh ngoài độc lập (Tập B).

---

### B.2 Bổ sung Mục 1.3 (4 lớp độc lập & Bảng kỳ vọng đặc trưng phân biệt)

**Bảng 1.2 — Bốn lớp độc lập và các lớp gần nhất**:

| Lớp | Lớp gần nhất | Điểm giống | Điểm khác chính |
| :--- | :--- | :--- | :--- |
| `Beach` | `River` | Có mặt nước và đường bờ | `Beach` có chân trời ngang rõ, dải cát sáng ở dải dưới và trời lam ở dải trên; `River` có hai bờ cây xanh và dòng nước uốn cong |
| `Desert` | `Hill` | Đường viền cong mềm, mật độ cạnh thấp | `Desert` tông vàng cam rực, hầu như không có màu lục; `Hill` chủ yếu màu lục |
| `Mountain` | `Hill`, `Volcano` | Khối địa hình lớn, đường viền nhấp nhô | `Mountain` đỉnh nhọn, kết cấu đá/tuyết thô; `Hill` thoải và mịn; `Volcano` tối kèm nguồn sáng đỏ cam |
| `River` | `Rain Forest` | Nhiều màu lục, tán cây rậm | `River` có dải nước mịn phản chiếu ánh sáng ở giữa/dưới; `Rain Forest` tán lá phủ kín toàn khung |

**Bảng 1.3 — Đặc trưng kỳ vọng tách 6 nhóm lớp dễ nhầm**:

| Nhóm lớp dễ nhầm | Đặc trưng kỳ vọng phân biệt |
| :--- | :--- |
| `Antarctica`, `Winter Forest` | Mật độ cạnh; cột nét đứng của biểu đồ hướng cạnh; LBP; độ rõ chân trời; độ tối dải giữa/dưới |
| `Field`, `Hill`, `Rice Terraces` | Vị trí & độ rõ chân trời; độ gồ ghề đường viền trời; hướng cạnh ngang/cong; năng lượng GLCM |
| `Aurora`, `Star Night` | Tỉ lệ nhóm lục toàn khung và dải trên; các cột lục của lược đồ HSV; diện tích vùng sáng; lưới sáng `3×3` |
| `Volcano`, `Sunrise` | Tâm dọc, độ tròn & quầng của vùng sáng mạnh; tỉ lệ bầu trời; màu dải trên so với dải dưới; độ mịn bề mặt |
| `Cities`, `Road` | Biểu đồ hướng cạnh (đứng vs xiên hội tụ); tỉ lệ bậc nhảy đường viền trời; tỉ lệ bầu trời |
| `Autumn`, `Rain Forest` | Lược đồ HSV; tỉ lệ nhóm cam/vàng so với lục (cả toàn khung và 3 dải ngang); thành phần Lab `a`, `b` |

---

### B.3 Cập nhật Mục 1.4 (Tham số đã chốt & Phân bố keyframe thực tế)

- **Tham số đã khóa**: Lấy mẫu `1 khung/giây` từ giây `0,5` đến `29,5` (30 khung ứng viên `320×180`); lược đồ HSV 27 ô chia đều `3×3×3` (dùng riêng cho bước đo thay đổi cảnh, phân biệt với lược đồ `3 + 12×2` mô tả nội dung ở Chương 2); ngưỡng chọn khung **`τ = 0,20`**; số khung hình đại diện tối đa **`MAX_KF = 5`**; dùng lược đồ toàn khung.
- **Bảng 1.4 — Phân bố số khung hình đại diện trên 1.399 video CSDL** *(kèm Hình 1.4: `report/figures/H1_4_keyframe_selection.png`)*:

| Số keyframe / video | 1 khung | 2 khung | 3 khung | 4 khung | 5 khung | Tổng cộng | Trung bình |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| **Số video** | 158 | 205 | 256 | 226 | 554 | **1.399** | **3,58 khung/video** |
| **Tỉ lệ (%)** | 11,3% | 14,7% | 18,3% | 16,2% | 39,6% | 100% | — |

---

### B.4 Đầu Chương 2 & Bảng 2.1 tổng hợp 158 đặc trưng

**Quy tắc chuẩn hóa ảnh đầu vào (đầu Chương 2)**: Mọi ảnh đầu vào (khung hình video hoặc ảnh truy vấn có tỉ lệ bất kỳ) đều được cắt phần giữa về đúng tỉ lệ `16:9` (ảnh rộng hơn `16:9` cắt đều hai bên trái/phải; ảnh cao hơn `16:9` cắt đều trên/dưới), sau đó đổi kích thước về `320×180` ($N = 57.600$ điểm ảnh) trước khi tạo 6 ảnh dẫn xuất (`2_1_anh_dan_xuat.png`).

**Bảng 2.1 — Tổng hợp 158 đặc trưng chia theo 5 bộ và 16 nhóm con** *(khớp 100% với bảng `feature_dim`, `feature_subgroup`, `feature_set` trong PostgreSQL)*:

| Vị trí chỉ số | Bộ | Nhóm con | Đặc trưng | Số chiều | Loại |
| :---: | :--- | :--- | :--- | :---: | :---: |
| `0..26` | Màu (`color`) | `hsv27` | Lược đồ màu HSV (3 vô sắc + 12 sắc độ × 2 bão hòa) | 27 | Lược đồ |
| `27..31` | Màu (`color`) | `color5` | Tỉ lệ năm nhóm màu (Đỏ, Cam, Vàng, Lục, Lam) | 5 | Vô hướng |
| `32..34` | Màu (`color`) | `mean_col` | Màu trung bình (Lab `a'`, Lab `b'`, bão hòa `S'`) | 3 | Vô hướng |
| `35..37` | Ánh sáng (`light`) | `bright_con` | Độ sáng TB, tương phản lệch chuẩn, tương phản dải động | 3 | Vô hướng |
| `38..42` | Ánh sáng (`light`) | `glare` | Vùng sáng mạnh (diện tích, tâm `x`, tâm `y`, độ tròn, quầng) | 5 | Vô hướng |
| `43..51` | Ánh sáng (`light`) | `grid9` | Độ sáng lưới `3×3` đã trừ trung bình | 9 | Vô hướng |
| `52..53` | Bố cục (`layout`) | `horizon` | Vị trí chân trời hiệu chỉnh ($y'_h$) và độ rõ ($c_h$) | 2 | Vô hướng |
| `54..56` | Bố cục (`layout`) | `sky` | Tỉ lệ bầu trời, độ gồ ghề & tỉ lệ bậc nhảy viền trời | 3 | Vô hướng |
| `57..64` | Bố cục (`layout`) | `eoh8` | Biểu đồ hướng cạnh 8 góc | 8 | Lược đồ |
| `65..66` | Bề mặt (`surface`) | `edge_stat` | Mật độ cạnh Canny và độ sắc cạnh | 2 | Vô hướng |
| `67..68` | Bề mặt (`surface`) | `smooth_ent` | Độ mịn bề mặt (Laplace) và độ hỗn loạn mức xám (Entropy) | 2 | Vô hướng |
| `69..127` | Bề mặt (`surface`) | `lbp59` | Mẫu nhị phân cục bộ LBP (`P=8, R=1`, `nri_uniform`) | 59 | Lược đồ |
| `128..130` | Bề mặt (`surface`) | `glcm3` | GLCM 16 mức trung bình 4 góc (tương phản, đồng nhất, năng lượng) | 3 | Vô hướng |
| `131..139` | Màu 3 dải (`spatial`) | `band_top` | Dải Trên (`0..60`): 5 tỉ lệ màu + `L'`, `a'`, `b'`, `S'` | 9 | Vô hướng |
| `140..148` | Màu 3 dải (`spatial`) | `band_mid` | Dải Giữa (`60..120`): 5 tỉ lệ màu + `L'`, `a'`, `b'`, `S'` | 9 | Vô hướng |
| `149..157` | Màu 3 dải (`spatial`) | `band_bot` | Dải Dưới (`120..180`): 5 tỉ lệ màu + `L'`, `a'`, `b'`, `S'` | 9 | Vô hướng |
| **Tổng** | **5 bộ** | **16 nhóm con** | **94 lược đồ + 64 vô hướng** | **158** | — |

---

### B.5 Mục mới 2.2.5 — Màu sắc theo 3 dải ngang (Trên / Giữa / Dưới)

- **Ý tưởng**: Lược đồ màu HSV và tỉ lệ 5 nhóm màu toàn khung bỏ qua vị trí không gian của màu sắc. Trong ảnh phong cảnh, bố cục màu theo chiều dọc mang tính đặc trưng rất mạnh: chẳng hạn bãi biển thường có dải trên lam sáng (trời), dải giữa lam đậm (biển) và dải dưới vàng sáng (cát); cực quang có dải trên lục rực trên nền tối còn dải dưới tối; mùa thu có dải dưới và dải giữa cam/vàng đậm còn dải trên là bầu trời sáng. Chia khung hình thành 3 dải ngang giúp giữ lại cấu trúc màu theo chiều dọc với chi phí tính toán rất nhỏ.
- **Cách tính**: Chia khung `320×180` thành 3 dải ngang bằng nhau theo chỉ số hàng:
  - Dải Trên ($b = 1$): hàng `0..59` ($N_b = 60 \times 320 = 19.200$ điểm ảnh).
  - Dải Giữa ($b = 2$): hàng `60..119` ($N_b = 19.200$ điểm ảnh).
  - Dải Dưới ($b = 3$): hàng `120..179` ($N_b = 19.200$ điểm ảnh).

  Trên mỗi dải $\Omega_b$, tính 5 tỉ lệ nhóm màu (dùng đúng điều kiện sắc độ $H_d$ và ngưỡng hợp lệ $S \ge 40, V \ge 50$ như Mục 2.2.3) và 4 giá trị trung bình chuẩn hóa về $[0, 1]$ từ hai không gian Lab và HSV:

  $$r_{b,c} = \frac{|\{p \in \Omega_b : p \text{ thuộc nhóm màu } c\}|}{N_b}, \qquad c \in \{\text{đỏ, cam, vàng, lục, lam}\}$$

  $$\bar{L}'_b = \frac{\operatorname{mean}_{p \in \Omega_b} L(p)}{100}, \quad \bar{a}'_b = \frac{\operatorname{mean}_{p \in \Omega_b} a(p) + 128}{255}, \quad \bar{b}'_b = \frac{\operatorname{mean}_{p \in \Omega_b} b(p) + 128}{255}, \quad \bar{S}'_b = \frac{\operatorname{mean}_{p \in \Omega_b} S(p)}{255}$$

  Mỗi dải cho 9 giá trị, gộp 3 dải tạo thành vector **27 chiều** đặt ở vị trí `131..157` (`spatial`).
- **Cách đọc & minh họa**: Quan sát sự chênh lệch độ sáng $\bar{L}'$, độ bão hòa $\bar{S}'$ và tỉ lệ màu giữa 3 dải cho thấy ngay cấu trúc trời–chủ thể–mặt đất của cảnh (minh họa tại **Hình `2_2_5_mau_3_dai_ngang.png`**).

---

### B.6 Bộ công thức Equation bổ sung cho các Mục 2.3 – 2.6

*(Ký hiệu đồng bộ: $I$ ảnh xám, $I_3$ ảnh xám mờ `3×3`, $I_5$ ảnh xám mờ `5×5`, $W = 320$, $H = 180$, $N = 57.600$, $G = \sqrt{G_x^2 + G_y^2}$, $E$ tập điểm cạnh Canny.)*

- **Mục 2.3.2 (Chân trời và vị trí hiệu chỉnh theo độ rõ)**:
  $$p(r) = \frac{1}{W} \sum_{c=1}^{W} |G_y(r, c)|, \qquad r^* = \arg\max_{0{,}1H \le r \le 0{,}9H} \tilde{p}(r)$$
  $$y_h = \frac{r^* + 0{,}5}{H}, \qquad c_h = \frac{\max \tilde{p} - \operatorname{mean} \tilde{p}}{\max \tilde{p} + 10^{-6}}, \qquad y'_h = 0{,}5 + (y_h - 0{,}5)\, c_h$$
- **Mục 2.4.4 (Vùng sáng mạnh quanh nguồn chói)**:
  $$B = \{p : I_5(p) \ge 240\} \cup \{p : S(p) \ge 150,\ V(p) \ge 200\}$$
  $$A_M = \frac{|M|}{N}, \quad x_M = \frac{\bar{x} + 0{,}5}{W}, \quad y_M = \frac{\bar{y} + 0{,}5}{H}, \quad C_M = \min\!\left(1,\ \frac{4\pi A}{P^2}\right), \quad Q_M = \min\!\left(1,\ \max\!\left(0,\ \frac{\bar{I}_{\text{vành}} - \bar{I}_{\text{xa}}}{255}\right)\right)$$
- **Mục 2.5.3 & 2.5.4 (Hướng cạnh 8 cột & độ sắc cạnh)**:
  $$\theta(p) = \operatorname{atan2}(G_y(p), G_x(p)) \bmod 180^\circ, \qquad k(p) = \left\lfloor \frac{(\theta(p) + 11{,}25) \bmod 180}{22{,}5} \right\rfloor$$
  $$h_k = \sum_{p \in E,\ k(p)=k} G(p), \qquad O_k = \frac{h_k}{\sum_{j=0}^{7} h_j + 10^{-6}}, \qquad S_E = \frac{|\{p \in E : G(p) \ge 2\,T_{\text{high}}\}|}{|E|}$$
- **Mục 2.5.5 (Đường viền bầu trời)**:
  $$R_g = \frac{1}{W - 1} \sum_{c=1}^{W-1} |y_{c+1} - y_c|, \qquad R_b = \frac{|\{c : |y_{c+1} - y_c| > 0{,}05\}|}{W - 1}$$
- **Mục 2.6.2 & 2.6.3 (Độ mịn bề mặt $K = 667{,}42$ & độ hỗn loạn mức xám)**:
  $$M_s = \frac{1}{1 + K \cdot \operatorname{Var}(\nabla^2 I_3)} \quad (K = 667{,}42), \qquad E_g = -\frac{1}{8} \sum_{i=0}^{255} p_i \log_2 p_i$$
- **Mục 2.6.4 & 2.6.5 (LBP 59 cột `P=8, R=1` & GLCM 16 mức trung bình 4 góc)**:
  $$\text{LBP}(p) = \sum_{n=0}^{7} s(g_n - g_p)\, 2^n, \qquad L_j = \frac{n_j}{\sum_{i=0}^{58} n_i}$$
  $$C_g = \frac{1}{225} \sum_{i,j} P(i,j)(i-j)^2, \qquad U_g = \sum_{i,j} \frac{P(i,j)}{1+(i-j)^2}, \qquad N_g = \sqrt{\sum_{i,j} P(i,j)^2}$$

---

### B.7 Viết lại Mục 2.7 (Ghép 5 bộ, 16 nhóm con, 158 chiều) & Thêm Mục 2.8 (Chuẩn hóa trước khi lưu)

- **Mục 2.7 — Ghép các đặc trưng thành 5 bộ và 16 nhóm con**:
  Toàn bộ **158 giá trị đặc trưng** được tổ chức thành **5 bộ** (`color`: 35, `light`: 17, `layout`: 13, `surface`: 66, `spatial`: 27) để dễ diễn giải và cho phép tìm kiếm riêng từng bộ, đồng thời chia mịn thành **16 nhóm con tự nhiên** (theo Bảng 2.1) để cân bằng thang đo và gán trọng số chính xác khi ghép thành vector gộp 158 chiều (minh họa tại **Hình `2_7_bo_gop_158.png`**). Vector lưu chính thức để so khớp trong CSDL là vector đã qua bước chuẩn hóa ở Mục 2.8.
- **Mục 2.8 — Chuẩn hóa đặc trưng trước khi lưu**:
  Trên dữ liệu thực tế, miền biến thiên giữa các đặc trưng vô hướng chênh lệch rất lớn (ví dụ `glcm_tuong_phan` có `p01 = 0,00027`, `p99 = 0,00603` trong khi `hon_loan_muc_xam` nằm quanh `0,64..0,97`). Vì vậy trước khi lưu các cột vector chuẩn hóa trong CSDL:
  1. Giữ nguyên **94 chiều thuộc 3 lược đồ** (HSV 27, hướng cạnh 8, LBP 59) vì mỗi lược đồ đã có tổng bằng 1.
  2. Chuẩn hóa **64 chiều vô hướng còn lại** theo phân vị 1 ($\varphi_1$) và phân vị 99 ($\varphi_{99}$) tính trên toàn bộ 5.010 khung hình đại diện trong CSDL, rồi cắt về $[0, 1]$:
     $$x' = \min\!\left(1,\ \max\!\left(0,\ \frac{x - \varphi_1}{\varphi_{99} - \varphi_1}\right)\right)$$
  3. **Quy tắc suy biến**: Nếu $\varphi_{99} - \varphi_1 < 0{,}001$ thì dùng $(\min, \max)$; nếu vẫn nhỏ hơn $0{,}001$ thì giữ nguyên giá trị gốc. Trên tập 5.010 keyframe thực tế, cả `158/158` chiều đều có $\varphi_{99} > \varphi_1$ (không chiều nào suy biến).
  4. Lưu toàn bộ `p01`, `p99` vào bảng `feature_dim` để ảnh truy vấn dùng lại đúng cùng hệ quy chiếu. Bảng thống kê đầy đủ 64 chiều vô hướng lấy từ `report/tables/table_2_8_normalization_64.csv`.

---

## Phần C — Khung ghép Báo cáo Tổng (7 Chương) & Bảng Đối soát Nhất quán 100%

### C.1 Cấu trúc Báo cáo Tổng cuối cùng

| Chương | Nguồn nội dung chính | Ghi chú khớp nối |
| :--- | :--- | :--- |
| **Mở đầu** | Báo cáo 1 (đã sửa theo Phần A.1) | Nêu đúng 1.399 video CSDL, 158 đặc trưng, 5 bộ, 16 nhóm con |
| **Chương 1 — Mô tả dữ liệu** | Báo cáo 1 (1.1–1.4) + thay thế Phần B.1, B.2, B.3 | Kết thúc ở 1.4; chuyển 1.5 cũ sang Chương 3 |
| **Chương 2 — Đặc tả đặc trưng** | Báo cáo 1 (2.1–2.7) + Phần B.4, B.5, B.6, B.7 | Đủ 158 chiều (thêm 2.2.5 và 2.8), dùng trọn bộ 17 hình từ `visualize_features.py` |
| **Chương 3 — Trích rút & Hệ CSDL** | `TAI_LIEU_BAO_CAO_LAN_SAU.md` Mục 2 | Khớp 9 bảng, `vector(158)`, `feature_subgroup`, `search_videos`, 6/6 kiểm tra |
| **Chương 4 — Hệ thống tìm kiếm** | `TAI_LIEU_BAO_CAO_LAN_SAU.md` Mục 3 | Sơ đồ 2 luồng 11 khối (`N1`–`N6`, `T1`–`T5`), công cụ & thời gian đo thật |
| **Chương 5 — Kết quả trung gian** | `TAI_LIEU_BAO_CAO_LAN_SAU.md` Mục 4 | Chèn 17 hình phong cách Báo cáo 1 + `B1`–`B4`, `H8`, `H9` cho 3 ảnh mẫu |
| **Chương 6 — Đánh giá hệ thống** | `TAI_LIEU_BAO_CAO_LAN_SAU.md` Mục 5 | Chèn bảng `table_6_1`..`table_6_8`, `H6_1`..`H6_3` *(cập nhật thêm cột Tập B sau khi gom đủ 51 ảnh ngoài)* |
| **Chương 7 — Demo Web** | `TAI_LIEU_BAO_CAO_LAN_SAU.md` Mục 6 | Ảnh chụp giao diện `web_app.py` v8 (2 tab, 2 chế độ xem, 8 tab chi tiết) + kịch bản 5 phút |

### C.2 Bảng đối soát 15 điểm nhất quán (kiểm tra trước khi nộp Báo cáo Tổng)

| # | Mục kiểm tra | Giá trị chuẩn duy nhất xuyên suốt cả 7 Chương |
| :-: | :--- | :--- |
| 1 | Số video sạch / CSDL / Tập A | `1.450` sạch = `1.399` CSDL + `51` giữ lại Tập A (`39` nguồn, `2–3` nguồn/lớp) |
| 2 | Số khung hình đại diện CSDL | `5.010` keyframe (TB `3,58`/video; phân bố `158 / 205 / 256 / 226 / 554`) |
| 3 | Tham số chọn khung | `TAU = 0,20`, `MAX_KF = 5`, HSV `3×3×3` chia đều toàn khung |
| 4 | Kích thước khung chuẩn | Cắt giữa `16:9` → `320×180` ($N = 57.600$) |
| 5 | Tổng số chiều đặc trưng | **`158`** (`94` lược đồ + `64` vô hướng) |
| 6 | Số bộ & số nhóm con | **`5` bộ** (`color 35, light 17, layout 13, surface 66, spatial 27`) và **`16` nhóm con** |
| 7 | Cấu hình đặc trưng chốt | HSV `12×2 + 3 vô sắc`; `SKY_GRAD_THRESH = 20`; `LBP P=8, R=1`; `K = 667,42`; chân trời hiệu chỉnh $y'_h$ |
| 8 | Chuẩn hóa trước khi lưu | Phân vị `1..99` cho `64` chiều vô hướng, giữ nguyên `94` lược đồ (`0` chiều suy biến) |
| 9 | Lược đồ PostgreSQL + `pgvector` | **9 bảng** (`scene_class`, `source_video`, `video`, `keyframe`, `feature_set`, `feature_subgroup`, `feature_dim`, `query_image`, `query_result`) |
| 10 | Kiểu cột vector chính | `f_raw vector(158)`, `f_color(35)`, `f_light(17)`, `f_layout(13)`, `f_surface(66)`, `f_spatial(27)`, `f_all vector(158)` |
| 11 | Độ đo & gom video | L1 (`<+>`) trên `f_all` (16 nhóm con $w_g/s_g$), gom video bằng `min`, $S = 1/(1+D)$ |
| 12 | Hàm SQL chính | `search_videos(q vector(158), top_k int DEFAULT 5)` & `search_videos_weighted(...)` |
| 13 | Chỉ mục & benchmark | HNSW `vector_l1_ops`, `hnsw.ef_search = 100` → `0,35 ms` vs `1,68 ms` (**4,8×**), `Recall@50 = 0,9992` |
| 14 | Từ ngữ cấm còn sót | **0** chữ "dự kiến", "sẽ thử", "131 chiều", "4 bộ", "37 vô hướng", "8 bảng", "`τ = 0,15`" (trừ khi trích lại làm mốc so sánh E5/C0) |
| 15 | Bộ hình minh họa Chương 2 & 5 | Đều sinh thống nhất từ `visualize_features.py` (17 PNG) và `explain_query.py` |
