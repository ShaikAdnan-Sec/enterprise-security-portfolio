package platformtest

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"io/fs"
	"os"
	"strings"
	"testing"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"

	"orvessapay/internal/platform"
)

func Database(t *testing.T, migrations fs.FS) *pgxpool.Pool {
	t.Helper()
	admin := platform.Env("TEST_POSTGRES_URL", "postgresql://postgres:postgres@localhost:5432/postgres")
	ctx := context.Background()
	raw := make([]byte, 6)
	_, _ = rand.Read(raw)
	name := "test_" + hex.EncodeToString(raw)
	conn, err := pgx.Connect(ctx, admin)
	if err != nil {
		if os.Getenv("CI") != "" {
			t.Fatalf("database unavailable: %v", err)
		}
		t.Skipf("database unavailable: %v", err)
	}
	if _, err := conn.Exec(ctx, "CREATE DATABASE "+name); err != nil {
		t.Fatal(err)
	}
	conn.Close(ctx)
	url := admin[:strings.LastIndex(admin, "/")] + "/" + name
	pool, err := pgxpool.New(ctx, url)
	if err != nil {
		t.Fatal(err)
	}
	if err := platform.Migrate(ctx, pool, migrations); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		pool.Close()
		conn, err := pgx.Connect(context.Background(), admin)
		if err == nil {
			conn.Exec(context.Background(), "DROP DATABASE "+name+" WITH (FORCE)")
			conn.Close(context.Background())
		}
	})
	return pool
}
