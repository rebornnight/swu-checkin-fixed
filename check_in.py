import time
import os
import json
import requests
from get_info import get_token, get_student_id, get_dormitory, get_transition_today
from verify import verify

_session = requests.Session()
_session.trust_env = False


def check_in(username: str, password: str, timeout: int = 10):
    def vacation_enable(token, timeout):
        headers = {"fighter-auth-token": token}
        url = 'https://of.swu.edu.cn/gateway/fighter-baida/api/flow-ext/start-process-instance-by-key'
        params = {'processDefinitionKey': 'XSQJXJ'}
        response = _session.post(headers=headers, params=params, json={}, url=url, timeout=timeout)
        if response.json()["code"] == 200 or response.json()["code"] == 1100:
            return 0
        else:
            return 1

    def checkin_post(token, timeout):
        try:
            transition_today = get_transition_today(token)
            if transition_today is None:
                return None
            formid = transition_today["formId"]
            id = transition_today["id"]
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
                lat, lng = 29.8200, 106.4280
            payload = {
                "id": id,
                "formId": formid,
                "tsrq": time.strftime("%Y-%m-%d"),
                "xh": get_student_id(token),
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
            response = _session.post(url, headers=headers, params=params, data=json.dumps(payload), timeout=timeout).json()["data"]
            return response
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
            return 4

    if not verify(username, password, timeout):
        return 3
    token = get_token(username, password, timeout)
    if vacation_enable(token, timeout):
        return 5
    transition_today = get_transition_today(token, timeout)
    if not transition_today:
        return 0
    if transition_today["qdzt"] == "已签到":
        return 2
    post_result = checkin_post(token, timeout)
    if post_result == 4:
        return 4
    return 1


if __name__ == "__main__":
    print("开始执行签到...")
    user = os.getenv("SWU_USERNAME", "").strip()
    pwd = os.getenv("SWU_PASSWORD", "").strip()

    if not user or not pwd:
        print("缺少账号密码，请设置 SWU_USERNAME/SWU_PASSWORD。")
        raise SystemExit(1)

    print("已从环境变量读取账号信息。")

    result = check_in(user, pwd)
    message_map = {
        0: "今日暂无签到任务。",
        1: "签到成功。",
        2: "今日已签到，无需重复操作。",
        3: "账号或密码验证失败，请检查后重试。",
        4: "连接错误或请求超时，请稍后重试。",
        5: "请假中，请检查是否有打卡任务。"
    }
    print(message_map.get(result))
