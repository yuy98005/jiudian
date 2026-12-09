-- M2 收尾：开奖结果来源与更新时间（local/official/manual 同源落库）
ALTER TABLE draws ADD COLUMN IF NOT EXISTS source VARCHAR(16) NOT NULL DEFAULT 'local';
ALTER TABLE draws ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
