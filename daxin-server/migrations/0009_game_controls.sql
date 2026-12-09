-- 人工开收盘状态。is_open=false 表示运营手动关盘，优先级高于自然营业窗口。
CREATE TABLE IF NOT EXISTS game_controls (
  game_id    INT PRIMARY KEY,
  is_open    BOOLEAN NOT NULL DEFAULT TRUE,
  updated_by VARCHAR(64) NOT NULL DEFAULT '',
  reason     VARCHAR(255) NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO game_controls (game_id) VALUES
 (2001),(2002),(2003),(2102),(2103),(2202),(2203),(2300),(2301)
ON CONFLICT (game_id) DO NOTHING;
