import type fastifySession from "@fastify/session";
import pg from "pg";

type Store = fastifySession.SessionStore;

function expiry(session: { cookie?: { expires?: Date | string | null } }): Date {
  return session.cookie?.expires ? new Date(session.cookie.expires) : new Date(Date.now() + 8 * 3600 * 1000);
}

export class PostgresSessionStore implements Store {
  private pool: pg.Pool;

  constructor(connectionString: string) {
    this.pool = new pg.Pool({ connectionString, max: 10 });
  }

  async migrate(): Promise<void> {
    await this.pool.query(`CREATE TABLE IF NOT EXISTS web_sessions (
      sid text PRIMARY KEY,
      data jsonb NOT NULL,
      expires_at timestamptz NOT NULL
    )`);
    await this.pool.query("CREATE INDEX IF NOT EXISTS web_sessions_expiry_idx ON web_sessions (expires_at)");
    await this.pool.query("DELETE FROM web_sessions WHERE expires_at < now()");
  }

  set: Store["set"] = (sid, session, callback) => {
    this.pool.query(
      "INSERT INTO web_sessions (sid, data, expires_at) VALUES ($1, $2, $3) ON CONFLICT (sid) DO UPDATE SET data = EXCLUDED.data, expires_at = EXCLUDED.expires_at",
      [sid, JSON.stringify(session), expiry(session)],
    ).then(() => callback(), callback);
  };

  compareAndSet: Store["compareAndSet"] = (sid, expectedGeneration, session, callback) => {
    this.pool.query(
      `UPDATE web_sessions SET data = $2, expires_at = $3
       WHERE sid = $1 AND expires_at > now() AND coalesce(data -> '__fastifySessionMetadata' ->> 'generation', sid) = $4`,
      [sid, JSON.stringify(session), expiry(session), expectedGeneration],
    ).then((result) => {
      if (result.rowCount === 1) {
        callback();
        return;
      }
      callback(Object.assign(new Error("The session does not exist or has changed"), { code: "ENOENT" }));
    }, callback);
  };

  get: Store["get"] = (sid, callback) => {
    this.pool.query("SELECT data FROM web_sessions WHERE sid = $1 AND expires_at > now()", [sid])
      .then((result) => callback(null, result.rows[0]?.data ?? null), (error) => callback(error));
  };

  destroy: Store["destroy"] = (sid, callback) => {
    this.pool.query("DELETE FROM web_sessions WHERE sid = $1", [sid]).then(() => callback(), callback);
  };

  async close(): Promise<void> {
    await this.pool.end();
  }
}
