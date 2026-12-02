-- 02_functions.sql
-- Ham tim kiem video tuong dong bang toan tu L1 (<+>) cua pgvector (158 chieu, 5 bo, 16 nhom con)

DROP FUNCTION IF EXISTS search_videos(vector(131), int);
DROP FUNCTION IF EXISTS search_videos_weighted(
    vector(35), vector(17), vector(13), vector(66),
    double precision, double precision, double precision, double precision,
    double precision, double precision, double precision, double precision,
    int
);

CREATE OR REPLACE FUNCTION search_videos(q vector(158), top_k int DEFAULT 5)
RETURNS TABLE (
    video_id    int,
    class_name  text,
    file_path   text,
    keyframe_id int,
    time_sec    real,
    dist        double precision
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

-- Ham tim kiem tuy chinh theo trong so 5 bo (dung cho demo / so sanh tung bo)
CREATE OR REPLACE FUNCTION search_videos_weighted(
    q_color   vector(35),
    q_light   vector(17),
    q_layout  vector(13),
    q_surface vector(66),
    q_spatial vector(27),
    w_color   double precision,
    w_light   double precision,
    w_layout  double precision,
    w_surface double precision,
    w_spatial double precision,
    s_color   double precision,
    s_light   double precision,
    s_layout  double precision,
    s_surface double precision,
    s_spatial double precision,
    top_k     int DEFAULT 5
)
RETURNS TABLE (
    video_id    int,
    class_name  text,
    file_path   text,
    keyframe_id int,
    time_sec    real,
    dist        double precision
)
LANGUAGE sql STABLE AS $$
    SELECT v.video_id, c.name, v.file_path, b.keyframe_id, b.time_sec, b.dist
    FROM (
        SELECT DISTINCT ON (kf.video_id)
               kf.video_id,
               kf.keyframe_id,
               kf.time_sec,
               w_color   * (kf.f_color   <+> q_color)   / s_color   +
               w_light   * (kf.f_light   <+> q_light)   / s_light   +
               w_layout  * (kf.f_layout  <+> q_layout)  / s_layout  +
               w_surface * (kf.f_surface <+> q_surface) / s_surface +
               w_spatial * (kf.f_spatial <+> q_spatial) / s_spatial AS dist
        FROM keyframe kf
        ORDER BY kf.video_id, dist
    ) b
    JOIN video v ON v.video_id = b.video_id
    JOIN scene_class c ON c.class_id = v.class_id
    ORDER BY b.dist, v.video_id
    LIMIT top_k;
$$;
