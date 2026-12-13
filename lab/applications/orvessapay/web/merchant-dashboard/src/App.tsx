import { useCallback, useEffect, useState } from "react";
import { api, money, when } from "./api.ts";

interface Session {
  authenticated: boolean;
  user?: { username: string; name: string };
}

interface Profile {
  merchant_id: string;
  name: string;
  mcc_description: string;
  city: string;
  currency: string;
  balance: string;
  payout_account: { bank: string | null; account: string | null; holder: string | null; updated_at: string | null };
}

interface PaymentRequest {
  payment_request_id: string;
  amount: string;
  currency: string;
  reference: string;
  status: string;
  created_at: string;
  refunded: string;
  qr_payload: string;
}

interface Payout {
  payout_id: string;
  amount: string;
  currency: string;
  bank: string;
  account: string;
  requested_by: string;
  created_at: string;
}

type Tab = "overview" | "payments" | "payouts" | "account";

function Notice({ message, tone }: { message: string; tone: "error" | "ok" }) {
  return <p className={`notice ${tone}`} role={tone === "error" ? "alert" : "status"}>{message}</p>;
}

function Status({ value }: { value: string }) {
  return <span className={`status status-${value.toLowerCase()}`}>{value.replace("_", " ").toLowerCase()}</span>;
}

function SignIn() {
  return (
    <main className="signin">
      <div className="signin-card">
        <div className="brand-mark">OP</div>
        <h1>OrvessaPay for Business</h1>
        <p>Take payments, issue refunds and manage payouts for your outlet.</p>
        <a className="button primary" href="/auth/login">Sign in</a>
      </div>
    </main>
  );
}

function Overview({ profile, requests }: { profile: Profile; requests: PaymentRequest[] }) {
  const paid = requests.filter((r) => r.status === "PAID" || r.status.includes("REFUNDED"));
  return (
    <section className="grid">
      <article className="card stat">
        <h2>Available balance</h2>
        <p className="figure" data-testid="balance">{money(profile.balance, profile.currency)}</p>
        <p className="muted">Ready to pay out to your bank account</p>
      </article>
      <article className="card stat">
        <h2>Payout account</h2>
        {profile.payout_account.account ? (
          <>
            <p className="figure small">{profile.payout_account.bank} {profile.payout_account.account}</p>
            <p className="muted">{profile.payout_account.holder} · updated {when(profile.payout_account.updated_at)}</p>
          </>
        ) : <p className="muted">No bank account set up yet</p>}
      </article>
      <article className="card stat">
        <h2>Recent payments</h2>
        <p className="figure">{paid.length}</p>
        <p className="muted">in your latest 50 payment requests</p>
      </article>
      <article className="card wide">
        <h2>Latest payment requests</h2>
        <RequestTable requests={requests.slice(0, 8)} />
      </article>
    </section>
  );
}

function RequestTable({ requests, onRefund }: { requests: PaymentRequest[]; onRefund?: (r: PaymentRequest) => void }) {
  if (requests.length === 0) {
    return <p className="muted">No payment requests yet.</p>;
  }
  return (
    <table>
      <thead>
        <tr><th>Request</th><th>Reference</th><th className="num">Amount</th><th>Status</th><th>Created</th>{onRefund && <th />}</tr>
      </thead>
      <tbody>
        {requests.map((r) => (
          <tr key={r.payment_request_id}>
            <td className="mono">{r.payment_request_id}</td>
            <td>{r.reference || "—"}</td>
            <td className="num">{money(r.amount, r.currency)}{Number(r.refunded) > 0 && <span className="muted block">refunded {money(r.refunded, r.currency)}</span>}</td>
            <td><Status value={r.status} /></td>
            <td>{when(r.created_at)}</td>
            {onRefund && <td>{(r.status === "PAID" || r.status === "PARTIALLY_REFUNDED") && <button className="link" onClick={() => onRefund(r)}>Refund</button>}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Payments({ requests, currency, reload }: { requests: PaymentRequest[]; currency: string; reload: () => void }) {
  const [amount, setAmount] = useState("");
  const [reference, setReference] = useState("");
  const [created, setCreated] = useState<PaymentRequest | null>(null);
  const [refunding, setRefunding] = useState<PaymentRequest | null>(null);
  const [refundAmount, setRefundAmount] = useState("");
  const [message, setMessage] = useState<{ text: string; tone: "error" | "ok" } | null>(null);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    try {
      const result = await api<PaymentRequest>("/api/payment-requests", { method: "POST", body: { amount, reference } });
      setCreated(result);
      setAmount("");
      setReference("");
      setMessage(null);
      reload();
    } catch (error) {
      setMessage({ text: (error as Error).message, tone: "error" });
    }
  }

  async function refund(event: React.FormEvent) {
    event.preventDefault();
    if (!refunding) {
      return;
    }
    try {
      await api(`/api/payment-requests/${refunding.payment_request_id}/refunds`, { method: "POST", body: { amount: refundAmount } });
      setMessage({ text: `Refunded ${money(refundAmount, refunding.currency)} on ${refunding.payment_request_id}`, tone: "ok" });
      setRefunding(null);
      setRefundAmount("");
      reload();
    } catch (error) {
      setMessage({ text: (error as Error).message, tone: "error" });
    }
  }

  return (
    <section className="stack">
      <article className="card">
        <h2>Request a payment</h2>
        <form className="inline" onSubmit={create}>
          <label>Amount ({currency})<input name="amount" inputMode="decimal" pattern="[0-9]+(\.[0-9]{1,2})?" required value={amount} onChange={(e) => setAmount(e.target.value)} /></label>
          <label>Reference<input name="reference" maxLength={64} value={reference} onChange={(e) => setReference(e.target.value)} placeholder="Invoice or table number" /></label>
          <button className="button primary" type="submit">Create request</button>
        </form>
        {created && (
          <div className="created" data-testid="created-request">
            <p>Show the customer this request, or send the payment link:</p>
            <p className="mono">{created.payment_request_id} · {money(created.amount, created.currency)}</p>
            <p className="mono muted">{created.qr_payload}</p>
          </div>
        )}
      </article>
      {message && <Notice message={message.text} tone={message.tone} />}
      {refunding && (
        <article className="card">
          <h2>Refund {refunding.payment_request_id}</h2>
          <form className="inline" onSubmit={refund}>
            <label>Amount ({refunding.currency})<input name="refund" inputMode="decimal" required value={refundAmount} onChange={(e) => setRefundAmount(e.target.value)} /></label>
            <button className="button primary" type="submit">Refund</button>
            <button className="button" type="button" onClick={() => setRefunding(null)}>Cancel</button>
          </form>
        </article>
      )}
      <article className="card">
        <h2>Payment requests</h2>
        <RequestTable requests={requests} onRefund={setRefunding} />
      </article>
    </section>
  );
}

function Payouts({ profile, reload }: { profile: Profile; reload: () => void }) {
  const [payouts, setPayouts] = useState<Payout[]>([]);
  const [amount, setAmount] = useState("");
  const [message, setMessage] = useState<{ text: string; tone: "error" | "ok" } | null>(null);

  const load = useCallback(() => {
    api<{ payouts: Payout[] }>("/api/payouts").then((r) => setPayouts(r.payouts)).catch(() => setPayouts([]));
  }, []);
  useEffect(load, [load]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    try {
      const result = await api<Payout>("/api/payouts", { method: "POST", body: { amount } });
      setMessage({ text: `Payout of ${money(result.amount, result.currency)} sent to ${result.bank} ${result.account}`, tone: "ok" });
      setAmount("");
      load();
      reload();
    } catch (error) {
      setMessage({ text: (error as Error).message.replaceAll("_", " ").toLowerCase(), tone: "error" });
    }
  }

  return (
    <section className="stack">
      <article className="card">
        <h2>Pay out to your bank</h2>
        <p className="muted">Available: {money(profile.balance, profile.currency)} · to {profile.payout_account.bank ?? "no account"} {profile.payout_account.account ?? ""}</p>
        <form className="inline" onSubmit={submit}>
          <label>Amount ({profile.currency})<input name="payout" inputMode="decimal" required value={amount} onChange={(e) => setAmount(e.target.value)} /></label>
          <button className="button primary" type="submit" disabled={!profile.payout_account.account}>Pay out</button>
        </form>
      </article>
      {message && <Notice message={message.text} tone={message.tone} />}
      <article className="card">
        <h2>Payout history</h2>
        {payouts.length === 0 ? <p className="muted">No payouts yet.</p> : (
          <table>
            <thead><tr><th>Payout</th><th className="num">Amount</th><th>To</th><th>By</th><th>When</th></tr></thead>
            <tbody>
              {payouts.map((p) => (
                <tr key={p.payout_id}>
                  <td className="mono">{p.payout_id}</td>
                  <td className="num">{money(p.amount, p.currency)}</td>
                  <td>{p.bank} {p.account}</td>
                  <td>{p.requested_by}</td>
                  <td>{when(p.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </article>
    </section>
  );
}

function PayoutAccount({ profile, reload }: { profile: Profile; reload: () => void }) {
  const [bank, setBank] = useState(profile.payout_account.bank ?? "");
  const [account, setAccount] = useState("");
  const [holder, setHolder] = useState(profile.payout_account.holder ?? "");
  const [message, setMessage] = useState<{ text: string; tone: "error" | "ok" } | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    try {
      await api("/api/payout-account", { method: "PUT", body: { bank, account, holder } });
      setMessage({ text: "Payout account updated. New payouts go to this account.", tone: "ok" });
      setAccount("");
      reload();
    } catch (error) {
      setMessage({ text: (error as Error).message, tone: "error" });
    }
  }

  return (
    <section className="stack">
      <article className="card">
        <h2>Payout bank account</h2>
        <p className="muted">Current: {profile.payout_account.account ? `${profile.payout_account.bank} ${profile.payout_account.account} (${profile.payout_account.holder})` : "none"}</p>
        <form className="form" onSubmit={submit}>
          <label>Bank<select name="bank" required value={bank} onChange={(e) => setBank(e.target.value)}>
            <option value="" disabled>Choose a bank</option>
            {["Maybank", "CIMB Bank", "Public Bank", "RHB Bank", "Hong Leong Bank", "AmBank", "Bank Islam", "Bank Rakyat", "DBS Bank", "OCBC Bank", "UOB"].map((b) => <option key={b}>{b}</option>)}
          </select></label>
          <label>Account number<input name="account" inputMode="numeric" pattern="[0-9]{10,16}" required value={account} onChange={(e) => setAccount(e.target.value)} /></label>
          <label>Account holder name<input name="holder" required value={holder} onChange={(e) => setHolder(e.target.value)} /></label>
          <button className="button primary" type="submit">Save account</button>
        </form>
      </article>
      {message && <Notice message={message.text} tone={message.tone} />}
    </section>
  );
}

export function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [requests, setRequests] = useState<PaymentRequest[]>([]);
  const [tab, setTab] = useState<Tab>("overview");
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(() => {
    Promise.all([api<Profile>("/api/profile"), api<{ payment_requests: PaymentRequest[] }>("/api/payment-requests")])
      .then(([p, r]) => {
        setProfile(p);
        setRequests(r.payment_requests);
        setError(null);
      })
      .catch((e) => setError((e as Error).message));
  }, []);

  useEffect(() => {
    api<Session>("/api/session").then(setSession).catch(() => setSession({ authenticated: false }));
  }, []);
  useEffect(() => {
    if (session?.authenticated) {
      reload();
    }
  }, [session, reload]);

  async function signOut() {
    const result = await api<{ logout_url: string }>("/auth/logout", { method: "POST" });
    window.location.assign(result.logout_url);
  }

  if (session === null) {
    return null;
  }
  if (!session.authenticated) {
    return <SignIn />;
  }

  const tabs: [Tab, string][] = [["overview", "Overview"], ["payments", "Payment requests"], ["payouts", "Payouts"], ["account", "Payout account"]];
  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand"><span className="brand-mark">OP</span><span>OrvessaPay for Business</span></div>
        <div className="who">
          <span>{profile ? `${profile.name} · ${profile.merchant_id}` : ""}</span>
          <span className="muted">{session.user?.username}</span>
          <button className="button" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <nav className="tabs" aria-label="Sections">
        {tabs.map(([key, label]) => (
          <button key={key} className={tab === key ? "tab active" : "tab"} aria-current={tab === key ? "page" : undefined} onClick={() => setTab(key)}>{label}</button>
        ))}
      </nav>
      <main className="content">
        {error && <Notice message={error} tone="error" />}
        {profile && tab === "overview" && <Overview profile={profile} requests={requests} />}
        {profile && tab === "payments" && <Payments requests={requests} currency={profile.currency} reload={reload} />}
        {profile && tab === "payouts" && <Payouts profile={profile} reload={reload} />}
        {profile && tab === "account" && <PayoutAccount key={profile.payout_account.updated_at ?? "none"} profile={profile} reload={reload} />}
      </main>
    </div>
  );
}
