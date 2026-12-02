"""宅建 2027 学習ノートをローカルで起動する（launch.bat から呼ばれる）。

- すでに起動していれば、ブラウザで開くだけ
- 起動していなければ docs/ をポート 8150 で配信し、サーバーが応答してからブラウザを開く
- 同じWi-Fiのスマホからも開けるよう、IPv4/IPv6 の両方で待ち受ける
usage: python tools/serve.py [port]
"""
import functools, http.server, os, socket, sys, threading, time, urllib.request, webbrowser

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8150
DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs')
URL = f'http://localhost:{PORT}/'


def app_running():
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/', timeout=1.5) as r:
            return '学習ノート' in r.read().decode('utf-8', 'replace')
    except Exception:
        return False


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # アクセスログは表示しない
        pass


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = False  # Windows で同じポートを二重に開かない
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except (AttributeError, OSError):
            pass
        super().server_bind()


def lan_addresses():
    try:
        return sorted({a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
                       if not a[4][0].startswith(('127.', '169.254.', '172.'))})
    except OSError:
        return []


def main():
    if app_running():
        print('すでに起動しています。ブラウザで開きます。')
        webbrowser.open(URL)
        time.sleep(2)
        return 0
    try:
        srv = Server(('::', PORT), functools.partial(Handler, directory=DOCS))
    except OSError as e:
        print(f'ポート {PORT} が別のプログラムで使われていて起動できません（{e}）。')
        print('ほかの「宅建 2027 学習ノート」の黒いウィンドウを閉じてから、もう一度ダブルクリックしてください。')
        return 1
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for _ in range(20):  # サーバーが応答するまで待ってからブラウザを開く
        if app_running(): break
        time.sleep(0.25)
    webbrowser.open(URL)
    print('宅建 2027 学習ノートを起動しました：', URL)
    for ip in lan_addresses():
        print(f'  同じWi-Fiのスマホからは  http://{ip}:{PORT}/')
    print('このウィンドウを閉じると終了します。')
    try:
        while True: time.sleep(3600)
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    sys.exit(main())
