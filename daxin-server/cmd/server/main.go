package main

import (
	"context"
	"net/http"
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
	var drawSource draw.DrawSource
	switch cfg.DrawSource {
	case "official":
		drawSource = draw.NewOfficial(cfg.DrawOfficialBaseURL, localDraw, cfg.DrawOfficialProxy)
	case "auto":
		officialDraw := draw.NewOfficial(cfg.DrawOfficialBaseURL, localDraw, cfg.DrawOfficialProxy)
		drawSource = draw.NewAutoDrawSource(officialDraw, localDraw, time.Duration(cfg.DrawOfficialFallbackSec)*time.Second)
	default:
		drawSource = localDraw
	}
	drawService := draw.NewService(drawSource, draw.NewGormResultStore(st.DB))
	draw.NewHandler(drawService).RegisterRoutes(r)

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
	bet.NewHandler(betService, authHandler, cfg.SessionBridgeSecret).RegisterRoutes(r)
	bet.NewAdminOddsHandler(st.DB, oddsCatalog, cfg.AdminToken).RegisterRoutes(r)
	bet.NewMemberLedgerHandler(st.DB, cfg.AdminToken).RegisterRoutes(r)
	bet.NewReadSourceHandler(st.DB, cfg.AdminToken).RegisterRoutes(r)
	admin.NewAccountHandler(st, cfg.AdminToken, authHandler).RegisterRoutes(r)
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
