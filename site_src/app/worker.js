/* Query worker: opens the read-only query layer with sql.js and runs one statement per message. */
importScripts('sql-wasm.js');
let db = null;
const ready = (async () => {
  const SQL = await initSqlJs({ locateFile: f => f });
  const res = await fetch('pdc.sqlite.gz');
  if (!res.ok) throw new Error('Could not load the data file (' + res.status + ')');
  const stream = res.body.pipeThrough(new DecompressionStream('gzip'));
  const buf = new Uint8Array(await new Response(stream).arrayBuffer());
  db = new SQL.Database(buf);
  return true;
})();
onmessage = async (e) => {
  const { id, sql } = e.data;
  try {
    await ready;
    const t0 = performance.now();
    const r = db.exec(sql);
    const last = r.length ? r[r.length - 1] : { columns: [], values: [] };
    postMessage({ id, ok: true, columns: last.columns, rows: last.values.slice(0, 5000), ms: Math.round(performance.now() - t0) });
  } catch (err) {
    postMessage({ id, ok: false, error: String(err.message || err) });
  }
};
