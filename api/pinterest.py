"""Public video Pin discovery, without Pinterest API credentials."""
from http.server import BaseHTTPRequestHandler
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path
import tempfile
import re
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[1]


def search(term):
    code = 'from pinterest_dl.cli import main; import sys; sys.argv=["pinterest-dl","search",sys.argv[1],"-n","30","--json","--video"]; main()'
    run = subprocess.run([sys.executable, '-c', code, term], capture_output=True, text=True, timeout=28)
    if run.returncode:
        raise RuntimeError('Public Pinterest search is unavailable right now.')
    data = json.loads(run.stdout)
    return (data.get('results') or [{}])[0].get('items') or []


class handler(BaseHTTPRequestHandler):
    def respond(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'public, max-age=300' if status == 200 else 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = urllib.parse.urlsplit(self.path)
        static = {'/': ('index.html', 'text/html; charset=utf-8'),
                  '/style.css': ('style.css', 'text/css; charset=utf-8'),
                  '/app.js': ('app.js', 'text/javascript; charset=utf-8')}
        if route.path in static:
            name, content_type = static[route.path]
            try:
                body = (ROOT / name).read_bytes()
            except FileNotFoundError:
                return self.respond(500, {'error': 'Studio file is missing from the deployment.'})
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if route.path == '/api/download':
            params = urllib.parse.parse_qs(route.query)
            video_url = (params.get('url') or [''])[0]
            parsed = urllib.parse.urlsplit(video_url)
            host = parsed.hostname or ''
            if parsed.scheme != 'https' or not host.endswith('.pinimg.com') or not parsed.path.startswith('/videos/') or not parsed.path.endswith(('.m3u8', '.mp4')):
                return self.respond(400, {'error': 'Choose a public Pinterest video from the results.'})
            try:
                duration = float((params.get('duration') or ['30'])[0])
                if not 0 < duration <= 180:
                    return self.respond(400, {'error': 'This cloud downloader supports videos up to 3 minutes. Open the source for longer videos.'})
                clip_id = re.sub(r'[^A-Za-z0-9_-]', '', (params.get('id') or ['pin'])[0])[:65] or 'pin'
                target_bits = int(4_000_000 * 8 / max(duration, 1))
                audio_rate = 48_000
                video_rate = max(125_000, min(1_200_000, target_bits - audio_rate - 32_000))
                height = 960 if duration <= 40 else 640 if duration <= 90 else 480
                with tempfile.TemporaryDirectory(prefix='mandir-pin-') as temp:
                    output = Path(temp) / 'video.mp4'
                    command = [imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-nostdin', '-loglevel', 'error',
                               '-i', video_url, '-t', str(min(duration + 1, 180)),
                               '-vf', f'scale=-2:{height}:force_original_aspect_ratio=decrease',
                               '-c:v', 'libx264', '-preset', 'ultrafast', '-b:v', str(video_rate),
                               '-maxrate', str(int(video_rate * 1.15)), '-bufsize', str(video_rate * 2),
                               '-c:a', 'aac', '-b:a', str(audio_rate), '-movflags', '+faststart', str(output)]
                    run = subprocess.run(command, capture_output=True, timeout=50)
                    if run.returncode or not output.exists() or output.stat().st_size < 1000:
                        return self.respond(502, {'error': 'This Pin video could not be converted. Open the source and try another clip.'})
                    if output.stat().st_size > 4_200_000:
                        return self.respond(413, {'error': 'This clip is too large for direct cloud download. Open the source video instead.'})
                    body = output.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'video/mp4')
                self.send_header('Content-Disposition', f'attachment; filename="pinterest-{clip_id}.mp4"')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)
            except (ValueError, subprocess.TimeoutExpired):
                self.respond(502, {'error': 'This Pin video could not be downloaded right now.'})
            return
        if route.path != '/api/pinterest':
            return self.respond(404, {'error': 'Not found.'})
        params = urllib.parse.parse_qs(route.query)
        q = (params.get('q') or [''])[0].strip()[:80]
        if len(q) < 3:
            return self.respond(400, {'error': 'Enter a temple, place or deity name.'})
        terms = [q + ' video', q + ' travel video']
        try:
            seen = set(); videos = []
            for term in terms:
                for entry in search(term):
                    media = (entry.get('media_stream') or {}).get('video') or {}
                    media_url = media.get('url') or ''
                    source = entry.get('origin') or ''
                    host = urllib.parse.urlsplit(media_url).hostname or ''
                    if not media_url.startswith('https://') or not host.endswith('.pinimg.com'):
                        continue
                    if not source.startswith('https://www.pinterest.com/pin/') or source in seen:
                        continue
                    seen.add(source)
                    videos.append({'id': str(entry.get('id') or '')[:100],
                                   'title': (entry.get('alt') or term)[:160],
                                   'source': source,
                                   'cover': entry.get('src') or '',
                                   'video': media_url,
                                   'width': (media.get('resolution') or [0, 0])[0],
                                   'height': (media.get('resolution') or [0, 0])[1],
                                   'duration': round((media.get('duration') or 0) / 1000, 1)})
                    if len(videos) >= 48:
                        break
            self.respond(200, {'videos': videos, 'query': q, 'terms': terms})
        except (subprocess.TimeoutExpired, ValueError, json.JSONDecodeError, RuntimeError):
            self.respond(503, {'error': 'Pinterest public search is unavailable right now. Try again later.'})
