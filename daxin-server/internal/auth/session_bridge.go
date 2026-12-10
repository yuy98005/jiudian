package auth

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"strconv"
	"strings"
	"time"
)

// ParseBridgeSessionCookie 校验 Python 仿真登录后签发的短期会话桥接 cookie。
// 格式：member_id.expiry_unix.hmac_sha256_hex(member_id.expiry_unix)；member_id=0 表示公司/总控。
func ParseBridgeSessionCookie(value string, secret string, now time.Time) (int64, bool) {
	if value == "" || secret == "" {
		return 0, false
	}
	parts := strings.Split(value, ".")
	if len(parts) != 3 {
		return 0, false
	}
	memberID, err := strconv.ParseInt(parts[0], 10, 64)
	// 0 = 公司/总控虚拟账户（管理端登录）；负数与非法值一律拒绝。
	if err != nil || memberID < 0 {
		return 0, false
	}
	expiry, err := strconv.ParseInt(parts[1], 10, 64)
	if err != nil || now.Unix() >= expiry {
		return 0, false
	}
	payload := parts[0] + "." + parts[1]
	mac := hmac.New(sha256.New, []byte(secret))
	mac.Write([]byte(payload))
	want := mac.Sum(nil)
	got, err := hex.DecodeString(parts[2])
	if err != nil || !hmac.Equal(got, want) {
		return 0, false
	}
	return memberID, true
}
