// PH Data Commons: Gemini planner. Question in, SQL plan out. It never touches data;
// the browser checks the SQL (SELECT only, known tables, row cap) and runs it.
// Secret: GEMINI_API_KEY. Optional: SCHEMA_URL, ALLOW_ORIGIN, MODEL.
const SCHEMA_URL = Deno.env.get("SCHEMA_URL") ?? "https://jobenilagan.com/phdatacommons-site/app/schema.json";
const ORIGIN = Deno.env.get("ALLOW_ORIGIN") ?? "https://jobenilagan.com";
const MODEL = Deno.env.get("MODEL") ?? "gemini-2.5-flash";
const cors = { "Access-Control-Allow-Origin": ORIGIN, "Access-Control-Allow-Headers": "content-type, apikey, authorization", "Access-Control-Allow-Methods": "POST, OPTIONS" };
let digest: string | null = null;
const hits = new Map<string, number[]>();

async function schemaDigest(): Promise<string> {
  if (digest) return digest;
  const s = await (await fetch(SCHEMA_URL)).json();
  const tables = Object.entries(s.tables).map(([t, x]: [string, any]) => `${t}(${x.columns.join(", ")}) -- ${x.rows} rows`).join("\n");
  const vars = s.variables.map((v: any) => `${v.id}: ${v.name} [${v.unit}] periods ${v.periods}`).join("\n");
  digest = `SQLite database.\nTABLES\n${tables}\nVARIABLES (observation.variable)\n${vars}\n` +
    `NOTES\n- place.code is PSGC with a PH prefix: region PH+2 digits, province PH+5, city/municipality PH+7, barangay PH+10. place.type is country, region, province, city, district or barangay.\n` +
    `- observation(place, variable, period, value) holds statistics. Quarterly periods look like 2025-Q3, monthly like 2025-08, yearly like 2024.\n` +
    `- flood_project.contract_cost_php is in pesos. budget.amount is in pesos. lgu_finance money columns are in pesos.\n` +
    `- bill.chamber is SB (Senate) or HB (House).\n- For per-person values divide by place.population_2020.`;
  return digest;
}

function limited(ip: string): boolean {
  const now = Date.now(), w = (hits.get(ip) ?? []).filter((t) => now - t < 60_000);
  w.push(now); hits.set(ip, w);
  return w.length > 12;
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  if (req.method !== "POST") return new Response("POST only", { status: 405, headers: cors });
  const key = Deno.env.get("GEMINI_API_KEY");
  if (!key) return Response.json({ error: "planner not configured" }, { status: 503, headers: cors });
  const ip = req.headers.get("x-forwarded-for") ?? "?";
  if (limited(ip)) return Response.json({ error: "too many questions, wait a minute" }, { status: 429, headers: cors });
  const { question, previous } = await req.json();
  if (typeof question !== "string" || question.length > 400) return Response.json({ error: "bad question" }, { status: 400, headers: cors });
  const sys = `You write one SQLite SELECT query that answers a question about Philippine public data.\n${await schemaDigest()}\n` +
    `Rules: one statement; SELECT or WITH only; only the tables above; include a place name column when rows are places, and p.code AS code for maps; ` +
    `ORDER BY and LIMIT for rankings (default 10). Reply as JSON: {"sql": string, "chart": {"type": "bar"|"line"|"map"|"scatter"|"number"|"table", "x": column, "y": column, "series": column?, "code": column?}, "explanation": one plain sentence}. ` +
    `If the data cannot answer the question, reply {"sql": "", "explanation": why}.`;
  const user = previous ? `Question: ${question}\nYour previous SQL failed.\nSQL: ${previous.sql}\nError: ${previous.error}\nFix it.` : `Question: ${question}`;
  const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${MODEL}:generateContent`, {
    method: "POST", headers: { "Content-Type": "application/json", "x-goog-api-key": key },
    body: JSON.stringify({ systemInstruction: { parts: [{ text: sys }] }, contents: [{ role: "user", parts: [{ text: user }] }],
      generationConfig: { responseMimeType: "application/json", temperature: 0 } }),
  });
  if (!r.ok) return Response.json({ error: "model error " + r.status }, { status: 502, headers: cors });
  const j = await r.json();
  let out: any = {};
  try { out = JSON.parse(j.candidates?.[0]?.content?.parts?.[0]?.text ?? "{}"); } catch { out = {}; }
  return Response.json({ sql: out.sql ?? "", chart: out.chart ?? { type: "table" }, explanation: out.explanation ?? "", model: MODEL }, { headers: cors });
});
