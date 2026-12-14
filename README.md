# Mandir Studio Source Desk

Search public Pinterest video Pins by temple, deity, or place. Select clips and download individual MP4s or a ZIP containing multiple MP4s. No Pinterest API credentials are used.

## Live site

https://turbo-emerald-ezs4jen-animationxabhi-5406.vercel.app/

The production site is publicly accessible without a Vercel account. The project's **Deployment Protection → Vercel Authentication → Require Log In** setting is off. This setting is managed in Vercel and is not stored in this repository.

## Run locally

Python 3.12, `uv`, and Vercel CLI are required.

```sh
uv sync
vercel dev
```

The app uses `pinterest-dl` for public search and FFmpeg for MP4 conversion. Vercel deployment uses the Python function in `api/pinterest.py`; the UI lives in `index.html`, `style.css`, and `app.js`.

## Limits

- Public video Pins only. Private or restricted Pins may not work.
- A single cloud download is limited to 3 minutes and roughly 4.2 MB by the current function implementation. Some longer clips can fail conversion.
- Bulk downloads fetch each selected clip separately and package successful MP4s into a ZIP in the browser. The UI reports failed clips and includes the successful ones.
- Search results can include unrelated Pins. Confirm the source and reuse rights before using any clip.
