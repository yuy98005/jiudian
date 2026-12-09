# -*- coding: utf-8 -*-
"""
完整镜像抓取器 —— 一次登录拿全（低速、结束登出）
用法: python3 grab.py <end>  end = admin|agent|member
凭据从环境变量读: HHG_USER / HHG_PASS / HHG_SAFE
产出: capture/<end>/raw/ 下按原站路径存字节级原始响应
"""
import sys, os, json, time, re, ssl, gzip, io
import urllib.request, urllib.parse, http.cookiejar

END_CFG = {
    'admin':  {'line': 'https://c2.gs2566762andapple.com', 'game': 'https://2001c2.gs2566762andapple.com'},
    'agent':  {'line': 'https://b2.zjs7769535andapple.com', 'game': 'https://2001b2.zjs7769535andapple.com'},
    'member': {'line': 'https://f2.hy9635599andapple.com', 'game': 'https://2001f2.hy9635599andapple.com'},
}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'capture')
DELAY = 2.0   # 每次请求间隔，低速

ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE

class Grabber:
    def __init__(self, end):
        self.end = end
        self.cfg = END_CFG[end]
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj),
            urllib.request.HTTPSHandler(context=ctx))
        self.opener.addheaders = [('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36')]
        self.outdir = os.path.join(OUT, end, 'raw')
        os.makedirs(self.outdir, exist_ok=True)
        self.log_fp = open(os.path.join(OUT, end, 'grab.log'), 'a', encoding='utf-8')

    def log(self, *a):
        msg = ' '.join(str(x) for x in a)
        print(msg, flush=True)
        self.log_fp.write(time.strftime('%H:%M:%S ') + msg + '\n'); self.log_fp.flush()

    def get(self, url, save_as=None, referer=None):
        """GET 返回 (status, final_url, bytes)。save_as: 相对 outdir 路径则落盘"""
        hdrs = {}
        if referer: hdrs['Referer'] = referer
        req = urllib.request.Request(url, headers=hdrs)
        try:
            r = self.opener.open(req, timeout=20)
            body = r.read()
            if r.headers.get('Content-Encoding') == 'gzip':
                body = gzip.decompress(body)
            st, fu = r.status, r.geturl()
        except urllib.error.HTTPError as e:
            body = e.read() if e.fp else b''
            st, fu = e.code, getattr(e, 'url', url)
        except Exception as e:
            self.log('ERR', url[:90], str(e)[:80])
            return 0, url, b''
        self.log('GET', st, len(body), url[:110])
        if save_as and st == 200 and body:
            fp = os.path.join(self.outdir, save_as)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, 'wb') as f:
                f.write(body)
        time.sleep(DELAY)
        return st, fu, body

    def post(self, url, data, save_as=None, referer=None):
        hdrs = {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                'X-Requested-With': 'XMLHttpRequest'}
        if referer: hdrs['Referer'] = referer
        if isinstance(data, dict):
            data = urllib.parse.urlencode(data).encode()
        req = urllib.request.Request(url, data=data, headers=hdrs)
        try:
            r = self.opener.open(req, timeout=20)
            body = r.read()
            if r.headers.get('Content-Encoding') == 'gzip':
                body = gzip.decompress(body)
            st, fu = r.status, r.geturl()
        except urllib.error.HTTPError as e:
            body = e.read() if e.fp else b''
            st, fu = e.code, url
        except Exception as e:
            self.log('ERR POST', url[:90], str(e)[:80])
            return 0, url, b''
        self.log('POST', st, len(body), url[:110])
        if save_as and st == 200 and body:
            fp = os.path.join(self.outdir, save_as)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, 'wb') as f:
                f.write(body)
        time.sleep(DELAY)
        return st, fu, body

def session_path(url):
    """从 URL 提取 /(S(xxx)) 段"""
    m = re.search(r'/\(S\([^)]+\)\)', url)
    return m.group(0) if m else ''

def main():
    end = sys.argv[1] if len(sys.argv) > 1 else 'member'
    phase = sys.argv[2] if len(sys.argv) > 2 else 'static'
    g = Grabber(end)
    if phase == 'static':
        grab_static(g)
    g.log('phase done:', phase)

def grab_static(g):
    """免登录阶段：入口页 + 静态资源探活（不依赖凭据）"""
    # 入口页原始 HTML
    st, fu, body = g.get('https://hhg5589.net/', 'index-entry.html')
    # 主域入口静态
    for p in re.findall(r'(?:src|href)="(/[^"]+\.(?:css|js))[^"]*"', body.decode('utf-8', 'ignore'))[:30]:
        g.get('https://hhg5589.net' + p, 'entry-assets' + p.replace('/', '_'))

if __name__ == '__main__':
    main()
