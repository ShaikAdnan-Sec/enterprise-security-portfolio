package main

import (
	"context"
	"os"
	"strings"

	"orvessapay/internal/merchant"
	"orvessapay/internal/platform"
)

func main() {
	logger := platform.Logger("merchant-api")
	ctx := context.Background()
	pool, err := platform.Connect(ctx, platform.MustEnv("DATABASE_URL"))
	if err != nil {
		logger.Error("database unavailable", "error", err.Error())
		os.Exit(1)
	}
	if err := platform.Migrate(ctx, pool, merchant.Migrations()); err != nil {
		logger.Error("migration failed", "error", err.Error())
		os.Exit(1)
	}
	allowed := map[string]bool{}
	for _, host := range strings.Split(os.Getenv("WEBHOOK_ALLOWED_HOSTS"), ",") {
		if host = strings.TrimSpace(host); host != "" {
			allowed[host] = true
		}
	}
	api := &merchant.API{
		Pool:         pool,
		Ledger:       platform.NewServiceClient("ledger", platform.MustEnv("LEDGER_URL"), platform.MustEnv("LEDGER_TOKEN")),
		Logger:       logger,
		AllowedHosts: allowed,
	}
	defer api.Close()
	if err := platform.Serve(logger, platform.Env("LISTEN_ADDR", ":8000"), api.Routes(platform.ParseTokens(os.Getenv("SERVICE_TOKENS")))); err != nil {
		logger.Error("server stopped", "error", err.Error())
		os.Exit(1)
	}
}
