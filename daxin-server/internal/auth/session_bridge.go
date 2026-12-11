package auth

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"
)

func parseActiveBridgeSession(value, secret, stateFile string, now time.Time) (int64, string, string, bool) {
	parts := strings.Split(value, ".")
	if len(parts) != 6 || secret == "" || stateFile == "" {
		return 0, "", "", false
	}
	mid, err := strconv.ParseInt(parts[0], 10, 64)
	if err != nil || mid < 0 {
		return 0, "", "", false
	}
	name, err := url.QueryUnescape(parts[1])
	if err != nil {
		return 0, "", "", false
	}
	expiry, err := strconv.ParseInt(parts[2], 10, 64)
	if err != nil || now.Unix() >= expiry {
		return 0, "", "", false
	}
	issuer, sid := parts[3], parts[4]
	switch issuer {
	case "admin":
		if mid != 0 || name != "" {
			return 0, "", "", false
		}
	case "agent", "member":
		if mid == 0 {
			return 0, "", "", false
		}
	default:
		return 0, "", "", false
	}
	if _, err := hex.DecodeString(sid); err != nil || len(sid) != 32 {
		return 0, "", "", false
	}
	mac := hmac.New(sha256.New, []byte(secret))
	mac.Write([]byte(strings.Join(parts[:5], ".")))
	sig, err := hex.DecodeString(parts[5])
	if err != nil || !hmac.Equal(sig, mac.Sum(nil)) {
		return 0, "", "", false
	}
	// Re-read the atomically replaced sim snapshot; do not cache a prior active session.
	data, err := os.ReadFile(stateFile)
	if err != nil {
		return 0, "", "", false
	}
	var state struct {
		Sessions map[string]struct {
			MemberID *int64
			Issuer   string
			Revoked  *bool
		} `json:"member_sessions"`
	}
	if err := json.Unmarshal(data, &state); err != nil {
		return 0, "", "", false
	}
	row := state.Sessions[sid]
	if row.MemberID == nil || *row.MemberID != mid || row.Issuer != issuer || row.Revoked == nil || *row.Revoked {
		return 0, "", "", false
	}
	return mid, name, issuer, true
}

// ParseBridgeSessionCookie 校验 Python 仿真登录后签发的短期会话桥接 cookie（只要 id）。
func ParseBridgeSessionCookie(value string, secret string, now time.Time) (int64, bool) {
	id, _, ok := ParseBridgeSession(value, secret, now)
	return id, ok
}

// ParseBridgeSession 校验桥接 cookie，返回 (member_id, 账号名, ok)。
// 兼容两种格式：
//
//	member_id.expiry.sig            （旧）
//	member_id.account_name.expiry.sig（新；account_name 可为空，URL 转义）
//
// member_id=0 表示公司/总控。sim 账号 id 与本地库 id 可能不同，调用方按账号名兜底解析。
func ParseBridgeSession(value string, secret string, now time.Time) (int64, string, bool) {
	if value == "" || secret == "" {
		return 0, "", false
	}
	parts := strings.Split(value, ".")
	if len(parts) != 3 && len(parts) != 4 {
		return 0, "", false
	}
	name := ""
	var expiryRaw, sigHex string
	if len(parts) == 4 {
		name = parts[1]
		expiryRaw = parts[2]
		sigHex = parts[3]
	} else {
		expiryRaw = parts[1]
		sigHex = parts[2]
	}
	memberID, err := strconv.ParseInt(parts[0], 10, 64)
	// 0 = 公司/总控虚拟账户（管理端登录）；负数与非法值一律拒绝。
	if err != nil || memberID < 0 {
		return 0, "", false
	}
	expiry, err := strconv.ParseInt(expiryRaw, 10, 64)
	if err != nil || now.Unix() >= expiry {
		return 0, "", false
	}
	payload := strings.Join(parts[:len(parts)-1], ".")
	mac := hmac.New(sha256.New, []byte(secret))
	mac.Write([]byte(payload))
	want := mac.Sum(nil)
	got, err := hex.DecodeString(sigHex)
	if err != nil || !hmac.Equal(got, want) {
		return 0, "", false
	}
	if name != "" {
		if unescaped, err := url.QueryUnescape(name); err == nil {
			name = unescaped
		}
	}
	return memberID, name, true
}
