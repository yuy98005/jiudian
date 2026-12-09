package config

import (
	"fmt"
	"os"
)

// Config 从环境变量读取，密钥不落盘。
type Config struct {
	Port                    string
	DatabaseURL             string
	RedisAddr               string
	JWTSecret               string
	Env                     string
	DrawSource              string
	DrawOfficialBaseURL     string
	DrawOfficialFallbackSec int
	DrawOfficialProxy       string
	AuthAllowEmptyPassword  bool
	AdminToken              string
	SessionBridgeSecret     string
}

func getenv(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func getenvInt(key string, def int) int {
	if v := os.Getenv(key); v != "" {
		var n int
		if _, err := fmt.Sscanf(v, "%d", &n); err == nil && n >= 0 {
			return n
		}
	}
	return def
}

// Load 读取配置。DAXIN_DB_PASSWORD/DAXIN_DATABASE_URL 由环境注入，禁止把环境密码作为源码默认值。
func Load() *Config {
	dbPass := getenv("DAXIN_DB_PASSWORD", "")
	env := getenv("DAXIN_ENV", "dev")
	legacyRaw := getenv("DAXIN_AUTH_ALLOW_EMPTY_PASSWORD", "")
	allowLegacyEmptyPassword := legacyRaw == "true" || (legacyRaw == "" && env != "prod")
	databaseURL := getenv("DAXIN_DATABASE_URL", "")
	if databaseURL == "" {
		databaseURL = "host=127.0.0.1 port=5432 user=daxin dbname=daxin sslmode=disable"
		if dbPass != "" {
			databaseURL = "host=127.0.0.1 port=5432 user=daxin password=" + dbPass + " dbname=daxin sslmode=disable"
		}
	}
	return &Config{
		Port:                    getenv("DAXIN_PORT", "19000"),
		DatabaseURL:             databaseURL,
		RedisAddr:               getenv("DAXIN_REDIS_ADDR", "127.0.0.1:6379"),
		JWTSecret:               getenv("DAXIN_JWT_SECRET", "dev-secret-change-in-prod"),
		Env:                     env,
		DrawSource:              getenv("DAXIN_DRAW_SOURCE", "auto"),
		DrawOfficialBaseURL:     getenv("DAXIN_DRAW_OFFICIAL_BASE_URL", "https://m01.cc138008.com"),
		DrawOfficialFallbackSec: getenvInt("DAXIN_DRAW_OFFICIAL_FALLBACK_SEC", 20),
		DrawOfficialProxy:       getenv("DAXIN_DRAW_OFFICIAL_PROXY", ""),
		AuthAllowEmptyPassword:  allowLegacyEmptyPassword,
		AdminToken:              getenv("DAXIN_ADMIN_TOKEN", ""),
		SessionBridgeSecret:     getenv("DAXIN_SESSION_BRIDGE_SECRET", ""),
	}
}
