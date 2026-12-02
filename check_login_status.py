# -*- coding: utf-8 -*-
"""检测 SWU 联邦登录（西大2.0认证）是否已恢复。

用法：python check_login_status.py
退出码：0 = 正常，1 = 学校侧异常
"""
import re
import sys
import urllib.parse

import requests

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

FRONT = 'https://of.swu.edu.cn/#/casLogin'
TO_CAS = ('https://of.swu.edu.cn/gateway/fighter-middle/api/integrate/uaap/cas/to-cas-login'
          '?next=%2F&thirdPartyName=&frontUrl=' + urllib.parse.quote(FRONT, safe=''))


def main():
    s = requests.Session()
    s.headers.update({'User-Agent': UA})
    s.trust_env = False

    # 1) 官方入口拿 service
    r = s.get(TO_CAS, allow_redirects=False, timeout=20)
    if r.status_code != 302 or not r.headers.get('Location'):
        print('❌ to-cas-login 异常: HTTP %s' % r.status_code)
        return 1
    login_url = r.headers['Location']
    service = urllib.parse.parse_qs(urllib.parse.urlparse(login_url).query)['service'][0]

    # 2) 联邦登录入口
    fed = ('https://of.swu.edu.cn/cas/oauth/login/SWU_CAS2_FEDERAL?service='
           + urllib.parse.quote(service, safe=''))
    r = s.get(fed, allow_redirects=False, timeout=20)
    loc = r.headers.get('Location', '')
    if r.status_code != 302 or 'authorize' not in loc:
        print('❌ 联邦入口异常: HTTP %s Location=%s' % (r.status_code, loc[:80]))
        return 1

    # 3) 看 uaaap authorize 是 302（正常）还是 200 错误页（学校配置问题）
    r = s.get(loc, allow_redirects=False, timeout=20)
    loc2 = r.headers.get('Location', '')
    if r.status_code == 302:
        print('✅ 联邦登录已恢复（authorize 正常 302）')
        print('   下一跳: %s' % loc2[:120])
        return 0

    title = re.search(r'<title>(.*?)</title>', r.text or '', re.S)
    body = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r.text or '')).strip()
    print('❌ 联邦登录仍未恢复')
    print('   authorize 返回: HTTP %s「%s」' % (r.status_code, title.group(1).strip() if title else ''))
    if '未认证授权' in body:
        print('   原因: 学校 OAuth 配置不一致（of 生成的 redirect_uri 带 :443，uaaap 不认）')
    print('   建议: 等学校修复；期间用手机 App / 扫码登录手动打卡')
    return 1


if __name__ == '__main__':
    sys.exit(main())
