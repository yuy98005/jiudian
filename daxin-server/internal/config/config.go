package config

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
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
	DrawBackfillScanHours   int
	AuthAllowEmptyPassword  bool
	AdminToken              string
	SessionBridgeSecret     string
	BridgeStateFile         string

	databaseURLConfigured     bool
	dbPasswordConfigured      bool
	jwtSecretConfigured       bool
	authAllowEmptyPasswordRaw string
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
		Port:                      getenv("DAXIN_PORT", "19000"),
		DatabaseURL:               databaseURL,
		RedisAddr:                 getenv("DAXIN_REDIS_ADDR", "127.0.0.1:6379"),
		JWTSecret:                 getenv("DAXIN_JWT_SECRET", "dev-secret-change-in-prod"),
		Env:                       env,
		DrawSource:                getenv("DAXIN_DRAW_SOURCE", "auto"),
		DrawOfficialBaseURL:       getenv("DAXIN_DRAW_OFFICIAL_BASE_URL", "https://m01.cc138008.com"),
		DrawOfficialFallbackSec:   getenvInt("DAXIN_DRAW_OFFICIAL_FALLBACK_SEC", 20),
		DrawOfficialProxy:         getenv("DAXIN_DRAW_OFFICIAL_PROXY", ""),
		DrawBackfillScanHours:     getenvInt("DAXIN_DRAW_BACKFILL_SCAN_HOURS", 72),
		AuthAllowEmptyPassword:    allowLegacyEmptyPassword,
		AdminToken:                getenv("DAXIN_ADMIN_TOKEN", ""),
		SessionBridgeSecret:       getenv("DAXIN_SESSION_BRIDGE_SECRET", ""),
		BridgeStateFile:           getenv("DAXIN_BRIDGE_STATE_FILE", ""),
		databaseURLConfigured:     os.Getenv("DAXIN_DATABASE_URL") != "",
		dbPasswordConfigured:      dbPass != "",
		jwtSecretConfigured:       os.Getenv("DAXIN_JWT_SECRET") != "",
		authAllowEmptyPasswordRaw: legacyRaw,
	}
}

func secretProblem(name, value string, configured bool, forbidden ...string) string {
	if !configured || value == "" {
		return name + " missing"
	}
	for _, item := range forbidden {
		if value == item {
			return name + " uses development default"
		}
	}
	if len(value) < 32 {
		return name + " too short"
	}
	return ""
}

func bridgeStateProblem(path string) string {
	const key = "DAXIN_BRIDGE_STATE_FILE"
	if path == "" {
		return key + " missing"
	}
	if !filepath.IsAbs(path) {
		return key + " must be an absolute path"
	}
	if info, err := os.Stat(path); err != nil || !info.Mode().IsRegular() {
		return key + " must be a readable regular file"
	}
	data, err := os.ReadFile(path)
	if err != nil {
		return key + " must be a readable regular file"
	}
	var state map[string]json.RawMessage
	if json.Unmarshal(data, &state) != nil || state == nil {
		return key + " must contain a JSON object"
	}
	return ""
}

// Validate 是上线启动门禁。dev 只拒绝无法解释的枚举；prod 额外要求显式密钥、
// DB 配置、official 开奖，并禁止开发空密码开关，避免错误配置静默带病启动。
func (c *Config) Validate() error {
	problems := []string{}
	port, err := strconv.Atoi(c.Port)
	if err != nil || port < 1 || port > 65535 {
		problems = append(problems, "DAXIN_PORT invalid")
	}
	switch c.Env {
	case "dev", "test", "prod":
	default:
		problems = append(problems, "DAXIN_ENV invalid")
	}
	switch c.DrawSource {
	case "official", "auto", "local":
	default:
		problems = append(problems, "DAXIN_DRAW_SOURCE invalid")
	}
	if c.Env != "prod" {
		if len(problems) > 0 {
			return errors.New(strings.Join(problems, "; "))
		}
		return nil
	}

	if c.DrawSource != "official" {
		problems = append(problems, "DAXIN_DRAW_SOURCE must be official in prod")
	}
	if c.authAllowEmptyPasswordRaw != "false" {
		problems = append(problems, "DAXIN_AUTH_ALLOW_EMPTY_PASSWORD must be explicitly false in prod")
	}
	if !c.databaseURLConfigured && !c.dbPasswordConfigured {
		problems = append(problems, "DAXIN_DATABASE_URL or DAXIN_DB_PASSWORD missing")
	}
	if problem := bridgeStateProblem(c.BridgeStateFile); problem != "" {
		problems = append(problems, problem)
	}
	for _, problem := range []string{
		secretProblem("DAXIN_JWT_SECRET", c.JWTSecret, c.jwtSecretConfigured, "dev-secret-change-in-prod"),
		secretProblem("DAXIN_ADMIN_TOKEN", c.AdminToken, c.AdminToken != ""),
		secretProblem("DAXIN_SESSION_BRIDGE_SECRET", c.SessionBridgeSecret, c.SessionBridgeSecret != ""),
	} {
		if problem != "" {
			problems = append(problems, problem)
		}
	}
	if len(problems) > 0 {
		return errors.New(strings.Join(problems, "; "))
	}
	return nil
}
