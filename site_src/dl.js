{
  const msg = document.getElementById('dlmsg');
  const say = t => { if (msg) msg.textContent = t; };
  let dls = null;
  const ready = (window.claude && window.claude.use) ? window.claude.use('downloads').then(x => { dls = x; }).catch(() => {}) : Promise.resolve();
  for (const b of document.querySelectorAll('button.dl')) {
    b.addEventListener('click', async () => {
      const url = b.dataset.f, name = url.split('/').pop();
      say('Fetching ' + name + '…');
      try {
        const r = await fetch(url);
        if (!r.ok) throw new Error(r.status);
        const data = await r.blob();
        await ready;
        if (!dls) { say('Downloads are not available in this view. Open the page on claude.ai to save the file.'); return; }
        await dls.save({ filename: name, data });
        say('Saved ' + name + '.');
      } catch (err) {
        say('Could not save ' + name + '.');
      }
    });
  }
}
