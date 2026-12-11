CREATE TABLE IF NOT EXISTS game_market_controls (
  game_id INT NOT NULL,
  market_type_id INT NOT NULL,
  is_paused BOOLEAN NOT NULL,
  PRIMARY KEY (game_id, market_type_id)
);
