package store

import (
	"context"
	"log"
	"os"
	"time"

	"github.com/redis/go-redis/v9"
	"gorm.io/driver/postgres"
	"gorm.io/gorm"
	"gorm.io/gorm/logger"
)

// Store 持有 PostgreSQL 与 Redis 连接。
type Store struct {
	DB  *gorm.DB
	RDB *redis.Client
}

func New(databaseURL, redisAddr string) (*Store, error) {
	gormLogger := logger.New(log.New(os.Stdout, "\r\n", log.LstdFlags), logger.Config{
		SlowThreshold:             200 * time.Millisecond,
		LogLevel:                  logger.Warn,
		IgnoreRecordNotFoundError: true,
		Colorful:                  true,
	})
	db, err := gorm.Open(postgres.Open(databaseURL), &gorm.Config{Logger: gormLogger})
	if err != nil {
		return nil, err
	}
	sqlDB, err := db.DB()
	if err != nil {
		return nil, err
	}
	sqlDB.SetMaxOpenConns(50)
	sqlDB.SetMaxIdleConns(10)
	sqlDB.SetConnMaxLifetime(time.Hour)

	rdb := redis.NewClient(&redis.Options{Addr: redisAddr})
	return &Store{DB: db, RDB: rdb}, nil
}

// Ping 验证 PG 与 Redis 连通性。
func (s *Store) Ping(ctx context.Context) (pgOK, redisOK bool) {
	sqlDB, err := s.DB.DB()
	pgOK = err == nil && sqlDB.PingContext(ctx) == nil
	redisOK = s.RDB.Ping(ctx).Err() == nil
	return
}
