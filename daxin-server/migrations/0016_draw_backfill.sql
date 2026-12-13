-- 0016: 开奖追溯回补任务表
-- scheduler 内存重试队列在重启后丢失，且无启动时历史缺口扫描；
-- 本表把单期补取状态持久化，使停机窗口与零散缺期在恢复后可追溯回补。
-- 状态机：pending（待补/重试中）→ done（已落库）| expired（超出期限放弃）。
-- 任务行只记录补取进度，开奖号码仍唯一写入 draws，不回填覆盖已定结果。

CREATE TABLE IF NOT EXISTS draw_backfill_tasks (
  game_id          INT NOT NULL,
  period_no        VARCHAR(32) NOT NULL,
  state            VARCHAR(16) NOT NULL DEFAULT 'pending'
                   CHECK (state IN ('pending', 'done', 'expired')),
  attempts         INT NOT NULL DEFAULT 0,
  first_failure_at TIMESTAMPTZ,
  next_retry_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_error       TEXT NOT NULL DEFAULT '',
  finished_at      TIMESTAMPTZ,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (game_id, period_no)
);

CREATE INDEX IF NOT EXISTS idx_draw_backfill_due
  ON draw_backfill_tasks (state, next_retry_at);

ALTER TABLE draw_backfill_tasks OWNER TO daxin;

INSERT INTO schema_migrations (version, note)
VALUES ('0016_draw_backfill.sql', 'persistent draw backfill retry tasks')
ON CONFLICT (version) DO NOTHING;
