"""Page shell for the service pages, matching build_site.page()."""
from html import escape as e

NAV = [('index.html', 'Ask'), ('places.html', 'Places'), ('map.html', 'Map'), ('timeline.html', 'Timeline'),
       ('gallery.html', 'Gallery'), ('classify.html', 'Classify'), ('dashboard.html', 'Dashboard'), ('catalog.html', 'Datasets'), ('eval.html', 'Eval'), ('data.html', 'API')]


def shell(title, body, page, scripts):
    nav = ''.join(f'<a href="{h}"{" aria-current=\"page\"" if (page == "home" and h == "index.html") or h == page + ".html" else ""}>{l}</a>' for h, l in NAV)
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="style.css">
{scripts}
</head>
<body data-page="{page}" data-base="">
<header class="mast">
  <div class="wrap mast-in">
    <a class="brand" href="index.html"><span class="mark">PH</span>PH Data Commons <span class="by">BUILD · Ateneo de Manila</span></a>
    <nav class="nav">{nav}<a href="https://github.com/jilagan/phdatacommons-scripts">Scripts</a></nav>
  </div>
</header>
<main class="wrap">
{body}
</main>
<footer class="wrap foot">
  <p>BUILD, John Gokongwei School of Management, Ateneo de Manila University · Corrections: build.jgsom@ateneo.edu</p>
  <p>Built on public data from government agencies (PSA, COA, DBM, DPWH, COMELEC, Congress), BetterGov.PH, OpenHalalan, Ookla, Copernicus and Breathe Metro Manila. Each answer names its sources and licences. Every dataset is at the sandbox stage.</p>
</footer>
</body>
</html>
'''
