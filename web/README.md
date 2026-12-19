# PACE results dashboard (Next.js)

Interactive dashboard of the PACE simulator results, for presenting the project.

## Run (Windows, macOS or Linux; needs Node.js 20+)

```
cd web
npm ci        # exact versions from package-lock.json
npm run dev
```

Open http://localhost:3000. For a faster, production build: `npm run build` then `npm start`.

## Keys

- Left / right arrow: switch sections
- Live replay: Space plays or pauses; Shift + left / right steps 6 epochs

## Data

`public/data/` holds aggregates only (means per policy and cell, and epoch summaries for three
replays). Regenerate from the full results with `uv run python -m analysis.dashboard_export`
from the repo root, which writes `data/dashboard/` and copies the files here. All latency is
simulated; W4 is synthetic.
