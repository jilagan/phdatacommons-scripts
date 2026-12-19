# SoftwareX 2026 evaluation (Render Studio + PH Data Commons)

Files for the two evaluations reported in "Render Studio: self-checking charts and videos over a provenance-tracked query layer for Philippine public data" (SoftwareX submission, Dec 2026). PROTOCOL.md was written before either run. RESULTS.md gives the numbers.

## Held-out published figures
Needs the v18 browser layer (pdc.sqlite from phdatacommons-site v18) and eval/run_eval.js from this repo.

    node eval/run_eval.js pdc.sqlite <semantic.json> <planner.js> eval/softwarex-2026/heldout_published.json heldout_result.json

semantic.json and planner.js come from the same v18 site build.

## Fault injection
Needs Node 20, the Render Studio v1.0.0 source, and npm packages react@18.3.1, react-dom@18.3.1, d3@7.9.0, jsdom@24, esbuild@0.23.

    NODE_PATH=node_modules npx esbuild fault_injection/run.jsx --bundle --platform=node --format=esm --jsx=automatic --external:jsdom \
      --banner:js="import{createRequire as __cr}from'module';const require=__cr(import.meta.url);" --outfile=run.mjs
    node run.mjs pdc.sqlite fi_result.json

run.jsx imports from ./render-studio, so clone Ateneo-BUILD/render-studio at tag v1.0.0 into fault_injection/render-studio first.
