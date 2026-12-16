// PH Data Commons: run one checked SELECT against the read-only pdc schema and return rows.
// The browser never downloads the database. Every query runs in a read-only transaction as role
// pdc_reader (SELECT on schema pdc only), with an 8 s timeout and a row cap.
import postgres from "npm:postgres@3.4.5";

const ORIGINS = new Set(["https://jobenilagan.com", "https://jilagan.github.io"]);
const MAX_ROWS = 5000;
const TABLES = new Set(["air_quality_daily", "air_sensor_reading", "bill", "budget", "dataset", "flood_project", "join_flag", "join_report",
  "lgu_audit_findings", "lgu_audit_opinion", "lgu_finance", "observation", "org_psic", "organisation", "place", "place_alias", "psic",
  "salary_agency_year", "school", "source_document", "variable", "v_bill_source", "v_city", "v_province", "v_obs"]);
const FUNCS = new Set(("count sum avg min max total round abs substr substring length lower upper trim ltrim rtrim replace coalesce ifnull nullif " +
  "instr printf group_concat string_agg greatest least row_number rank dense_rank ntile lag lead first_value last_value percent_rank cume_dist " +
  "cast sqrt power exp ln log floor ceil ceiling sign mod lpad rpad strpos left right concat position extract stddev variance stddev_samp " +
  "stddev_pop var_samp var_pop corr covar_pop covar_samp regr_slope regr_intercept percentile_cont percentile_disc " +
  // keywords that can stand before a bracket
  "select from join in exists as over filter values and or not when then else on by using where having case any all union intersect " +
  "except between is like ilike distinct partition with within group order limit offset lateral").split(" "));
const CASTS = /::\s*(text|integer|int|bigint|real|numeric|double precision|float8?|varchar)\b/gi;
const FORBID = /\b(insert|update|delete|drop|alter|create|attach|detach|pragma|vacuum|replace\s+into|grant|revoke|copy|call|do|execute|prepare|listen|notify|set|reset|show|lock|truncate|comment|security|vacuum)\b/i;
const hits = new Map<string, number[]>();
let db: ReturnType<typeof postgres> | null = null;

function guard(input: unknown): { ok: true; sql: string } | { ok: false; error: string } {
  if (typeof input !== "string" || !input.trim()) return { ok: false, error: "No SQL." };
  if (input.length > 8000) return { ok: false, error: "The query is too long." };
  let s = input.replace(/--[^\n]*/g, " ").replace(/\/\*[\s\S]*?\*\//g, " ").trim().replace(/;\s*$/, "");
  const bare = s.replace(/'(?:[^']|'')*'/g, "''");
  if (bare.includes(";")) return { ok: false, error: "Only one statement is allowed." };
  if (!/^(select|with)\b/i.test(bare)) return { ok: false, error: "Only SELECT queries are allowed." };
  if (bare.includes('"') || bare.includes("$") || bare.includes("\\")) return { ok: false, error: "Quoted identifiers and dollar quoting are not allowed." };
  const noCasts = bare.replace(CASTS, " ");
  if (noCasts.includes("::")) return { ok: false, error: "Only casts to text or numbers are allowed." };
  if (/\bpg_\w+|\binformation_schema\b|\b(auth|storage|vault|extensions|net|cron|public|realtime|graphql|graphql_public|supabase_functions|pgsodium)\s*\./i.test(noCasts))
    return { ok: false, error: "Only the PH Data Commons tables can be read." };
  const f = noCasts.match(FORBID);
  if (f) return { ok: false, error: "The query uses a word that is not allowed: " + f[0] };
  const ctes = new Set([...noCasts.matchAll(/\b([a-z_][a-z0-9_]*)\s+as\s*\(/gi)].map((m) => m[1].toLowerCase()));
  const refs = [...noCasts.matchAll(/\b(?:from|join)\s+([a-z_][a-z0-9_.]*)/gi)].map((m) => m[1].toLowerCase());
  const bad = refs.filter((r) => !TABLES.has(r) && !ctes.has(r));
  if (bad.length) return { ok: false, error: "Unknown table: " + [...new Set(bad)].join(", ") };
  const calls = [...noCasts.matchAll(/\b([a-z_][a-z0-9_]*)\s*\(/gi)].map((m) => m[1].toLowerCase()).filter((x) => !FUNCS.has(x) && !ctes.has(x));
  if (calls.length) return { ok: false, error: "Function not allowed: " + [...new Set(calls)].join(", ") };
  // SQLite compares LIKE without case; Postgres needs ILIKE for the same answer
  let out = "", i = 0;
  for (const m of s.matchAll(/'(?:[^']|'')*'/g)) { out += s.slice(i, m.index).replace(/\bnot\s+like\b/gi, "NOT ILIKE").replace(/(?<!not\s)\blike\b/gi, "ILIKE") + m[0]; i = m.index! + m[0].length; }
  s = out + s.slice(i).replace(/\bnot\s+like\b/gi, "NOT ILIKE").replace(/(?<!not\s)\blike\b/gi, "ILIKE");
  if (!/\blimit\s+\d+\s*$/i.test(s)) s = `SELECT * FROM (${s}) AS q LIMIT ${MAX_ROWS}`;
  return { ok: true, sql: s };
}

const NUMERIC = new Set([20, 21, 23, 700, 701, 1700]);
Deno.serve(async (req) => {
  const origin = req.headers.get("origin") ?? "";
  const cors = { "Access-Control-Allow-Origin": ORIGINS.has(origin) ? origin : "https://jobenilagan.com", "Access-Control-Allow-Headers": "content-type, apikey, authorization",
    "Access-Control-Allow-Methods": "POST, GET, OPTIONS", "Vary": "Origin" };
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  db ??= postgres(Deno.env.get("SUPABASE_DB_URL")!, { max: 2, prepare: false, idle_timeout: 20 });
  if (req.method === "GET") {
    const r = await db`select layer_sha256, max(at) as loaded_at, sum(rows)::int as rows from pdc.load_log group by layer_sha256 order by loaded_at desc limit 1`;
    return Response.json({ ok: true, engine: "postgres", layer: r[0] ?? null }, { headers: cors });
  }
  if (req.method !== "POST") return new Response("POST only", { status: 405, headers: cors });
  const ip = req.headers.get("x-forwarded-for") ?? "?";
  const now = Date.now(), w = (hits.get(ip) ?? []).filter((t) => now - t < 60_000);
  w.push(now); hits.set(ip, w);
  if (w.length > 120) return Response.json({ ok: false, error: "Too many queries; wait a minute." }, { status: 429, headers: cors });
  let body: any = {};
  try { body = await req.json(); } catch { /* empty */ }
  const g = guard(body.sql);
  if (!g.ok) return Response.json({ ok: false, error: g.error }, { status: 400, headers: cors });
  const t0 = performance.now();
  try {
    const res: any = await db.begin("read only", async (tx: any) => {
      await tx.unsafe("set local role pdc_reader");
      await tx.unsafe("set local statement_timeout = '8s'");
      await tx.unsafe("set local search_path = pdc, pg_catalog");
      return await tx.unsafe(g.sql, []).values();
    });
    const cols = res.columns.map((c: any) => c.name);
    const num = res.columns.map((c: any) => NUMERIC.has(c.type));
    const rows = Array.from(res, (r: any[]) => r.map((v, k) => v === null ? null : num[k] ? Number(v) : v));
    return Response.json({ ok: true, columns: cols, rows, ms: Math.round(performance.now() - t0), engine: "postgres" }, { headers: cors });
  } catch (e) {
    return Response.json({ ok: false, error: String((e as Error).message ?? e).slice(0, 300) }, { status: 400, headers: cors });
  }
});
