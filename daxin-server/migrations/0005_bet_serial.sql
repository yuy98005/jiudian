-- M3 契约补齐：原站注单 SerialNo 是可展示/查询的独立流水号，不等于内部 id。
ALTER TABLE bets ADD COLUMN IF NOT EXISTS serial_no BIGINT NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS idx_bets_serial ON bets(serial_no);
