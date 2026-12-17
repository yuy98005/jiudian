package auth

import (
	"bytes"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
	"golang.org/x/crypto/bcrypt"
)

func TestStandardJWTAccessAndRefreshTypes(t *testing.T) {
	h := NewHandler(nil, "unit-secret")
	h.now = time.Now
	access, err := h.signToken(123, "access", time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	refresh, err := h.signToken(123, "refresh", time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	if id, ok := h.ParseToken(access); !ok || id != 123 {
		t.Fatalf("access parse id=%d ok=%v", id, ok)
	}
	if _, ok := h.ParseToken(refresh); ok {
		t.Fatal("refresh token must not authenticate as access token")
	}
	if id, ok := h.parseTypedToken(refresh, "refresh"); !ok || id != 123 {
		t.Fatalf("refresh parse id=%d ok=%v", id, ok)
	}
	if _, ok := h.parseTypedToken(access, "refresh"); ok {
		t.Fatal("access token must not authenticate as refresh token")
	}
}

func TestBcryptVerificationAndEmptyHashGate(t *testing.T) {
	hash, err := bcrypt.GenerateFromPassword([]byte("correct horse"), bcrypt.MinCost)
	if err != nil {
		t.Fatal(err)
	}
	account := Account{PasswordHash: string(hash)}
	h := NewHandler(nil, "unit-secret")
	if !h.VerifyPassword(account, "correct horse") {
		t.Fatal("bcrypt correct password rejected")
	}
	if h.VerifyPassword(account, "wrong") {
		t.Fatal("bcrypt wrong password accepted")
	}
	empty := Account{PasswordHash: ""}
	if h.VerifyPassword(empty, "anything") {
		t.Fatal("empty password hash must be denied when legacy gate is off")
	}
	legacy := NewHandler(nil, "unit-secret", true)
	if !legacy.VerifyPassword(empty, "anything") {
		t.Fatal("legacy dev gate did not allow empty password hash")
	}
}

func TestRefreshEndpointRotatesTokenPair(t *testing.T) {
	gin.SetMode(gin.TestMode)
	h := NewHandler(nil, "unit-secret")
	router := gin.New()
	h.RegisterRoutes(router)
	refresh, err := h.signToken(123, "refresh", time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	payload, _ := json.Marshal(map[string]string{"refreshToken": refresh})
	req := httptest.NewRequest(http.MethodPost, "/api/auth/refresh", bytes.NewReader(payload))
	req.Header.Set("Content-Type", "application/json")
	recorder := httptest.NewRecorder()
	router.ServeHTTP(recorder, req)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status=%d body=%s", recorder.Code, recorder.Body.String())
	}
	var response struct {
		Status int `json:"Status"`
		Data   struct {
			Token        string `json:"Token"`
			RefreshToken string `json:"RefreshToken"`
			ExpiresIn    int64  `json:"ExpiresIn"`
		} `json:"Data"`
	}
	if err := json.Unmarshal(recorder.Body.Bytes(), &response); err != nil {
		t.Fatal(err)
	}
	if response.Status != 1 || response.Data.Token == "" || response.Data.RefreshToken == "" || response.Data.ExpiresIn <= 0 {
		t.Fatalf("bad refresh response: %+v body=%s", response, recorder.Body.String())
	}
	if _, ok := h.ParseToken(response.Data.Token); !ok {
		t.Fatal("rotated access token does not parse")
	}
}

func TestBridgeSessionCookieValidation(t *testing.T) {
	secret := "bridge-secret"
	now := time.Unix(1800000000, 0)
	payload := "123.1800003600"
	mac := hmac.New(sha256.New, []byte(secret))
	mac.Write([]byte(payload))
	valid := payload + "." + hex.EncodeToString(mac.Sum(nil))
	if id, ok := ParseBridgeSessionCookie(valid, secret, now); !ok || id != 123 {
		t.Fatalf("valid bridge cookie id=%d ok=%v", id, ok)
	}
	if _, ok := ParseBridgeSessionCookie("123.1800003600.bad", secret, now); ok {
		t.Fatal("forged bridge cookie accepted")
	}
	expiredPayload := "123.1799999999"
	mac = hmac.New(sha256.New, []byte(secret))
	mac.Write([]byte(expiredPayload))
	expired := expiredPayload + "." + hex.EncodeToString(mac.Sum(nil))
	if _, ok := ParseBridgeSessionCookie(expired, secret, now); ok {
		t.Fatal("expired bridge cookie accepted")
	}
}

func TestActiveBridgeSessionRequiresLiveIssuerBoundState(t *testing.T) {
	h := NewHandler(nil, "test-jwt")
	h.now = func() time.Time { return time.Unix(1800000000, 0) }
	state := filepath.Join(t.TempDir(), "state.json")
	h.SetBridgeStateFile(state)
	const secret = "test-bridge"
	const sid = "0123456789abcdef0123456789abcdef"
	const otherSID = "abcdef0123456789abcdef0123456789"
	sign := func(payload string) string {
		mac := hmac.New(sha256.New, []byte(secret))
		mac.Write([]byte(payload))
		return payload + "." + hex.EncodeToString(mac.Sum(nil))
	}
	active := sign("123.test%2Eaccount.1800003600.member." + sid)
	write := func(body string) {
		t.Helper()
		if err := os.WriteFile(state, []byte(body), 0600); err != nil {
			t.Fatal(err)
		}
	}
	check := func(value, issuer string, want bool) {
		t.Helper()
		id, name, ok := h.ParseBridgeFor(value, secret, issuer)
		if ok != want || (want && (id != 123 || name != "test.account")) {
			t.Fatal("unexpected bridge validation result")
		}
	}
	check(active, "member", false)
	write(`{"member_sessions":{"` + sid + `":{"MemberId":123,"Issuer":"member","Revoked":false}}}`)
	check(active, "member", true)
	check(active, "agent", false)
	check(sign("123.test%2Eaccount.1800003600.agent."+sid), "agent", false)
	check(sign("123.test%2Eaccount.1800000000.member."+sid), "member", false)
	check(sign("123.1800003600"), "member", false)
	write(`{"member_sessions":{"` + sid + `":{"MemberId":123,"Issuer":"member","Revoked":true},"` +
		otherSID + `":{"MemberId":456,"Issuer":"agent","Revoked":false}}}`)
	check(active, "member", false)
	other := sign("456.other.1800003600.agent." + otherSID)
	if id, _, ok := h.ParseBridgeFor(other, secret, "admin", "agent"); !ok || id != 456 {
		t.Fatal("revoking one session affected an unrelated account")
	}
	write(`{"member_sessions":`)
	check(active, "member", false)
}

func TestAdminBridgeKeepsCompanyIdentityWhenOneOperatorIsRevoked(t *testing.T) {
	h := NewHandler(nil, "test-jwt")
	h.now = func() time.Time { return time.Unix(1800000000, 0) }
	state := filepath.Join(t.TempDir(), "state.json")
	h.SetBridgeStateFile(state)
	const secret = "test-bridge"
	const oldSID = "0123456789abcdef0123456789abcdef"
	const newSID = "abcdef0123456789abcdef0123456789"
	const otherSID = "fedcba9876543210fedcba9876543210"
	sign := func(payload string) string {
		mac := hmac.New(sha256.New, []byte(secret))
		mac.Write([]byte(payload))
		return payload + "." + hex.EncodeToString(mac.Sum(nil))
	}
	body := `{"member_sessions":{` +
		`"` + oldSID + `":{"MemberId":0,"Issuer":"admin","Revoked":true},` +
		`"` + newSID + `":{"MemberId":0,"Issuer":"admin","Revoked":false,"OperatorAccount":"QaA"},` +
		`"` + otherSID + `":{"MemberId":0,"Issuer":"admin","Revoked":false,"OperatorAccount":"QaB"}}}`
	if err := os.WriteFile(state, []byte(body), 0600); err != nil {
		t.Fatal(err)
	}
	old := sign("0..1800003600.admin." + oldSID)
	fresh := sign("0..1800003600.admin." + newSID)
	other := sign("0..1800003600.admin." + otherSID)
	if id, name, ok := h.ParseBridgeFor(old, secret, "admin"); ok || id != 0 || name != "" {
		t.Fatalf("revoked admin bridge accepted id=%d name=%q ok=%v", id, name, ok)
	}
	if id, name, ok := h.ParseBridgeFor(fresh, secret, "admin"); !ok || id != 0 || name != "" {
		t.Fatalf("new admin bridge id=%d name=%q ok=%v", id, name, ok)
	}
	if id, name, ok := h.ParseBridgeFor(other, secret, "admin"); !ok || id != 0 || name != "" {
		t.Fatalf("other operator bridge id=%d name=%q ok=%v", id, name, ok)
	}
	if _, _, ok := h.ParseBridgeFor(sign("7..1800003600.admin."+newSID), secret, "admin"); ok {
		t.Fatal("non-zero admin id accepted")
	}
	if _, _, ok := h.ParseBridgeFor(sign("0.operator.1800003600.admin."+newSID), secret, "admin"); ok {
		t.Fatal("named admin bridge accepted")
	}
}

func TestBridgeStateUnavailableDoesNotAffectJWT(t *testing.T) {
	h := NewHandler(nil, "test-jwt")
	h.now = func() time.Time { return time.Unix(1800000000, 0) }
	h.SetBridgeStateFile(filepath.Join(t.TempDir(), "missing-state.json"))
	token, err := h.signToken(123, "access", time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	if id, ok := h.ParseToken(token); !ok || id != 123 {
		t.Fatalf("JWT rejected while bridge state unavailable: id=%d ok=%v", id, ok)
	}
	if _, _, ok := h.ParseBridgeFor("malformed", "test-bridge", "member"); ok {
		t.Fatal("bridge accepted while its state file is unavailable")
	}
}
