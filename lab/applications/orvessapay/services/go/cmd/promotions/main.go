package main

import (
	"context"
	"os"

	"orvessapay/internal/platform"
	"orvessapay/internal/promotions"
)

func main() {
	logger := platform.Logger("promotions")
	ctx := context.Background()
	pool, err := platform.Connect(ctx, platform.MustEnv("DATABASE_URL"))
	if err != nil {
		logger.Error("database unavailable", "error", err.Error())
		os.Exit(1)
	}
	if err := platform.Migrate(ctx, pool, promotions.Migrations()); err != nil {
		logger.Error("migration failed", "error", err.Error())
		os.Exit(1)
	}
	api := &promotions.API{
		Pool:   pool,
		Ledger: platform.NewServiceClient("ledger", platform.MustEnv("LEDGER_URL"), platform.MustEnv("LEDGER_TOKEN")),
		Logger: logger,
	}
	if err := platform.Serve(logger, platform.Env("LISTEN_ADDR", ":8000"), api.Routes(platform.ParseTokens(os.Getenv("SERVICE_TOKENS")))); err != nil {
		logger.Error("server stopped", "error", err.Error())
		os.Exit(1)
	}
}
