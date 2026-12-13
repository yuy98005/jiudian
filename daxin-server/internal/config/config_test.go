package config

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

var configKeys = []string{
	"DAXIN_PORT", "DAXIN_DATABASE_URL", "DAXIN_DB_PASSWORD", "DAXIN_REDIS_ADDR",
	"DAXIN_JWT_SECRET", "DAXIN_ENV", "DAXIN_DRAW_SOURCE", "DAXIN_DRAW_OFFICIAL_BASE_URL",
	"DAXIN_DRAW_OFFICIAL_FALLBACK_SEC", "DAXIN_DRAW_OFFICIAL_PROXY",
	"DAXIN_AUTH_ALLOW_EMPTY_PASSWORD", "DAXIN_ADMIN_TOKEN", "DAXIN_SESSION_BRIDGE_SECRET",
	"DAXIN_BRIDGE_STATE_FILE",
}

func cleanConfigEnv(t *testing.T) {
	t.Helper()
	for _, key := range configKeys {
		t.Setenv(key, "")
	}
}

func validProdEnv(t *testing.T) map[string]string {
	t.Helper()
	path := filepath.Join(t.TempDir(), "state.json")
	if err := os.WriteFile(path, []byte(`{"member_sessions":{}}`), 0600); err != nil {
		t.Fatal(err)
	}
	return map[string]string{
		"DAXIN_ENV":                       "prod",
		"DAXIN_DRAW_SOURCE":               "official",
		"DAXIN_AUTH_ALLOW_EMPTY_PASSWORD": "false",
		"DAXIN_DB_PASSWORD":               "db-password-explicit",
		"DAXIN_JWT_SECRET":                strings.Repeat("j", 48),
		"DAXIN_ADMIN_TOKEN":               strings.Repeat("a", 48),
		"DAXIN_SESSION_BRIDGE_SECRET":     strings.Repeat("b", 64),
		"DAXIN_BRIDGE_STATE_FILE":         path,
	}
}

func loadWithEnv(t *testing.T, overrides map[string]string) *Config {
	t.Helper()
	cleanConfigEnv(t)
	for key, value := range overrides {
		t.Setenv(key, value)
	}
	return Load()
}

func TestValidateProdValidConfig(t *testing.T) {
	cfg := loadWithEnv(t, validProdEnv(t))
	if err := cfg.Validate(); err != nil {
		t.Fatalf("valid prod config rejected: %v", err)
	}
}

func TestValidateProdRejectsUnsafeOrMissingConfig(t *testing.T) {
	cases := []struct {
		name    string
		mutate  map[string]string
		drop    string
		wantErr string
	}{
		{name: "empty password switch", mutate: map[string]string{"DAXIN_AUTH_ALLOW_EMPTY_PASSWORD": "true"}, wantErr: "DAXIN_AUTH_ALLOW_EMPTY_PASSWORD"},
		{name: "auto draw source", mutate: map[string]string{"DAXIN_DRAW_SOURCE": "auto"}, wantErr: "must be official"},
		{name: "local draw source", mutate: map[string]string{"DAXIN_DRAW_SOURCE": "local"}, wantErr: "must be official"},
		{name: "unknown draw source", mutate: map[string]string{"DAXIN_DRAW_SOURCE": "typo"}, wantErr: "DAXIN_DRAW_SOURCE invalid"},
		{name: "default jwt secret", mutate: map[string]string{"DAXIN_JWT_SECRET": "dev-secret-change-in-prod"}, wantErr: "development default"},
		{name: "short admin token", mutate: map[string]string{"DAXIN_ADMIN_TOKEN": "short"}, wantErr: "DAXIN_ADMIN_TOKEN too short"},
		{name: "missing empty password switch", drop: "DAXIN_AUTH_ALLOW_EMPTY_PASSWORD", wantErr: "DAXIN_AUTH_ALLOW_EMPTY_PASSWORD must be explicitly false"},
		{name: "invalid env", mutate: map[string]string{"DAXIN_ENV": "production"}, wantErr: "DAXIN_ENV invalid"},
		{name: "missing db password", drop: "DAXIN_DB_PASSWORD", wantErr: "DAXIN_DATABASE_URL or DAXIN_DB_PASSWORD missing"},
		{name: "missing jwt", drop: "DAXIN_JWT_SECRET", wantErr: "DAXIN_JWT_SECRET missing"},
		{name: "missing admin token", drop: "DAXIN_ADMIN_TOKEN", wantErr: "DAXIN_ADMIN_TOKEN missing"},
		{name: "missing bridge secret", drop: "DAXIN_SESSION_BRIDGE_SECRET", wantErr: "DAXIN_SESSION_BRIDGE_SECRET missing"},
		{name: "missing bridge state", drop: "DAXIN_BRIDGE_STATE_FILE", wantErr: "DAXIN_BRIDGE_STATE_FILE missing"},
		{name: "relative bridge state", mutate: map[string]string{"DAXIN_BRIDGE_STATE_FILE": "state.json"}, wantErr: "absolute path"},
		{name: "directory bridge state", mutate: map[string]string{"DAXIN_BRIDGE_STATE_FILE": t.TempDir()}, wantErr: "readable regular file"},
		{name: "nonexistent bridge state", mutate: map[string]string{"DAXIN_BRIDGE_STATE_FILE": filepath.Join(t.TempDir(), "missing.json")}, wantErr: "readable regular file"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			env := validProdEnv(t)
			for key, value := range tc.mutate {
				env[key] = value
			}
			if tc.drop != "" {
				delete(env, tc.drop)
			}
			cfg := loadWithEnv(t, env)
			err := cfg.Validate()
			if err == nil || !strings.Contains(err.Error(), tc.wantErr) {
				t.Fatalf("Validate err=%v want substring %q", err, tc.wantErr)
			}
		})
	}
}

func TestValidateProdRejectsInvalidBridgeStateContent(t *testing.T) {
	env := validProdEnv(t)
	if err := os.WriteFile(env["DAXIN_BRIDGE_STATE_FILE"], []byte(`[]`), 0600); err != nil {
		t.Fatal(err)
	}
	if err := loadWithEnv(t, env).Validate(); err == nil || !strings.Contains(err.Error(), "must contain a JSON object") {
		t.Fatalf("invalid bridge state err=%v", err)
	}
}

func TestValidateDevStillRejectsUnknownDrawSource(t *testing.T) {
	cfg := loadWithEnv(t, map[string]string{"DAXIN_ENV": "dev", "DAXIN_DRAW_SOURCE": "typo"})
	if err := cfg.Validate(); err == nil || !strings.Contains(err.Error(), "DAXIN_DRAW_SOURCE invalid") {
		t.Fatalf("dev invalid draw err=%v", err)
	}
}

func TestValidateDevAllowsLocalTestDefaults(t *testing.T) {
	cfg := loadWithEnv(t, map[string]string{"DAXIN_ENV": "dev"})
	if err := cfg.Validate(); err != nil {
		t.Fatalf("dev defaults rejected: %v", err)
	}
}
