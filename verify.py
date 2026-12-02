import re
import requests
import urllib.parse
from des import strEnc
from get_info import SERVICE


def _solve_captcha(session, base_url, timeout):
    """获取验证码图片并识别"""
    captcha_resp = session.get(f"{base_url}/am/validate.code", timeout=timeout)
    try:
        import ddddocr
        ocr = ddddocr.DdddOcr(show_ad=False)
        code = ocr.classification(captcha_resp.content)
        return code.strip()
    except ImportError:
        with open("captcha.png", "wb") as f:
            f.write(captcha_resp.content)
        return input(f"验证码图片已保存为 captcha.png，请输入验证码: ").strip()
    except Exception:
        return ""


def verify(username, password, timeout=10):
    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    })
    session.trust_env = False
    base_url = "https://idm.swu.edu.cn"

    # Step 1: 直接请求 uaaap /cas/login 进入登录页
    # （2026-12 起 of.swu.edu.cn → uaaap oauth2.0/authorize 会返回「未认证授权的服务」错误页，
    #   因此改用解码好的 service 直接构造请求）
    response = session.get(
        f"https://uaaap.swu.edu.cn/cas/login?service={urllib.parse.quote(SERVICE, safe='')}"
        "&federalEnable=true",
        allow_redirects=False, timeout=timeout
    )
    response = session.get(response.headers['Location'], allow_redirects=True, timeout=timeout)

    # Step 3: 提取参数
    random_key = re.search(r'id="random"[^>]*value="([^"]+)"', response.text).group(1)
    goto = re.search(r'name="goto"[^>]*value="([^"]+)"', response.text).group(1)
    sunqp = re.search(r'name="SunQueryParamsString"[^>]*value="([^"]+)"', response.text).group(1)

    # Step 4: 验证码 + 加密
    code = _solve_captcha(session, base_url, timeout)
    enc_user = strEnc(username, random_key, '', '')
    enc_pass = strEnc(password, random_key, '', '')

    data = {
        "IDToken1": enc_user,
        "IDToken2": enc_pass,
        "IDToken3": "",
        "goto": goto,
        "gotoOnFail": "",
        "SunQueryParamsString": sunqp,
        "encoded": "true",
        "validateCode": code,
        "gx_charset": "UTF-8"
    }

    response = session.post(f"{base_url}/am/UI/Login", data=data, allow_redirects=False, timeout=timeout)
    if response.status_code != 302:
        return None
    return response
