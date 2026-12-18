import { useCallback, useEffect, useState } from "react";
import { api, money, when } from "./api.ts";

interface Session {
  authenticated: boolean;
  user?: { username: string; name: string; roles: string[] };
}

interface CustomerSummary {
  customer_id: string;
  full_name: string;
  phone: string;
  email: string;
  country: string;
  kyc_level: string;
  wallet_id: string;
  status: string;
}

interface Transaction {
  tx_id: string;
  type: string;
  status: string;
  failure_reason: string | null;
  amount: string;
  currency: string;
  debit_wallet: string;
  credit_wallet: string;
  created_at: string;
}

interface CustomerView {
  profile: CustomerSummary & { national_id: string; date_of_birth: string; city: string; signup_date: string; currency: string; cards: { card_id: string; last4: string; expiry: string }[] };
  wallet: { balance: string; currency: string; status: string };
  transactions: Transaction[];
  devices: { device_id: string; platform: string; app_version: string; first_seen: string; last_seen: string }[];
  documents: { document_id: string; document_type: string; status: string; uploaded_at: string }[];
  tickets: { ticket_id: string; subject: string; status: string; updated_at: string }[];
}

interface TicketSummary {
  ticket_id: string;
  customer_id: string;
  customer_name: string;
  subject: string;
  status: string;
  updated_at: string;
}

interface Ticket extends TicketSummary {
  messages: { author_type: "customer" | "staff"; author: string; body: string; created_at: string }[];
}

function useRoute() {
  const [hash, setHash] = useState(window.location.hash || "#/customers");
  useEffect(() => {
    const update = () => setHash(window.location.hash || "#/customers");
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return hash.slice(2).split("/");
}

function Status({ value }: { value: string }) {
  return <span className={`status status-${value.toLowerCase()}`}>{value.replace("_", " ").toLowerCase()}</span>;
}

function Notice({ message, tone }: { message: string; tone: "error" | "ok" }) {
  return <p className={`notice ${tone}`} role={tone === "error" ? "alert" : "status"}>{message}</p>;
}

function SignIn() {
  return (
    <main className="signin">
      <div className="signin-card">
        <span className="brand-mark" aria-hidden="true" />
        <h1>Orvessa Back Office</h1>
        <p>Customer support, KYC review and fraud operations for OrvessaPay. Sign in with your Orvessa account.</p>
        <a className="button primary" href="/auth/login">Sign in with Orvessa SSO</a>
      </div>
    </main>
  );
}

function Customers() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<CustomerSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function search(event: React.FormEvent) {
    event.preventDefault();
    try {
      setResults((await api<{ customers: CustomerSummary[] }>(`/api/customers?q=${encodeURIComponent(query)}`)).customers);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <section className="stack">
      <article className="card">
        <h2>Find a customer</h2>
        <form className="toolbar" onSubmit={search}>
          <label>Phone, name, email or customer ID<input name="q" required minLength={2} value={query} onChange={(e) => setQuery(e.target.value)} /></label>
          <button className="button primary" type="submit">Search</button>
          {results && results.length > 0 && <a className="button" href={`/api/customers/export?q=${encodeURIComponent(query)}`}>Export CSV</a>}
        </form>
      </article>
      {error && <Notice message={error} tone="error" />}
      {results && (
        <article className="card">
          <h2>{results.length} result{results.length === 1 ? "" : "s"}</h2>
          <table>
            <thead><tr><th>Customer</th><th>Name</th><th>Phone</th><th>Email</th><th>KYC</th><th>Status</th></tr></thead>
            <tbody>
              {results.map((c) => (
                <tr key={c.customer_id}>
                  <td><a href={`#/customers/${c.customer_id}`} className="mono">{c.customer_id}</a></td>
                  <td>{c.full_name}</td>
                  <td className="mono">{c.phone}</td>
                  <td>{c.email}</td>
                  <td>{c.kyc_level}</td>
                  <td><Status value={c.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </article>
      )}
    </section>
  );
}

function Customer({ id, roles }: { id: string; roles: string[] }) {
  const [view, setView] = useState<CustomerView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(() => {
    api<CustomerView>(`/api/customers/${id}`).then(setView).catch((e) => setError((e as Error).message));
  }, [id]);
  useEffect(load, [load]);

  async function changeStatus(status: "ACTIVE" | "FROZEN") {
    try {
      await api(`/api/customers/${id}/wallet-status`, { method: "POST", body: { status, reason } });
      setNotice(status === "FROZEN" ? "Wallet frozen" : "Wallet unfrozen");
      setReason("");
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (error) {
    return <Notice message={error} tone="error" />;
  }
  if (!view) {
    return <p className="muted">Loading…</p>;
  }
  const p = view.profile;
  return (
    <section className="grid">
      <article className="card">
        <h2>Customer</h2>
        <dl className="facts">
          <dt>Name</dt><dd>{p.full_name}</dd>
          <dt>Customer ID</dt><dd className="mono">{p.customer_id}</dd>
          <dt>Phone</dt><dd className="mono">{p.phone}</dd>
          <dt>Email</dt><dd>{p.email}</dd>
          <dt>Identity no.</dt><dd className="mono">{p.national_id}</dd>
          <dt>Date of birth</dt><dd>{p.date_of_birth}</dd>
          <dt>City</dt><dd>{p.city}, {p.country}</dd>
          <dt>Joined</dt><dd>{p.signup_date}</dd>
          <dt>KYC level</dt><dd>{p.kyc_level}</dd>
        </dl>
      </article>
      <article className="card">
        <h2>Wallet</h2>
        <p className="figure">{money(view.wallet.balance, view.wallet.currency)}</p>
        <p><span className="mono">{p.wallet_id}</span> <Status value={view.wallet.status} /></p>
        {roles.includes("fraud-analyst") && (
          <div className="stack">
            <label>Reason (recorded)<input name="reason" minLength={5} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            {view.wallet.status === "FROZEN"
              ? <button className="button" disabled={reason.length < 5} onClick={() => changeStatus("ACTIVE")}>Unfreeze wallet</button>
              : <button className="button danger" disabled={reason.length < 5} onClick={() => changeStatus("FROZEN")}>Freeze wallet</button>}
            {notice && <Notice message={notice} tone="ok" />}
          </div>
        )}
      </article>
      <article className="card">
        <h2>Devices</h2>
        {view.devices.length === 0 ? <p className="muted">None registered</p> : (
          <ul>{view.devices.map((d) => <li key={d.device_id}><span className="mono">{d.device_id.slice(0, 13)}</span> {d.platform} {d.app_version} · first {when(d.first_seen)}</li>)}</ul>
        )}
        <h2>Cards</h2>
        {p.cards.length === 0 ? <p className="muted">None</p> : <ul>{p.cards.map((c) => <li key={c.card_id}>•••• {c.last4} · expires {c.expiry}</li>)}</ul>}
      </article>
      <article className="card">
        <h2>KYC documents</h2>
        {view.documents.length === 0 ? <p className="muted">None</p> : (
          <ul>{view.documents.map((d) => (
            <li key={d.document_id}><a href={`/api/customers/${p.customer_id}/documents/${d.document_id}`} target="_blank" rel="noreferrer">{d.document_type}</a> <Status value={d.status} /> · {when(d.uploaded_at)}</li>
          ))}</ul>
        )}
        <h2>Support tickets</h2>
        {view.tickets.length === 0 ? <p className="muted">None</p> : (
          <ul>{view.tickets.map((t) => <li key={t.ticket_id}><a href={`#/tickets/${t.ticket_id}`}>{t.subject}</a> <Status value={t.status} /></li>)}</ul>
        )}
      </article>
      <article className="card wide">
        <h2>Recent transactions</h2>
        <table>
          <thead><tr><th>Transaction</th><th>Type</th><th>Direction</th><th className="num">Amount</th><th>Status</th><th>When</th></tr></thead>
          <tbody>
            {view.transactions.map((t) => (
              <tr key={t.tx_id}>
                <td className="mono">{t.tx_id}</td>
                <td>{t.type.replaceAll("_", " ").toLowerCase()}</td>
                <td>{t.credit_wallet === p.wallet_id ? `in from ${t.debit_wallet}` : `out to ${t.credit_wallet}`}</td>
                <td className="num">{money(t.amount, t.currency)}</td>
                <td><Status value={t.status} />{t.failure_reason && <span className="muted block">{t.failure_reason}</span>}</td>
                <td>{when(t.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </article>
    </section>
  );
}

function Tickets() {
  const [status, setStatus] = useState("OPEN");
  const [tickets, setTickets] = useState<TicketSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<{ tickets: TicketSummary[] }>(`/api/tickets?status=${status}`).then((r) => setTickets(r.tickets)).catch((e) => setError((e as Error).message));
  }, [status]);
  return (
    <section className="stack">
      <article className="card">
        <div className="toolbar">
          <h2>Support queue</h2>
          <label>Show<select value={status} onChange={(e) => setStatus(e.target.value)}>
            {["OPEN", "ANSWERED", "CLOSED", "ALL"].map((s) => <option key={s} value={s}>{s.toLowerCase()}</option>)}
          </select></label>
        </div>
        {error && <Notice message={error} tone="error" />}
        {tickets.length === 0 ? <p className="muted">Nothing in this queue.</p> : (
          <table>
            <thead><tr><th>Ticket</th><th>Customer</th><th>Subject</th><th>Status</th><th>Updated</th></tr></thead>
            <tbody>
              {tickets.map((t) => (
                <tr key={t.ticket_id}>
                  <td><a href={`#/tickets/${t.ticket_id}`} className="mono">{t.ticket_id}</a></td>
                  <td><a href={`#/customers/${t.customer_id}`}>{t.customer_name}</a></td>
                  <td>{t.subject}</td>
                  <td><Status value={t.status} /></td>
                  <td>{when(t.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </article>
    </section>
  );
}

function TicketView({ id }: { id: string }) {
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [reply, setReply] = useState("");
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api<Ticket>(`/api/tickets/${id}`).then(setTicket).catch((e) => setError((e as Error).message));
  }, [id]);
  useEffect(load, [load]);

  async function send(close: boolean) {
    try {
      setTicket(await api<Ticket>(`/api/tickets/${id}/replies`, { method: "POST", body: { body: reply, close } }));
      setReply("");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (error) {
    return <Notice message={error} tone="error" />;
  }
  if (!ticket) {
    return <p className="muted">Loading…</p>;
  }
  return (
    <section className="stack">
      <article className="card">
        <h2>{ticket.ticket_id} · <Status value={ticket.status} /></h2>
        <h1>{ticket.subject}</h1>
        <p><a href={`#/customers/${ticket.customer_id}`}>Open customer {ticket.customer_id}</a></p>
      </article>
      {ticket.messages.map((m, index) => (
        <article key={index} className={`message ${m.author_type}`}>
          <header>{m.author_type === "customer" ? "Customer" : m.author} · {when(m.created_at)}</header>
          {m.author_type === "customer"
            ? <div className="message-body" dangerouslySetInnerHTML={{ __html: m.body.replaceAll("\n", "<br>") }} />
            : <div className="message-body">{m.body}</div>}
        </article>
      ))}
      <article className="card">
        <label>Reply to the customer<textarea name="reply" value={reply} onChange={(e) => setReply(e.target.value)} /></label>
        <div className="toolbar">
          <button className="button primary" disabled={!reply} onClick={() => send(false)}>Send reply</button>
          <button className="button" disabled={!reply} onClick={() => send(true)}>Reply and close</button>
        </div>
      </article>
    </section>
  );
}

function KycQueue() {
  const [documents, setDocuments] = useState<{ document_id: string; customer_id: string; document_type: string; uploaded_at: string }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api<{ documents: typeof documents }>("/api/kyc/queue").then((r) => setDocuments(r.documents)).catch((e) => setError((e as Error).message));
  }, []);
  useEffect(load, [load]);

  async function decide(documentId: string, decision: "VERIFIED" | "REJECTED") {
    try {
      await api(`/api/kyc/${documentId}/review`, { method: "POST", body: { decision } });
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <section className="stack">
      {error && <Notice message={error} tone="error" />}
      <article className="card">
        <h2>Documents waiting for review</h2>
        {documents.length === 0 ? <p className="muted">The queue is empty.</p> : (
          <table>
            <thead><tr><th>Document</th><th>Customer</th><th>Type</th><th>Uploaded</th><th /></tr></thead>
            <tbody>
              {documents.map((d) => (
                <tr key={d.document_id}>
                  <td><a className="mono" href={`/api/customers/${d.customer_id}/documents/${d.document_id}`} target="_blank" rel="noreferrer">{d.document_id}</a></td>
                  <td><a href={`#/customers/${d.customer_id}`}>{d.customer_id}</a></td>
                  <td>{d.document_type}</td>
                  <td>{when(d.uploaded_at)}</td>
                  <td className="toolbar">
                    <button className="button primary" onClick={() => decide(d.document_id, "VERIFIED")}>Verify</button>
                    <button className="button danger" onClick={() => decide(d.document_id, "REJECTED")}>Reject</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </article>
    </section>
  );
}

export function App() {
  const [session, setSession] = useState<Session | null>(null);
  const route = useRoute();
  useEffect(() => {
    api<Session>("/api/session").then(setSession).catch(() => setSession({ authenticated: false }));
  }, []);

  async function signOut() {
    const result = await api<{ logout_url: string }>("/auth/logout", { method: "POST" });
    window.location.assign(result.logout_url);
  }

  if (session === null) {
    return null;
  }
  if (!session.authenticated || !session.user) {
    return <SignIn />;
  }
  const roles = session.user.roles;
  const links: [string, string, boolean][] = [
    ["customers", "Customers", true],
    ["tickets", "Support queue", roles.includes("support-agent") || roles.includes("support-lead")],
    ["kyc", "KYC review", roles.includes("kyc-reviewer")],
  ];
  const [section, id] = route;
  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand"><span className="brand-mark" aria-hidden="true" /><span>Orvessa Back Office</span></div>
        <div className="who">
          <span>{session.user.name}</span>
          <span className="muted">{roles.filter((r) => r.includes("-")).map((r) => <span key={r} className="badge-role">{r}</span>)}</span>
          <button className="button" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <div className="layout">
        <nav className="sidebar" aria-label="Sections">
          {links.filter(([, , visible]) => visible).map(([key, label]) => (
            <a key={key} href={`#/${key}`} className={section === key ? "active" : undefined}>{label}</a>
          ))}
        </nav>
        <main className="content">
          {section === "customers" && !id && <Customers />}
          {section === "customers" && id && <Customer id={id} roles={roles} />}
          {section === "tickets" && !id && <Tickets />}
          {section === "tickets" && id && <TicketView id={id} />}
          {section === "kyc" && <KycQueue />}
        </main>
      </div>
    </div>
  );
}
