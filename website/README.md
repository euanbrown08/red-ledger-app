# RedMule website

The public landing page for RedMule. It's a single static HTML page with no build step and no dependencies (fonts load from Google Fonts).

## Run it locally

Open `index.html` in a browser, or serve the folder:

```bash
npx serve website
# or
python3 -m http.server 8000 --directory website
```

## Deploy

- **Vercel or Netlify:** import the repo and set the root (publish) directory to `website/`. No build command.
- **GitHub Pages:** Pages only serves the repo root or `/docs` from a branch, so either deploy `website/` with a GitHub Actions Pages workflow, or copy it to `docs/`.

## Before going public

- The GitHub and Docs links point to sections of the page. Swap in the real repo and docs URLs.
- The coverage map and hero scenario use illustrative numbers and are labelled as such. Replace them with real exam output once the pipeline runs.
- The stats in "Why now" are sourced (Decrypt, The Block, Helius). Keep the source labels if you edit them.
