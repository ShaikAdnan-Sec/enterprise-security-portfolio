import { readFileSync } from "node:fs";
import type { Page } from "playwright";

export interface Action {
  at: string;
  action: string;
  pick: number;
}

export interface Session {
  id: string;
  account: string;
  upn: string;
  application: string;
  role: string;
  actions: Action[];
}

export type Outcome = "done" | "nothing to do";

export interface Application {
  signIn(page: Page, session: Session): Promise<void>;
  perform(page: Page, action: Action): Promise<Outcome>;
  signOut(page: Page): Promise<void>;
}

export function readPlan(path: string): Session[] {
  return readFileSync(path, "utf8").trim().split("\n").map((line) => JSON.parse(line) as Session);
}

export function readCsv(path: string): Record<string, string>[] {
  const [header, ...lines] = readFileSync(path, "utf8").trim().split(/\r?\n/);
  const columns = cells(header!);
  return lines.map((line) => Object.fromEntries(cells(line).map((value, i) => [columns[i]!, value])));
}

function cells(line: string): string[] {
  return [...line.matchAll(/("(?:[^"]|"")*"|[^,]*)(?:,|$)/g)]
    .slice(0, -1)
    .map((match) => match[1]!.replace(/^"|"$/g, "").replaceAll('""', '"'));
}
