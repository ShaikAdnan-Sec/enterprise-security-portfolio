export interface UpstreamResponse<T = any> {
  status: number;
  body: T;
}

export class UpstreamError extends Error {}

export class Upstream {
  readonly name: string;
  private base: string;
  private token: string;
  private fetcher: typeof fetch;

  constructor(name: string, base: string, token: string, fetcher: typeof fetch = fetch) {
    this.name = name;
    this.base = base.replace(/\/$/, "");
    this.token = token;
    this.fetcher = fetcher;
  }

  async request<T = any>(method: string, path: string, body?: unknown): Promise<UpstreamResponse<T>> {
    let response: Response;
    try {
      response = await this.fetcher(this.base + path, {
        method,
        headers: { Authorization: `Bearer ${this.token}`, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(15000),
      });
    } catch (error) {
      throw new UpstreamError(`${this.name} unavailable`, { cause: error });
    }
    if (response.status >= 500) {
      throw new UpstreamError(`${this.name} returned ${response.status}`);
    }
    const type = response.headers.get("content-type") ?? "";
    const parsed = type.includes("application/json") ? await response.json() : await response.arrayBuffer();
    return { status: response.status, body: parsed as T };
  }

  async raw(path: string): Promise<Response> {
    try {
      return await this.fetcher(this.base + path, { headers: { Authorization: `Bearer ${this.token}` }, signal: AbortSignal.timeout(30000) });
    } catch (error) {
      throw new UpstreamError(`${this.name} unavailable`, { cause: error });
    }
  }

  get<T = any>(path: string) {
    return this.request<T>("GET", path);
  }

  post<T = any>(path: string, body?: unknown) {
    return this.request<T>("POST", path, body ?? {});
  }

  put<T = any>(path: string, body?: unknown) {
    return this.request<T>("PUT", path, body ?? {});
  }
}
