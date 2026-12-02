# -*- coding: utf-8 -*-
"""一键获取 SWU fighter-auth-token。

原理：启动一个独立 Chrome（不影响你现有浏览器）→ 打开 of.swu.edu.cn →
你用钉钉扫码登录 → 脚本自动从 localStorage 里读出 token 并打印/保存。

用法：
    python get_token_from_browser.py            # 默认等待 300 秒
    python get_token_from_browser.py --timeout 600
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

from websocket import create_connection

URL = 'https://of.swu.edu.cn/'
# 新版门户把 token 存在 access_token；旧版/其它部署可能是 fighter-auth-token
TOKEN_KEYS = ['access_token', 'fighter-auth-token', 'token']

CANDIDATES = [
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
]


def find_browser():
    for p in CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def start_browser(exe, port, profile):
    args = [
        exe,
        '--remote-debugging-port=%d' % port,
        '--user-data-dir=' + profile,
        '--no-first-run',
        '--no-default-browser-check',
        '--disable-popup-blocking',
        URL,
    ]
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def get_json(path, retries=40):
    for _ in range(retries):
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d%s' % (PORT, path), timeout=2) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception:
            time.sleep(0.5)
    return None


def pick_target(targets):
    for t in targets or []:
        if t.get('type') == 'page' and 'of.swu.edu.cn' in (t.get('url') or ''):
            return t
    for t in targets or []:
        if t.get('type') == 'page':
            return t
    return None


def eval_js(ws, expr):
    mid = 1
    ws.send(json.dumps({'id': mid, 'method': 'Runtime.evaluate',
                        'params': {'expression': expr, 'returnByValue': True}}))
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            resp = json.loads(ws.recv())
        except Exception:
            return None
        if resp.get('id') == mid:
            return (resp.get('result') or {}).get('result', {}).get('value')
    return None


PARSE_JS = """
(function () {
  var keys = %s;
  for (var i = 0; i < keys.length; i++) {
    var raw = localStorage.getItem(keys[i]);
    if (!raw) continue;
    try {
      var v = JSON.parse(raw);
      if (typeof v === 'string' && v) return v;
      if (v && typeof v === 'object') {
        var t = v.token || v.value || v.access_token || null;
        if (t) return t;
      }
    } catch (e) {}
    if (raw.length < 200) return raw;
  }
  return null;
})()
""" % json.dumps(TOKEN_KEYS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--timeout', type=int, default=300)
    ap.add_argument('--port', type=int, default=9333)
    ap.add_argument('--no-checkin', action='store_true', help='只取 token，不自动打卡')
    args = ap.parse_args()

    global PORT
    PORT = args.port

    exe = find_browser()
    if not exe:
        print('❌ 找不到 Chrome / Edge')
        return 1

    profile = os.path.join(tempfile.gettempdir(), 'swu-token-profile')
    print('启动浏览器：', exe)
    proc = start_browser(exe, PORT, profile)

    ver = get_json('/json/version')
    if not ver:
        print('❌ 无法连接 Chrome 调试端口，可能端口被占用（可换 --port）')
        proc.terminate()
        return 1

    print('')
    print('=' * 62)
    print('  请在刚打开的浏览器窗口里操作：')
    print('    1. 点右上角「登录」')
    print('    2. 用钉钉扫码完成登录')
    print('    3. 等脚本自动读取 token（最多 %d 秒）' % args.timeout)
    print('=' * 62)
    print('')

    deadline = time.time() + args.timeout
    token = None
    ws = None
    last_note = 0
    connected_note = False

    while time.time() < deadline:
        targets = get_json('/json', retries=3)
        target = pick_target(targets)
        if target:
            try:
                if ws is None:
                    ws = create_connection(target['webSocketDebuggerUrl'], timeout=5)
                    connected_note = False
                if not connected_note:
                    here = eval_js(ws, 'location.href')
                    print('  ✅ 已接管页面: %s' % (str(here)[:90] if here else '(未知)'))
                    connected_note = True
                val = eval_js(ws, PARSE_JS)
                if val:
                    token = str(val).strip()
                    break
            except Exception:
                try:
                    if ws:
                        ws.close()
                except Exception:
                    pass
                ws = None
        now = time.time()
        if now - last_note > 10:
            print('  …等待扫码登录中（剩余 %.0f 秒）' % (deadline - now))
            last_note = now
        time.sleep(1.5)

    if ws:
        try:
            ws.close()
        except Exception:
            pass

    if not token:
        print('\n❌ 超时，没读到 token')
        print('   请确认已用钉钉扫码并成功进入 of.swu.edu.cn 首页')
        try:
            proc.terminate()
        except Exception:
            pass
        return 1

    print('\n✅ 读取成功！token 长度:', len(token))
    print('   token:', token)

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.token_cache')
    with open(out, 'w', encoding='utf-8') as f:
        f.write(token)
    print('\n   已保存到:', out)

    if not args.no_checkin:
        print('\n' + '=' * 62)
        print('  直接用这个 token 执行打卡…')
        print('=' * 62)
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from check_in import check_in as do_check_in
            result = do_check_in(token=token)
            messages = {
                0: '今日暂无签到任务。',
                1: '签到成功。',
                2: '今日已签到，无需重复操作。',
                3: '账号或密码验证失败。',
                4: '连接错误或请求超时。',
                5: '请假中，请检查是否有打卡任务。',
                6: '登录凭证已失效。',
            }
            print('  返回码: %s' % result)
            print('  %s' % messages.get(result, '未知结果'))
        except Exception as exc:
            print('  ❌ 打卡出错: %s: %s' % (type(exc).__name__, exc))

    print('\n   手动用法：')
    print('     $env:SWU_TOKEN = "%s"' % token)
    print('     python check_in.py')
    print('\n   （浏览器窗口可以直接关掉）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
