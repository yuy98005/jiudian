package draw

import (
	"context"
	"time"
)

// Period 期号快照。时间字段为 Unix 秒，便于前端倒计时与后端调度共用。
type Period struct {
	GameID      int    `json:"GameId"`
	PeriodNo    string `json:"PeriodNo"`
	PrevNo      string `json:"PrevNo"`
	IsClosed    bool   `json:"IsClosed"`
	CloseCD     int    `json:"CloseCd"`
	DrawCD      int    `json:"DrawCd"`
	PeriodStart int64  `json:"PeriodStart"`
	CloseTime   int64  `json:"CloseTime"`
	DrawTime    int64  `json:"DrawTime"`
}

// Result 开奖结果。Codes 为二位补零字符串（对齐 sim Number），Numbers 为结算用数值数组。
type Result struct {
	GameID   int       `json:"GameId"`
	PeriodNo string    `json:"PeriodNo"`
	Codes    string    `json:"Codes"`
	Numbers  []int     `json:"Numbers"`
	DrawTime time.Time `json:"DrawTime"`
	Source   string    `json:"Source"`
}

// DrawSource 可插拔开奖源：local(开发本地生成) / official(官方接口，用户后补) / manual(运营手开)。
type DrawSource interface {
	Name() string
	CurrentPeriod(ctx context.Context, gameID int) (*Period, error)
	FetchResult(ctx context.Context, gameID int, periodNo string) (*Result, error)
}
