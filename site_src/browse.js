{
  const sel = document.getElementById('bf'), q = document.getElementById('bq'), out = document.getElementById('bcount'), tbl = document.getElementById('bt'), go = document.getElementById('bgo');
  const cache = {}; let cur = null, timer = null;
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const load = url => cache[url] || (cache[url] = new Promise((ok, bad) => {
    out.textContent = 'Loading ' + url.split('/').pop() + '…';
    Papa.parse(url, { download: true, header: true, skipEmptyLines: true, complete: r => ok(r), error: bad });
  }));
  const show = async () => {
    let r;
    try { r = await load(sel.value); } catch (err) { out.textContent = 'Could not load the file.'; return; }
    cur = r;
    const cols = r.meta.fields, terms = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const hits = terms.length ? r.data.filter(row => { const s = cols.map(c => row[c]).join(' ').toLowerCase(); return terms.every(t => s.includes(t)); }) : r.data;
    const top = hits.slice(0, 200);
    tbl.innerHTML = '<thead><tr>' + cols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr></thead><tbody>' +
      top.map(row => '<tr>' + cols.map(c => '<td>' + esc(row[c]) + '</td>').join('') + '</tr>').join('') + '</tbody>';
    out.textContent = hits.length.toLocaleString() + ' matching rows of ' + r.data.length.toLocaleString() + (hits.length > 200 ? ', first 200 shown' : '');
  };
  q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(show, 250); });
  sel.addEventListener('change', show);
  go.addEventListener('click', show);
}
