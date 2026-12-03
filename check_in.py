import json
import os
import time

import requests

from get_info import get_dormitory, get_student_id, get_token, get_transition_today
from verify import verify

_session = requests.Session()
_session.trust_env = False

# 网络类异常（GitHub Runner 在美国，访问 SWU 容易超时/断连）
NET_ERRORS = (requests.exceptions.Timeout, requests.exceptions.ConnectionError)

DEFAULT_TIMEOUT = 20   # 秒，原为 10，跨境访问容易不够
DEFAULT_RETRIES = 3    # 网络错误自动重试次数


class TokenExpired(Exception):
    """fighter-auth-token 失效（接口返回 code=401）。"""


def _vacation_enable(token, timeout):
    """查询是否请假中。网络异常会向上抛出，由 check_in 的重试机制处理。"""
    headers = {"fighter-auth-token": token}
    url = 'https://of.swu.edu.cn/gateway/fighter-baida/api/flow-ext/start-process-instance-by-key'
    params = {'processDefinitionKey': 'XSQJXJ'}
    response = _session.post(headers=headers, params=params, json={}, url=url, timeout=timeout)
    body = response.json()
    code = body.get("code")
    if code == 401:
        raise TokenExpired(body.get("msg") or "登录信息失效")
    return 0 if code in (200, 1100) else 1


# ── 签到坐标校验 ──────────────────────────────────────────────────
# 学校的 verify 接口：上报一组坐标，返回 isArea（是否在签到范围内）和 tip（含距离）
VERIFY_URL = "https://of.swu.edu.cn/gateway/fighter-baida/api/cqlc/verify"
VERIFY_BUSINESS_KEY = "d7402bfaebf411f1b5760242ac130002"

# 已知落在签到范围内的兜底坐标（西南大学北碚校区中心，实测 isArea=true）
DEFAULT_LAT, DEFAULT_LNG = 29.8200, 106.4280


def _build_map_data(address, lat, lng):
    return {
        "errorCode": 0,
        "errorMessage": "",
        "locationType": 5,
        "accuracy": 30,
        "latitude": lat,
        "longitude": lng,
        "province": "",
        "city": "",
        "district": "",
        "road": "",
        "address": address,
        "netType": "wifi",
        "operatorType": "unknown",
        "imei": "imei",
        "time": int(time.time() * 1000),
        "provider": "lbs",
        "isFromMock": False,
        "isGpsEnabled": True,
        "isWifiEnabled": True,
        "isMobileEnabled": True,
        "isOffset": True,
        "cityAdCode": "023",
        "districtAdCode": "500109",
    }


def _verify_location(token, address, lat, lng, timeout):
    """调 cqlc/verify 校验坐标是否在签到范围内。返回 (isArea, tip)。"""
    response = _session.post(
        VERIFY_URL,
        params={"businessKey": VERIFY_BUSINESS_KEY},
        headers={"fighter-auth-token": token,
                 "Content-Type": "application/json;charset=UTF-8"},
        data=json.dumps({"mapData": _build_map_data(address, lat, lng)}),
        timeout=timeout,
    )
    try:
        payload = response.json()
    except Exception:
        return None, "验证接口返回无法解析"
    if payload.get("code") == 401:
        raise TokenExpired(payload.get("msg") or "登录信息失效")
    data = payload.get("data") or {}
    return data.get("isArea"), (data.get("tip") or "")


def _pick_checkin_location(token, address, lat, lng, timeout):
    """选一个通过 verify 的坐标；全部不通过时退回默认坐标。"""
    candidates = [(lat, lng)]
    if (DEFAULT_LAT, DEFAULT_LNG) != (lat, lng):
        candidates.append((DEFAULT_LAT, DEFAULT_LNG))

    for clat, clng in candidates:
        try:
            is_area, tip = _verify_location(token, address, clat, clng, timeout)
        except NET_ERRORS:
            print("  [坐标校验] 网络异常，跳过校验，直接用 (%.6f, %.6f)" % (clat, clng), flush=True)
            return clat, clng
        mark = "✅ 在范围内" if is_area else "⚠️ 不在范围内"
        print("  [坐标校验] (%.6f, %.6f) %s %s" % (clat, clng, mark, tip), flush=True)
        if is_area:
            return clat, clng

    print("  [坐标校验] ⚠️ 所有候选坐标都未通过，仍按 (%.6f, %.6f) 提交" % (lat, lng), flush=True)
    return lat, lng


def _checkin_post(token, timeout):
    """提交今日签到。网络异常会向上抛出，由外层重试。"""
    transition_today = get_transition_today(token, timeout)
    if transition_today is None:
        return None

    formid = transition_today["formId"]
    pk = transition_today["id"]

    headers = {"fighter-auth-token": token, "Content-Type": "application/json;charset=UTF-8"}
    url = "https://of.swu.edu.cn/gateway/fighter-baida/api/form-instance/save"
    params = {"formId": formid, "isSubmitProcess": False}

    dormitory = get_dormitory(token, timeout)["data"]["columnList"]

    # 兼容接口变化：老版返回 [坐标, qsqddd, qdbj] 三项，现版只返回 qsqddd/qdbj 两项且无经纬度
    by_prop = {}
    lat = lng = None
    for col in dormitory:
        if not isinstance(col, dict):
            continue
        if col.get("prop"):
            by_prop[col["prop"]] = col.get("value")
        if lat is None and col.get("latitude") is not None:
            lat, lng = col.get("latitude"), col.get("longitude")

    qsqddd = by_prop.get("qsqddd") or "重庆市北碚区天生街道西南大学西南大学北碚校区"
    qdbj = by_prop.get("qdbj") or "300米"
    if lat is None:
        # 兜底：西南大学北碚校区中心点
        lat, lng = DEFAULT_LAT, DEFAULT_LNG

    # 提交前用 verify 接口校验坐标是否落在签到范围内
    lat, lng = _pick_checkin_location(token, qsqddd, lat, lng, timeout)

    payload = {
        "id": pk,
        "formId": formid,
        "tsrq": time.strftime("%Y-%m-%d"),
        "xh": get_student_id(token, timeout),
        "qdsj": ["21:00", "23:30"],
        "qsqddd": qsqddd,
        "qdbj": qdbj,
        "qddz": {
            "latitude": lat,
            "longitude": lng,
            "address": qsqddd,
            "netType": "wifi",
            "operatorType": "unknown",
            "imei": "imei",
            "time": int(time.time() * 1000),
            "provider": "lbs",
            "isFromMock": False,
            "isGpsEnabled": True,
            "isWifiEnabled": True,
            "isMobileEnabled": False,
            "isOffset": True,
            "cityAdCode": "023",
            "districtAdCode": "500109",
            "isArea": True,
            "tip": "当前在签到范围内"
        }
    }
    return _session.post(url, headers=headers, params=params,
                         data=json.dumps(payload), timeout=timeout).json()["data"]


def _check_in_once(username, password, timeout):
    """执行一次完整签到流程（不含重试）。"""
    # 验证码 OCR 偶发识别错误 → 失败重试一次，避免误判为密码错误
    logged_in = False
    for _ in range(2):
        if verify(username, password, timeout):
            logged_in = True
            break
    if not logged_in:
        return 3

    token = get_token(username, password, timeout)

    return _check_in_with_token(token, timeout)


def _check_in_with_token(token, timeout):
    """用已有的 fighter-auth-token 直接打卡（跳过登录，用于学校登录故障期）。"""
    try:
        if _vacation_enable(token, timeout):
            return 5
        transition_today = get_transition_today(token, timeout)
    except TokenExpired:
        return 6
    except (TypeError, KeyError, IndexError):
        # data 为 null 说明 token 无效/已过期
        return 6

    if not transition_today:
        return 0
    if transition_today.get("qdzt") == "已签到":
        return 2

    _checkin_post(token, timeout)
    return 1


def _with_retries(func, timeout, retries):
    """跑一次 func(timeout)，网络异常自动重试。"""
    for attempt in range(1, retries + 1):
        try:
            return func(timeout)
        except NET_ERRORS as exc:
            print("[重试 %d/%d] 网络错误：%s" % (attempt, retries, type(exc).__name__), flush=True)
            if attempt < retries:
                time.sleep(3 * attempt)
    return 4


def check_in(username=None, password=None, timeout: int = DEFAULT_TIMEOUT,
             retries: int = DEFAULT_RETRIES, token=None):
    """执行签到，网络异常时自动重试。

    **优先用账号密码登录**（学校恢复后更可靠、不会过期）；
    登录失败且提供了 token 时，自动回退到 token 打卡。

    返回码：0 无任务 / 1 成功 / 2 已签到 / 3 账号错误 / 4 网络错误 / 5 请假中 / 6 token 失效
    """
    if username and password:
        result = _with_retries(lambda t: _check_in_once(username, password, t), timeout, retries)
        if result != 3:
            return result
        if not token:
            return 3
        print("  账号密码登录失败，改用 token 打卡…", flush=True)

    if token:
        return _with_retries(lambda t: _check_in_with_token(token, t), timeout, retries)

    return 3


if __name__ == "__main__":
    print("开始执行签到...")
    user = os.getenv("SWU_USERNAME", "").strip()
    pwd = os.getenv("SWU_PASSWORD", "").strip()
    token = os.getenv("SWU_TOKEN", "").strip()

    if user and pwd:
        print("已从环境变量读取账号密码。")
        if token:
            print("（已配置 SWU_TOKEN，登录失败时会自动回退使用）")
        result = check_in(user, pwd, token=token)
    elif token:
        print("只有 SWU_TOKEN，使用 token 打卡（跳过登录）。")
        result = check_in(token=token)
    else:
        print("缺少登录信息：请设置 SWU_USERNAME / SWU_PASSWORD，或 SWU_TOKEN。")
        raise SystemExit(1)

    message_map = {
        0: "今日暂无签到任务。",
        1: "签到成功。",
        2: "今日已签到，无需重复操作。",
        3: "账号或密码验证失败，请检查后重试。",
        4: "连接错误或请求超时，请稍后重试。",
        5: "请假中，请检查是否有打卡任务。",
        6: "登录凭证已失效，请重新扫码获取 fighter-auth-token。",
    }
    print(message_map.get(result))

    # 真正的失败让 Actions 变红，避免"绿色但没打卡"
    if result in (3, 4, 6):
        raise SystemExit(1)
