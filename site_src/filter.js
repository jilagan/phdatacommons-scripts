{
  const q = document.getElementById('fq'), cov = document.getElementById('fcov'), rb = document.getElementById('frb'), dl = document.getElementById('fdl'), out = document.getElementById('fcount');
  const rows = [...document.querySelectorAll('#cat tbody tr')];
  const run = () => {
    const t = (q.value || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    for (const r of rows) {
      const ok = t.every(w => r.dataset.q.includes(w)) && (!cov.value || r.dataset.cov === cov.value) && (!rb.value || r.dataset.rb === rb.value) && (!dl.checked || r.dataset.dl === '1');
      r.hidden = !ok; if (ok) shown++;
    }
    out.textContent = shown + ' of ' + rows.length + ' datasets';
  };
  for (const el of [q, cov, rb, dl]) el.addEventListener('input', run);
  run();
}
