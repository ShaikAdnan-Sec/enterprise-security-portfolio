package ledger

import (
	"context"
	"embed"
	"encoding/json"
	"errors"
	"io/fs"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgxpool"
)

//go:embed migrations/*.sql
var migrationFiles embed.FS

func Migrations() fs.FS {
	sub, err := fs.Sub(migrationFiles, "migrations")
	if err != nil {
		panic(err)
	}
	return sub
}

var (
	ErrWalletNotFound   = errors.New("WALLET_NOT_FOUND")
	ErrWalletInactive   = errors.New("WALLET_INACTIVE")
	ErrCurrencyMismatch = errors.New("CURRENCY_MISMATCH")
	ErrSameWallet       = errors.New("SAME_WALLET")
	ErrNotFound         = errors.New("NOT_FOUND")
)

var outgoing = map[string]bool{"P2P_TRANSFER": true, "MERCHANT_PAYMENT": true, "BILL_PAYMENT": true, "WITHDRAWAL": true}

type Wallet struct {
	WalletID      string  `json:"wallet_id"`
	OwnerType     string  `json:"owner_type"`
	OwnerID       string  `json:"owner_id"`
	Currency      string  `json:"currency"`
	BalanceMinor  int64   `json:"-"`
	KYCLevel      *string `json:"kyc_level"`
	Status        string  `json:"status"`
	AllowNegative bool    `json:"-"`
}

type Transaction struct {
	TxID               string         `json:"tx_id"`
	Type               string         `json:"type"`
	Status             string         `json:"status"`
	FailureReason      *string        `json:"failure_reason"`
	AmountMinor        int64          `json:"-"`
	Currency           string         `json:"currency"`
	DebitWallet        string         `json:"debit_wallet"`
	CreditWallet       string         `json:"credit_wallet"`
	Method             string         `json:"method"`
	Reference          string         `json:"reference"`
	Context            map[string]any `json:"context"`
	DebitBalanceAfter  *int64         `json:"-"`
	CreditBalanceAfter *int64         `json:"-"`
	CreatedAt          time.Time      `json:"created_at"`
}

type PostRequest struct {
	Type           string         `json:"type"`
	DebitWallet    string         `json:"debit_wallet"`
	CreditWallet   string         `json:"credit_wallet"`
	Amount         string         `json:"amount"`
	Currency       string         `json:"currency"`
	Method         string         `json:"method"`
	Reference      string         `json:"reference"`
	IdempotencyKey string         `json:"idempotency_key"`
	Context        map[string]any `json:"context"`
}

type Limits struct {
	PerTransaction int64
	DailyOutgoing  int64
	MaxBalance     int64
}

type Store struct {
	Pool *pgxpool.Pool
}

const txColumns = "tx_id, type, status, failure_reason, amount_minor, currency, debit_wallet, credit_wallet, method, reference, context, debit_balance_after, credit_balance_after, created_at"

func scanTransaction(row pgx.Row) (Transaction, error) {
	var t Transaction
	var raw []byte
	err := row.Scan(&t.TxID, &t.Type, &t.Status, &t.FailureReason, &t.AmountMinor, &t.Currency, &t.DebitWallet, &t.CreditWallet,
		&t.Method, &t.Reference, &raw, &t.DebitBalanceAfter, &t.CreditBalanceAfter, &t.CreatedAt)
	if errors.Is(err, pgx.ErrNoRows) {
		return t, ErrNotFound
	}
	if err != nil {
		return t, err
	}
	t.Context = map[string]any{}
	if len(raw) > 0 {
		if err := json.Unmarshal(raw, &t.Context); err != nil {
			return t, err
		}
	}
	return t, nil
}

func (s *Store) Wallet(ctx context.Context, walletID string) (Wallet, error) {
	var w Wallet
	err := s.Pool.QueryRow(ctx, "SELECT wallet_id, owner_type, owner_id, currency, balance_minor, kyc_level, status, allow_negative FROM wallets WHERE wallet_id = $1", walletID).
		Scan(&w.WalletID, &w.OwnerType, &w.OwnerID, &w.Currency, &w.BalanceMinor, &w.KYCLevel, &w.Status, &w.AllowNegative)
	if errors.Is(err, pgx.ErrNoRows) {
		return w, ErrNotFound
	}
	return w, err
}

func (s *Store) CreateWallet(ctx context.Context, w Wallet) (Wallet, bool, error) {
	tag, err := s.Pool.Exec(ctx,
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, kyc_level, allow_negative) VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT (wallet_id) DO NOTHING",
		w.WalletID, w.OwnerType, w.OwnerID, w.Currency, w.KYCLevel, w.OwnerType == "system")
	if err != nil {
		return w, false, err
	}
	stored, err := s.Wallet(ctx, w.WalletID)
	return stored, tag.RowsAffected() == 1, err
}

func (s *Store) SetStatus(ctx context.Context, walletID, status string) (Wallet, error) {
	tag, err := s.Pool.Exec(ctx, "UPDATE wallets SET status = $2 WHERE wallet_id = $1 AND owner_type <> 'system'", walletID, status)
	if err != nil {
		return Wallet{}, err
	}
	if tag.RowsAffected() == 0 {
		return Wallet{}, ErrNotFound
	}
	return s.Wallet(ctx, walletID)
}

func (s *Store) Transaction(ctx context.Context, txID string) (Transaction, error) {
	return scanTransaction(s.Pool.QueryRow(ctx, "SELECT "+txColumns+" FROM transactions WHERE tx_id = $1", txID))
}

func (s *Store) List(ctx context.Context, walletID, before string, limit int) ([]Transaction, error) {
	if before == "" {
		before = "TX9999999999"
	}
	query := "SELECT " + txColumns + " FROM (" +
		"(SELECT * FROM transactions WHERE debit_wallet = $1 AND tx_id < $2 ORDER BY tx_id DESC LIMIT $3) UNION ALL " +
		"(SELECT * FROM transactions WHERE credit_wallet = $1 AND tx_id < $2 ORDER BY tx_id DESC LIMIT $3)" +
		") t ORDER BY tx_id DESC LIMIT $3"
	rows, err := s.Pool.Query(ctx, query, walletID, before, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	items := []Transaction{}
	for rows.Next() {
		t, err := scanTransaction(rows)
		if err != nil {
			return nil, err
		}
		items = append(items, t)
	}
	return items, rows.Err()
}

func (s *Store) byKey(ctx context.Context, key string) (Transaction, error) {
	return scanTransaction(s.Pool.QueryRow(ctx, "SELECT "+txColumns+" FROM transactions WHERE idempotency_key = $1", key))
}

func lockWallets(ctx context.Context, tx pgx.Tx, ids ...string) (map[string]Wallet, error) {
	rows, err := tx.Query(ctx, "SELECT wallet_id, owner_type, owner_id, currency, balance_minor, kyc_level, status, allow_negative FROM wallets WHERE wallet_id = ANY($1) ORDER BY wallet_id FOR UPDATE", ids)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	wallets := map[string]Wallet{}
	for rows.Next() {
		var w Wallet
		if err := rows.Scan(&w.WalletID, &w.OwnerType, &w.OwnerID, &w.Currency, &w.BalanceMinor, &w.KYCLevel, &w.Status, &w.AllowNegative); err != nil {
			return nil, err
		}
		wallets[w.WalletID] = w
	}
	return wallets, rows.Err()
}

func limitsFor(ctx context.Context, tx pgx.Tx, level *string) (Limits, bool, error) {
	if level == nil {
		return Limits{}, false, nil
	}
	var l Limits
	err := tx.QueryRow(ctx, "SELECT per_transaction, daily_outgoing, max_balance FROM limits WHERE kyc_level = $1", *level).Scan(&l.PerTransaction, &l.DailyOutgoing, &l.MaxBalance)
	if errors.Is(err, pgx.ErrNoRows) {
		return l, false, nil
	}
	return l, err == nil, err
}

func (s *Store) Post(ctx context.Context, caller string, req PostRequest, amount int64) (Transaction, bool, error) {
	if req.IdempotencyKey != "" {
		if existing, err := s.byKey(ctx, req.IdempotencyKey); err == nil {
			return existing, false, nil
		} else if !errors.Is(err, ErrNotFound) {
			return existing, false, err
		}
	}
	if req.DebitWallet == req.CreditWallet {
		return Transaction{}, false, ErrSameWallet
	}
	tx, err := s.Pool.Begin(ctx)
	if err != nil {
		return Transaction{}, false, err
	}
	defer tx.Rollback(ctx)

	wallets, err := lockWallets(ctx, tx, req.DebitWallet, req.CreditWallet)
	if err != nil {
		return Transaction{}, false, err
	}
	debit, okDebit := wallets[req.DebitWallet]
	credit, okCredit := wallets[req.CreditWallet]
	if !okDebit || !okCredit {
		return Transaction{}, false, ErrWalletNotFound
	}
	if debit.Status != "ACTIVE" || credit.Status != "ACTIVE" {
		return Transaction{}, false, ErrWalletInactive
	}
	if debit.Currency != req.Currency || credit.Currency != req.Currency {
		return Transaction{}, false, ErrCurrencyMismatch
	}

	failure := ""
	if !debit.AllowNegative && debit.BalanceMinor < amount {
		failure = "INSUFFICIENT_FUNDS"
	}
	if failure == "" && debit.OwnerType == "customer" && outgoing[req.Type] {
		limits, ok, err := limitsFor(ctx, tx, debit.KYCLevel)
		if err != nil {
			return Transaction{}, false, err
		}
		if ok {
			var spent int64
			err := tx.QueryRow(ctx, `SELECT coalesce(sum(amount_minor), 0) FROM transactions
				WHERE debit_wallet = $1 AND status = 'SUCCESS' AND type = ANY($2)
				AND created_at >= (date_trunc('day', now() AT TIME ZONE 'Asia/Kuala_Lumpur') AT TIME ZONE 'Asia/Kuala_Lumpur')`,
				debit.WalletID, []string{"P2P_TRANSFER", "MERCHANT_PAYMENT", "BILL_PAYMENT", "WITHDRAWAL"}).Scan(&spent)
			if err != nil {
				return Transaction{}, false, err
			}
			if amount > limits.PerTransaction || spent+amount > limits.DailyOutgoing {
				failure = "LIMIT_EXCEEDED"
			}
		}
	}
	if failure == "" && credit.OwnerType == "customer" {
		limits, ok, err := limitsFor(ctx, tx, credit.KYCLevel)
		if err != nil {
			return Transaction{}, false, err
		}
		if ok && credit.BalanceMinor+amount > limits.MaxBalance {
			failure = "BALANCE_LIMIT"
		}
	}

	contextJSON, err := json.Marshal(req.Context)
	if err != nil {
		return Transaction{}, false, err
	}
	var key any
	if req.IdempotencyKey != "" {
		key = req.IdempotencyKey
	}
	status := "SUCCESS"
	var reason any
	var debitAfter, creditAfter any
	if failure != "" {
		status = "FAILED"
		reason = failure
	} else {
		debitAfter = debit.BalanceMinor - amount
		creditAfter = credit.BalanceMinor + amount
	}

	var txID string
	err = tx.QueryRow(ctx, `INSERT INTO transactions
		(type, status, failure_reason, amount_minor, currency, debit_wallet, credit_wallet, method, reference, idempotency_key, caller, context, debit_balance_after, credit_balance_after)
		VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14) RETURNING tx_id`,
		req.Type, status, reason, amount, req.Currency, req.DebitWallet, req.CreditWallet, req.Method, req.Reference, key, caller,
		contextJSON, debitAfter, creditAfter).Scan(&txID)
	var pgErr *pgconn.PgError
	if errors.As(err, &pgErr) && pgErr.Code == "23505" {
		tx.Rollback(ctx)
		existing, lookupErr := s.byKey(ctx, req.IdempotencyKey)
		return existing, false, lookupErr
	}
	if err != nil {
		return Transaction{}, false, err
	}

	if failure == "" {
		for _, change := range []struct {
			wallet string
			delta  int64
			after  int64
		}{
			{req.DebitWallet, -amount, debit.BalanceMinor - amount},
			{req.CreditWallet, amount, credit.BalanceMinor + amount},
		} {
			if _, err := tx.Exec(ctx, "UPDATE wallets SET balance_minor = $2 WHERE wallet_id = $1", change.wallet, change.after); err != nil {
				return Transaction{}, false, err
			}
			if _, err := tx.Exec(ctx, "INSERT INTO entries (tx_id, wallet_id, amount_minor, balance_after) VALUES ($1, $2, $3, $4)",
				txID, change.wallet, change.delta, change.after); err != nil {
				return Transaction{}, false, err
			}
		}
	}
	if err := tx.Commit(ctx); err != nil {
		return Transaction{}, false, err
	}
	created, err := s.Transaction(ctx, txID)
	return created, true, err
}

func (s *Store) Reconcile(ctx context.Context) (int, int, error) {
	var wallets, mismatched int
	err := s.Pool.QueryRow(ctx, `SELECT count(*), count(*) FILTER (WHERE w.balance_minor <> coalesce(e.total, 0))
		FROM wallets w LEFT JOIN (SELECT wallet_id, sum(amount_minor) AS total FROM entries GROUP BY wallet_id) e USING (wallet_id)`).
		Scan(&wallets, &mismatched)
	return wallets, mismatched, err
}
