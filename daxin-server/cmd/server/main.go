package main

import (
	"context"
	"net/http"
	"os"
	"time"

	"daxin-server/internal/admin"
	"daxin-server/internal/auth"
	"daxin-server/internal/bet"
	"daxin-server/internal/config"
	"daxin-server/internal/draw"
	"daxin-server/internal/monitor"
	"daxin-server/internal/report"
	"daxin-server/internal/store"
	"daxin-server/internal/ws"

	"github.com/gin-gonic/gin"
)

func main() {
	cfg := config.Load()
	if err := cfg.Validate(); err != nil {
		panic("config validation failed: " + err.Error())
	}
	if cfg.Env == "prod" {
		gin.SetMode(gin.ReleaseMode)
	}

	st, err := store.New(cfg.DatabaseURL, cfg.RedisAddr)
	if err != nil {
		panic("store init failed: " + err.Error())
	}

	r := gin.New()
	if err := r.SetTrustedProxies([]string{"127.0.0.1", "::1"}); err != nil {
		panic("trusted proxies init failed: " + err.Error())
	}
	r.Use(gin.Recovery())

	r.GET("/healthz", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"status": "ok", "env": cfg.Env})
	})

	r.GET("/readyz", func(c *gin.Context) {
		ctx, cancel := context.WithTimeout(c.Request.Context(), 2*time.Second)
		defer cancel()
		pgOK, redisOK := st.Ping(ctx)
		code := http.StatusOK
		if !pgOK || !redisOK {
			code = http.StatusServiceUnavailable
		}
		c.JSON(code, gin.H{"postgres": pgOK, "redis": redisOK})
	})

	authHandler := auth.NewHandler(st, cfg.JWTSecret, cfg.AuthAllowEmptyPassword)
	authHandler.SetBridgeStateFile(cfg.BridgeStateFile)
	authHandler.RegisterRoutes(r)

	localDraw := draw.NewLocal()
	officialDraw := draw.NewOfficial(cfg.DrawOfficialBaseURL, localDraw, cfg.DrawOfficialProxy)
	var drawSource draw.DrawSource
	switch cfg.DrawSource {
	case "official":
		drawSource = officialDraw
	case "auto":
		drawSource = draw.NewAutoDrawSource(officialDraw, localDraw, time.Duration(cfg.DrawOfficialFallbackSec)*time.Second)
	default:
		drawSource = localDraw
	}
	drawService := draw.NewService(drawSource, draw.NewGormResultStore(st.DB))
	draw.NewHandler(drawService).RegisterRoutes(r)

	// 追溯回补与实时摄入共用同一个 official 实例（共享限频窗口），
	// 但回补链路绝不接 local/auto 回退源，停机缺口只能由官方已开奖数据补齐。
	// local 蓝本模式（开发/隔离演练）不启动回补：本地期号自行物化不存在真实缺口，
	// 且隔离环境绝不能因此访问真实第三方。official/auto 模式才需要追溯回补。
	if cfg.DrawBackfillScanHours > 0 && cfg.DrawSource != "local" {
		backfillService := draw.NewService(officialDraw, draw.NewGormResultStore(st.DB))
		backfiller := draw.NewBackfiller(backfillService, draw.NewGormBackfillStore(st.DB), draw.BackfillConfig{
			ScanWindow: time.Duration(cfg.DrawBackfillScanHours) * time.Hour,
		})
		go backfiller.Run(context.Background())
	}

	hub := ws.NewHub()
	r.GET("/ws/draw", func(c *gin.Context) {
		hub.ServeHTTP(c.Writer, c.Request)
	})
	controlStore := draw.NewGormControlStore(st.DB)
	scheduler := draw.NewScheduler(drawService, hub, time.Second)
	scheduler.AttachControlStore(controlStore)
	go scheduler.Run(context.Background())
	draw.NewControlHandler(scheduler, controlStore, cfg.AdminToken).RegisterRoutes(r)

	oddsCatalog, err := bet.LoadOddsCatalog()
	if err != nil {
		panic("bet odds catalog init failed: " + err.Error())
	}
	betService := bet.NewService(st.DB, oddsCatalog, drawService)
	betHandler := bet.NewHandler(betService, authHandler, cfg.SessionBridgeSecret)
	betHandler.RegisterRoutes(r)
	betHandler.RegisterWayBetRoutes(r)
	go betService.RunWayBets(context.Background(), time.Second)
	if err := betHandler.RegisterFollowBetRoutes(r, os.Getenv("DAXIN_FOLLOWBET_LOCAL_RSA_KEY_FILE")); err != nil {
		panic(err)
	}
	go betService.RunFollowBets(context.Background())
	bet.NewAdminOddsHandler(st.DB, oddsCatalog, cfg.AdminToken).RegisterRoutes(r)
	bet.NewConfigWriteHandler(st.DB, cfg.AdminToken, authHandler).RegisterRoutes(r)
	bet.NewMemberLedgerHandler(st.DB, cfg.AdminToken).RegisterRoutes(r)
	bet.NewMigrationHandler(st.DB, cfg.AdminToken, oddsCatalog).RegisterRoutes(r)
	bet.NewReadSourceHandler(st.DB, cfg.AdminToken).RegisterRoutes(r)
	admin.NewAccountHandler(st, cfg.AdminToken, authHandler).RegisterRoutes(r)
	admin.NewAccountWriteHandler(st.DB, cfg.AdminToken, authHandler).RegisterRoutes(r)
	report.NewHandler(report.NewService(st.DB), authHandler, cfg.AdminToken, cfg.SessionBridgeSecret).RegisterRoutes(r)
	monitor.NewHandler(monitor.NewService(st.DB), authHandler, cfg.AdminToken, cfg.SessionBridgeSecret).RegisterRoutes(r)
	settlement := bet.NewSettlementService(st.DB, drawService, hub)
	go settlement.Run(context.Background(), time.Second)
	creditReset := store.NewCreditResetter(st.DB)
	go creditReset.Run(context.Background(), time.Minute)

	addr := "127.0.0.1:" + cfg.Port
	if err := r.Run(addr); err != nil {
		panic(err)
	}
}
