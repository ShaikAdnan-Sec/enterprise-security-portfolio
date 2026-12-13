package main

import (
	"context"
	"os"

	"orvessapay/internal/ledger"
	"orvessapay/internal/platform"
)

func main() {
	logger := platform.Logger("ledger")
	ctx := context.Background()
	pool, err := platform.Connect(ctx, platform.MustEnv("DATABASE_URL"))
	if err != nil {
		logger.Error("database unavailable", "error", err.Error())
		os.Exit(1)
	}
	if err := platform.Migrate(ctx, pool, ledger.Migrations()); err != nil {
		logger.Error("migration failed", "error", err.Error())
		os.Exit(1)
	}
	api := &ledger.API{Store: &ledger.Store{Pool: pool}, Logger: logger}
	if err := platform.Serve(logger, platform.Env("LISTEN_ADDR", ":8000"), api.Routes(platform.ParseTokens(os.Getenv("SERVICE_TOKENS")))); err != nil {
		logger.Error("server stopped", "error", err.Error())
		os.Exit(1)
	}
}
