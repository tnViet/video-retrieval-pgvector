-- 01_schema.sql
-- Luoc do 9 bang cho He CSDL da phuong tien luu tru & tim kiem video phong canh (158 chieu, 5 bo, 16 nhom con)

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS scene_class (
    class_id    SMALLINT PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,      -- 'Antarctica'
    name_vi     TEXT NOT NULL,             -- 'Nam Cuc'
    group_name  TEXT                       -- nhom de nham o Muc 1.3, co the rong
);

CREATE TABLE IF NOT EXISTS source_video (
    source_id   TEXT PRIMARY KEY,          -- ma YouTube 11 ky tu
    url         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS video (
    video_id    SERIAL PRIMARY KEY,
    class_id    SMALLINT NOT NULL REFERENCES scene_class(class_id),
    source_id   TEXT NOT NULL REFERENCES source_video(source_id),
    clip_no     SMALLINT NOT NULL,         -- so thu tu clip trong video nguon
    file_path   TEXT NOT NULL UNIQUE,
    duration    REAL,
    width       INT,
    height      INT,
    fps         REAL,
    n_keyframes SMALLINT
);

CREATE TABLE IF NOT EXISTS keyframe (
    keyframe_id SERIAL PRIMARY KEY,
    video_id    INT NOT NULL REFERENCES video(video_id) ON DELETE CASCADE,
    time_sec    REAL NOT NULL,
    image_path  TEXT NOT NULL,
    f_raw       vector(158) NOT NULL,      -- 158 gia tri goc
    f_color     vector(35),                -- 5 bo sau chuan hoa phan vi
    f_light     vector(17),
    f_layout    vector(13),
    f_surface   vector(66),
    f_spatial   vector(27),                -- bo mau 3 dai ngang (Tren/Giua/Duoi)
    f_all       vector(158),               -- 16 nhom con da nhan w_g/s_g, dung de tim kiem L1
    UNIQUE (video_id, time_sec)
);

CREATE TABLE IF NOT EXISTS feature_set (
    set_name    TEXT PRIMARY KEY,          -- color, light, layout, surface, spatial
    first_dim   SMALLINT NOT NULL,         -- 0, 35, 52, 65, 131
    n_dims      SMALLINT NOT NULL,         -- 35, 17, 13, 66, 27
    scale       REAL,                      -- thang s cua bo
    weight      REAL                       -- tong trong so w cua bo
);

CREATE TABLE IF NOT EXISTS feature_subgroup (
    subgroup_name TEXT PRIMARY KEY,        -- 16 nhom con (hsv27, color5, ..., band_bot)
    set_name      TEXT NOT NULL REFERENCES feature_set(set_name),
    first_dim     SMALLINT NOT NULL,
    n_dims        SMALLINT NOT NULL,
    scale         REAL,                    -- thang s_g tren 10.000 cap khung khac video
    weight        REAL                     -- trong so w_g (tong 16 nhom = 1.0)
);

CREATE TABLE IF NOT EXISTS feature_dim (
    dim_index   SMALLINT PRIMARY KEY,      -- 0..157
    name        TEXT NOT NULL UNIQUE,      -- hsv_0, do_sang_tb, ..., dai_duoi_s
    set_name    TEXT NOT NULL REFERENCES feature_set(set_name),
    is_hist     BOOLEAN NOT NULL,
    p01         REAL,                      -- phan vi 1 (0 voi luoc do)
    p99         REAL                       -- phan vi 99 (1 voi luoc do)
);

CREATE TABLE IF NOT EXISTS query_image (
    query_id    SERIAL PRIMARY KEY,
    class_id    SMALLINT NOT NULL REFERENCES scene_class(class_id),
    query_set   TEXT NOT NULL CHECK (query_set IN ('A', 'B')),
    source_id   TEXT REFERENCES source_video(source_id),  -- chi co o tap A
    file_path   TEXT NOT NULL UNIQUE,
    f_raw       vector(158)
);

CREATE TABLE IF NOT EXISTS query_result (
    query_id    INT REFERENCES query_image(query_id) ON DELETE CASCADE,
    config      TEXT,                      -- ten cau hinh thi nghiem
    rank_no     SMALLINT,
    video_id    INT REFERENCES video(video_id) ON DELETE CASCADE,
    dist        REAL,
    PRIMARY KEY (query_id, config, rank_no)
);
