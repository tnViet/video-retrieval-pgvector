-- 03_index.sql
-- Chi muc khoa ngoai va chi muc HNSW tren vector gop f_all voi khoang cach L1 (Muc 6.6)

CREATE INDEX IF NOT EXISTS idx_video_class_id ON video(class_id);
CREATE INDEX IF NOT EXISTS idx_video_source_id ON video(source_id);
CREATE INDEX IF NOT EXISTS idx_keyframe_video_id ON keyframe(video_id);

DROP INDEX IF EXISTS keyframe_f_all_hnsw;
CREATE INDEX keyframe_f_all_hnsw ON keyframe USING hnsw (f_all vector_l1_ops);
