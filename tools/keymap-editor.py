#!/usr/bin/env python3
"""Run the open-source Custom Keymap editor for this checkout on localhost."""

import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from threading import Lock
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "https://github.com/Kit-314/customkeymap.git"
REVISION = "d4f07e4c38ee45bce6ee1392e1467082a8f584d3"
CACHE = ROOT / ".keymap-editor"
KEYMAP_URL = "/config/charybdis.keymap"
MAX_KEYMAP_BYTES = 256 * 1024
ASSETS = (
    "editor-engine.js", "keycodes.js", "layout-json.js", "ai-editor.js", "doctor.js", "port.js",
)
LOCAL_ASSETS = {"keymap-binding-editor.js": "text/javascript", "keymap-binding-editor.css": "text/css"}
# The upstream editor finds `keymap {}` in a Charybdis comment before the real node.
# Mask comments only for the lookup and preserve offsets into the original text.
UPSTREAM_KEYMAP_LOOKUP = r"const kmOpen = /\bkeymap\s*\{/.exec(text);"
LOCAL_KEYMAP_LOOKUP = r'''const code = text.replace(/"(?:\\.|[^"\\])*"|\/\/[^\r\n]*|\/\*[\s\S]*?\*\//g,
      match => match.startsWith('/') ? match.replace(/[^\r\n]/g, ' ') : match);
    const kmOpen = /\bkeymap\s*\{/.exec(code);'''
LOCAL_SETUP = """
<link rel="stylesheet" href="/keymap-binding-editor.css">
<script src="/keymap-binding-editor.js"></script>
<style>
  .local-file-bar { padding: 12px 16px; }
  .local-file-bar .actions { margin-top: 0; }
  .local-file-bar button:disabled { opacity: .5; cursor: default; }
  #out .key { font-size: 10px; line-height: 1.15; }
  #out .key span.top, #out .key span.bot, #out .key span.bot-ov, #out .key span.bot-shift {
    white-space: normal; overflow-wrap: anywhere; flex-shrink: 0;
  }
  #out .key span.bot, #out .key span.bot-ov, #out .key span.bot-shift { font-size: 8.5px; }
  #layer-pills { margin-bottom: 12px; }
  #layer-pills .lp-name { text-transform: uppercase; }
  #layer-pills .lp-grip, #out .pill-hint { display: none; }
  #local-keymap-source {
    position: fixed; inset: 0; margin: auto; width: min(840px, calc(100vw - 32px));
    max-height: calc(100dvh - 32px); padding: 20px; overflow: auto;
    background: var(--surface); color: var(--text);
    border: 1px solid var(--border); border-radius: var(--radius-lg); box-shadow: var(--shadow-lg);
  }
  #local-keymap-source::backdrop { background: rgba(15, 23, 42, .42); }
  #local-keymap-source h2 { font-size: 17px; margin-bottom: 12px; }
  #local-keymap-source textarea { height: min(55vh, 480px); }
</style>
<script>
(async function () {
  const input = document.getElementById('inp');
  const fileBar = input.closest('.card');
  const actions = fileBar.querySelector('.actions');
  fileBar.classList.add('local-file-bar');

  const dialog = document.createElement('dialog');
  dialog.id = 'local-keymap-source';
  dialog.setAttribute('aria-labelledby', 'local-keymap-title');
  dialog.innerHTML = '<h2 id="local-keymap-title">Текст .keymap</h2><div class="actions">' +
    '<form method="dialog"><button class="btn-s">Закрыть</button></form></div>';
  input.previousElementSibling.remove();
  input.setAttribute('aria-labelledby', 'local-keymap-title');
  dialog.querySelector('.actions').before(input);
  for (const action of ['render()', 'loadEx()', 'openNewKeymap()', 'clearAll()']) {
    const button = actions.querySelector('[onclick="' + action + '"]');
    dialog.querySelector('form').before(button);
    if (action === 'render()') {
      button.textContent = 'Обновить схему';
    }
    if (action === 'render()' || action === 'openNewKeymap()') {
      button.addEventListener('click', () => dialog.close());
    }
  }
  document.body.append(dialog);
  const sourceButton = document.createElement('button');
  sourceButton.type = 'button';
  sourceButton.className = 'btn-s';
  sourceButton.textContent = 'Текст .keymap';
  sourceButton.setAttribute('aria-haspopup', 'dialog');
  sourceButton.setAttribute('aria-controls', dialog.id);
  sourceButton.addEventListener('click', () => { dialog.showModal(); input.focus(); });
  document.getElementById('btn-open').after(sourceButton);

  LAYER_VIEW = 'single';
  ACTIVE_LAYER = 0;
  const output = document.getElementById('out');
  const keyLabels = {
    '&td_shift_l': ['Shift', 'Caps ×2'],
    '&td_shift_r': ['Shift', 'Caps ×2'],
    '&hyper_bspc LS(LA(LC(LGUI))) BSPC': ['Hyper', '⌫'],
    '&hyper_bspc LS(LA(LC(LGUI))) RET': ['Hyper', 'Enter'],
    '&kp RIGHT_SHIFT': ['R Shift'],
    '&kp RIGHT_GUI': ['R Super'],
    '&kp RIGHT_ALT': ['R Alt'],
    '&kp RIGHT_CONTROL': ['R Ctrl'],
  };
  new MutationObserver(() => {
    for (const pill of output.querySelectorAll('.layer-pill')) {
      pill.draggable = false;
      pill.title = pill.querySelector('.lp-name').textContent;
      pill.setAttribute('aria-pressed', String(pill.classList.contains('active')));
    }
    for (const key of output.querySelectorAll('.key[data-li][data-ki]')) {
      const binding = EDIT_MODEL?.layers[key.dataset.li]?.tokens[key.dataset.ki]?.text;
      const labels = keyLabels[binding];
      if (!labels) continue;
      key.replaceChildren(...labels.map((label, index) => {
        const span = document.createElement('span');
        span.className = index === 0 ? 'top' : 'bot';
        span.textContent = label;
        return span;
      }));
    }
  }).observe(output, {childList: true});

  const notice = document.createElement('p');
  notice.className = 'gh-hint';
  notice.setAttribute('role', 'status');
  actions.after(notice);
  notice.textContent = 'Кеймап сохраняется в config/charybdis.keymap.';
  const save = document.createElement('button');
  save.type = 'button';
  save.className = 'btn-p';
  save.id = 'save-charybdis-keymap';
  save.textContent = 'Сохранить .keymap';
  save.disabled = true;
  actions.prepend(save);
  const keymapUrl = '/config/charybdis.keymap';
  let projectSource = true;
  let revision = null;

  function detachProjectFile() {
    projectSource = false;
    revision = null;
    save.disabled = true;
    notice.textContent = 'Открыт другой источник. Используй Save для открытого файла или Download .keymap для копии.';
  }
  const loadFromFile = loadLocalText;
  loadLocalText = (text, name) => {
    detachProjectFile();
    return loadFromFile(text, name);
  };
  window.addEventListener('drop', event => {
    const file = event.dataTransfer?.files[0];
    if (file && !file.name.toLowerCase().endsWith('.json')) detachProjectFile();
  });
  for (const action of ['loadEx()', 'clearAll()']) {
    dialog.querySelector('[onclick="' + action + '"]').addEventListener('click', detachProjectFile);
  }
  const createDraft = createNewKeymap;
  createNewKeymap = () => { detachProjectFile(); return createDraft(); };

  save.addEventListener('click', async () => {
    if (!revision) return;
    if (!KeymapEngine.parseKeymap(input.value).layers.length) {
      notice.textContent = 'Сохранение не выполнено: в тексте не найдены слои.';
      return;
    }
    save.disabled = true;
    try {
      const response = await fetch(keymapUrl, {
        method: 'POST', headers: { 'Content-Type': 'text/plain; charset=utf-8', 'If-Match': revision },
        body: input.value,
      });
      if (!projectSource) return;
      if (response.status === 412) {
        notice.textContent = 'Файл изменился на диске. Скачай черновик через Download .keymap перед обновлением вкладки.';
      } else if (response.ok) {
        revision = response.headers.get('ETag');
        notice.textContent = 'Сохранено в config/charybdis.keymap.';
      } else {
        notice.textContent = 'Не удалось сохранить файл: HTTP ' + response.status;
      }
    } catch (error) {
      if (projectSource) notice.textContent = 'Не удалось сохранить файл: ' + error.message;
    } finally {
      save.disabled = !revision;
    }
  });

  document.getElementById('gh-input').closest('.gh-row').style.display = 'none';
  document.getElementById('eb-commit').hidden = true;
  try {
    const [keymap, geometry] = await Promise.all([keymapUrl, '/config/charybdis.json'].map(async path => {
      const response = await fetch(path);
      if (!response.ok) throw new Error(path + ': HTTP ' + response.status);
      return response;
    }));
    const layouts = LayoutJson.parseQmkInfoJson(await geometry.json());
    if (!layouts.length) throw new Error('В charybdis.json не найдена геометрия');
    LOCAL_LAYOUTS = layouts;
    const text = await keymap.text();
    if (projectSource && !input.value.trim()) {
      loadFromFile(text, 'Charybdis');
      revision = keymap.headers.get('ETag');
      save.disabled = !revision;
    }
  } catch (error) {
    notice.textContent = 'Не удалось загрузить Charybdis: ' + error.message;
  }
})();
</script>
"""


def install_editor():
    checkout = CACHE / REVISION
    if not (checkout / "index.html").is_file():
        CACHE.mkdir(exist_ok=True)
        print("Загружаю Custom Keymap…", flush=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as directory:
            source = Path(directory) / "source"
            subprocess.run(["git", "init", "-q", source], check=True)
            subprocess.run(["git", "-C", source, "fetch", "-q", "--depth=1", UPSTREAM, REVISION], check=True)
            subprocess.run(["git", "-C", source, "checkout", "-q", "--detach", "FETCH_HEAD"], check=True)
            source.rename(checkout)
    return checkout


def serve_editor(checkout, port):
    files = {f"/{name}": (checkout / name, "text/javascript") for name in ASSETS}
    files.update({f"/{name}": (ROOT / "tools" / name, mime) for name, mime in LOCAL_ASSETS.items()})
    keymap = ROOT / "config/charybdis.keymap"
    files[KEYMAP_URL] = (keymap, "text/plain")
    files["/config/charybdis.json"] = (ROOT / "config/charybdis.json", "application/json")
    files["/license"] = (checkout / "LICENSE", "text/plain")
    save_lock = Lock()
    engine = (checkout / "editor-engine.js").read_text(encoding="utf-8")
    if engine.count(UPSTREAM_KEYMAP_LOOKUP) != 1:
        raise SystemExit("Не удалось применить поправку парсера к редактору.")
    engine = engine.replace(UPSTREAM_KEYMAP_LOOKUP, LOCAL_KEYMAP_LOOKUP).encode("utf-8")

    def etag(content):
        return '"' + sha256(content).hexdigest() + '"'

    class EditorHandler(BaseHTTPRequestHandler):
        @property
        def editor_host(self):
            return f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if self.headers.get("Host") != self.editor_host:
                self.send_error(403)
                return
            path = urlsplit(self.path).path
            try:
                if path == "/":
                    html = (checkout / "index.html").read_text(encoding="utf-8")
                    content = html.replace("</body>", LOCAL_SETUP + "</body>", 1).encode("utf-8")
                    mime = "text/html"
                elif path == "/editor-engine.js":
                    content, mime = engine, "text/javascript"
                elif path in files:
                    source, mime = files[path]
                    content = source.read_bytes()
                else:
                    self.send_error(404)
                    return
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            if path == KEYMAP_URL:
                self.send_header("ETag", etag(content))
            self.send_header("Content-Security-Policy", "connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(content)

        def do_POST(self):
            if (self.headers.get("Host") != self.editor_host
                    or self.headers.get("Origin") != f"http://{self.editor_host}"):
                self.send_error(403)
                return
            if urlsplit(self.path).path != KEYMAP_URL:
                self.send_error(404)
                return
            if self.headers.get_content_type() != "text/plain":
                self.send_error(415)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_KEYMAP_BYTES:
                    self.send_error(413)
                    return
                data = self.rfile.read(length)
                if len(data) != length or not data.decode("utf-8").strip() or b"\x00" in data:
                    raise ValueError("Invalid keymap")
            except ValueError:
                self.send_error(400)
                return

            revision = self.headers.get("If-Match")
            if not revision:
                self.send_error(428)
                return
            try:
                with save_lock:
                    original = keymap.read_bytes()
                    if revision != etag(original):
                        self.send_error(412)
                        return
                    if data != original:
                        mode = stat.S_IMODE(keymap.stat().st_mode)
                        temp = tempfile.NamedTemporaryFile(dir=keymap.parent, delete=False)
                        pending = Path(temp.name)
                        try:
                            with temp:
                                temp.write(data)
                                os.fchmod(temp.fileno(), mode)
                            if revision != etag(keymap.read_bytes()):
                                self.send_error(412)
                                return
                            pending.replace(keymap)
                        finally:
                            pending.unlink(missing_ok=True)
            except OSError:
                self.send_error(500)
                return
            self.send_response(204)
            self.send_header("ETag", etag(data))
            self.end_headers()

    with ThreadingHTTPServer(("127.0.0.1", port), EditorHandler) as server:
        print(f"Редактор Charybdis: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="localhost port (default: 8765)")
    args = parser.parse_args()
    serve_editor(install_editor(), args.port)


if __name__ == "__main__":
    main()
