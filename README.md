# swu-checkin-fixed

西南大学**每日查寝自动签到**脚本：定时登录 SWU 统一身份认证，自动定位并提交当日打卡。

修复了 2026 年 4 月 SWU CAS 登录升级（`uaaap` 联邦登录 + 动态密钥 + 验证码）后原 [swu-checkin](https://github.com/Sorynthia/swu-checkin) 项目失效的问题。

> ⚠️ 本项目仅供**学习交流与技术研究**，请勿用于违反校规校纪、法律法规的用途。使用产生的一切后果由使用者自行承担，详见文末 [免责声明](#免责声明)。

---

## 目录

- [功能特性](#功能特性)
- [最近更新](#最近更新)
- [与原项目的改进](#与原项目的改进)
- [登录原理](#登录原理)
- [快速开始](#快速开始)
  - [方式一：本地运行](#方式一本地运行)
  - [方式二：GitHub Actions + cron-job.org 定时签到](#方式二github-actions--cron-joborg-定时签到)
- [验证码处理](#验证码处理)
- [返回码](#返回码)
- [常见问题](#常见问题)
- [文件说明](#文件说明)
- [项目来源](#项目来源)
- [免责声明](#免责声明)

---

## 功能特性

| 能力 | 说明 |
|---|---|
| 自动登录 | SWU 统一身份认证联邦登录（`of` → `uaaap` → `idm`）|
| 验证码识别 | `ddddocr` 自动 OCR；未安装时降级为手动输入 |
| 自动打卡 | 查询今日任务 → 自动填宿舍定位 → 提交签到 |
| 打卡时段 | 21:00–23:30（代码内置 `qdsj = ["21:00", "23:30"]`）|
| 幂等去重 | 今日已签到直接返回，重复触发无副作用 |
| 定时触发 | GitHub Actions + cron-job.org 外部触发（比 Actions 自带 `schedule` 准时）|
| 手动触发 | `workflow_dispatch`，Actions 页面一键运行 |

## 最近更新

### 2026-11-30 · 修复 `getDormitory` 接口变更引发的崩溃

学校接口返回结构发生变化：

| | `columnList` 结构 |
|---|---|
| **旧版** | 3 项：`[坐标对象(含 latitude/longitude), qsqddd, qdbj]` |
| **新版** | 2 项：`[{prop:"qsqddd", value:"..."}, {prop:"qdbj", value:"300米"}]`，**不再返回经纬度** |

原代码硬编码下标 `dormitory[0]/[1]/[2]`，接口一变就直接 `IndexError: list index out of range`，导致 GitHub Actions 从 11-28 起连续失败。

**修复方式**（[check_in.py](check_in.py)）：

- 改为按 `prop` 字段名取值，不再依赖数组顺序与数量
- 字段缺失时使用默认值
- 接口不再返回坐标时，使用西南大学北碚校区中心坐标兜底（`29.8200, 106.4280`），实测可正常提交

## 与原项目的改进

| 问题 | 原项目 | 本修复 |
|------|--------|--------|
| 登录路径 | `of → idm` 直连，2026-04 起失效 | 增加 `uaaap.swu.edu.cn` 联邦登录中间层，带 `federalEnable=true` |
| 加密密钥 | 硬编码密钥调用 `des()` | 从登录页**动态提取** `random` 值，用 `strEnc(data, random_key, '', '')` 3DES 加密 |
| 验证码 | 不支持（升级前无验证码） | 集成 `ddddocr` 自动识别，降级为手动输入 |
| Token 兑换 | 调 `callbackAuthorize` API（返回 412 反爬） | 将 uaaap 签发的 ST 转换为 CD code 格式，走正常 OAuth 回调 |
| CI 部署 | 无 | GitHub Actions + cron-job.org 外部定时触发 |
| 接口兼容 | 硬编码字段下标 | 按 `prop` 取值，接口改版不影响 |

## 登录原理

2026-04 升级后的 SWU CAS 登录链为联邦登录（`uaaap` 中间层 + 动态密钥 + 验证码）：

```
of.swu.edu.cn
  └─ GET /cas/oauth/login/SWU_CAS2_FEDERAL → 获取 state（不跟随重定向）
       ↓
uaaap.swu.edu.cn
  └─ 提取 service 参数
  └─ 带 federalEnable=true 重新请求 → 302 到 idm.swu.edu.cn
       ↓
idm.swu.edu.cn 登录页
  └─ 提取动态 random 密钥 / goto / SunQueryParamsString
  └─ 获取验证码（ddddocr OCR 或手动输入）
  └─ strEnc(user, random) / strEnc(pass, random) 3DES 加密
  └─ POST /am/UI/Login
       ↓
跟随重定向 → 拿到 uaaap 签发的 ST
  └─ transform(ST) → 生成 CD code
  └─ GET /cas/oauth/callback/...?code=CD-xxx@@hxbeat&state=xxx
       ↓
获取最终 ST → GET exchange-token → fighter-auth-token
```

拿到 `fighter-auth-token` 后即可调用打卡相关接口。

## 快速开始

### 方式一：本地运行

#### 1. 环境要求

- Python 3.8+（CI 使用 3.11）
- 依赖见 [`requirements.txt`](requirements.txt)：`requests` + `ddddocr`
  - `ddddocr` 只用于验证码识别，**不装也能跑**（会降级为手动输入）

#### 2. 安装依赖

```bash
python -m venv .venv
```

```bash
.venv\Scripts\activate
```

```bash
pip install -r requirements.txt
```

> macOS / Linux 用 `source .venv/bin/activate`

#### 3. 设置环境变量

账号密码**只从环境变量读取**，不支持命令行参数：

```powershell
# Windows PowerShell
$env:SWU_USERNAME = "你的学号"
$env:SWU_PASSWORD = "你的密码"
```

```bash
# Linux / macOS
export SWU_USERNAME="你的学号"
export SWU_PASSWORD="你的密码"
```

#### 4. 运行签到

```bash
python check_in.py
```

脚本会打印结果，含义见 [返回码](#返回码)。

#### 只验证账号密码（不打卡）

```bash
python -c "from verify import verify; print(verify('学号', '密码'))"
```

`verify()` 会完整走一遍登录链（到 idm 登录成功为止，不兑换 token、不打卡）：成功返回响应对象，失败返回 `None`。

### 方式二：GitHub Actions + cron-job.org 定时签到

> 为什么不用 GitHub 自带的 `schedule`？实测它的定时触发很不稳定（常延迟数十分钟甚至漏触发）。改用 cron-job.org 准时调用 GitHub API 触发 `workflow_dispatch`。

#### Step 1 · 把仓库推到你的 GitHub

Fork 本仓库，或新建自己的仓库后推送。

#### Step 2 · 配置 Secrets

仓库 → `Settings` → `Secrets and variables` → `Actions` → `New repository secret`：

| 名称 | 值 |
|------|-----|
| `SWU_USERNAME` | 学号 |
| `SWU_PASSWORD` | 密码 |

#### Step 3 · 生成 Personal Access Token

用于让 cron-job.org 调用 GitHub Actions API。

推荐使用 **Fine-grained token**：

1. https://github.com/settings/tokens → `Generate new token` → **Fine-grained tokens**
2. Repository access → `Only select repositories` → 只选本仓库
3. Permissions → Repository permissions → **Actions: Read and write**
4. 有效期建议 90 天

> ⚠️ 不要把 token 发到公开场合（截图、issue、群聊）。一旦泄露立刻到 https://github.com/settings/tokens 撤销重建。

#### Step 4 · 创建 cron-job.org 任务

在 [cron-job.org](https://cron-job.org) 新建任务：

| 配置项 | 值 |
|---|---|
| **URL** | `https://api.github.com/repos/你的用户名/swu-checkin-fixed/actions/workflows/checkin.yml/dispatches` |
| **请求方法** | `POST` |
| **标头** | `Authorization: Bearer 你的PAT`<br>`Accept: application/vnd.github+json`<br>`Content-Type: application/json` |
| **请求本体** | `{"ref":"main"}` |
| **时区** | `Asia/Shanghai` |

**频率建议：每天 21:05、22:05、23:05 各触发一次（北京时间）**

- 整点（21:00）学校服务器并发高，容易打卡失败
- 错开 5 分钟成功率明显更高
- 多次触发不怕重复：脚本幂等（返回码 `2` = 今日已签到，自动跳过）

如果时区设成 UTC，需要换算：北京时间 21:05 / 22:05 / 23:05 = UTC 13:05 / 14:05 / 15:05。

#### Step 5 · 验证

推荐在 **GitHub Actions 页面**验证：

- 打开仓库的 `Actions` 标签 → 查看最新运行日志
- 或命令行：`gh run list -R 用户名/swu-checkin-fixed -L 5`

> **关于 cron-job.org 的「测试运行」按钮**
>
> GitHub 的 `dispatches` 接口按规范返回 **204 No Content（空响应体）**，cron-job.org 的测试运行功能读不到内容，可能提示「无法验证您的测试运行请求」。**这不影响实际定时触发**——只要 Actions 里有新运行记录，就说明触发成功。
>
> 另外，GitHub 对**未认证**请求按 IP 限流 60 次/小时（带 token 是 5000 次/小时），用浏览器直接打开 API 地址会很快耗尽额度并返回 403，属正常现象。

### 方式三：Token 方式（学校登录故障时的备用方案）

如果学校的统一身份认证（西大 2.0 认证）临时故障、账号密码登录走不通，可以直接用 `fighter-auth-token` 打卡，**完全跳过登录**。

#### 1. 获取 token

在浏览器里手动登录 https://of.swu.edu.cn （用钉钉扫码），然后：

1. 按 `F12` → `Application`（应用）→ `Local Storage` → `https://of.swu.edu.cn`
2. 找到 key **`access_token`**，复制它的值（16 位字符）

也可以运行仓库自带的辅助脚本（会打开一个独立浏览器，扫码后自动读取）：

```bash
python get_token_from_browser.py
```

#### 2. 配置成 Secret

```bash
gh secret set SWU_TOKEN -R 你的用户名/swu-checkin-fixed -b "你的token"
```

或者在仓库网页：`Settings → Secrets and variables → Actions → New repository secret`，名称填 `SWU_TOKEN`。

#### 3. 运行

脚本会**优先使用 `SWU_TOKEN`**，存在时直接跳过登录：

```bash
python check_in.py
```

> token 有效期由学校服务器控制（通常几天到几周），失效后日志会显示「登录凭证已失效」，重新获取并更新 Secret 即可。

---

## 📌 Fork / 复用时必须修改的地方

| 位置 | 改成什么 |
|---|---|
| cron-job.org 任务里的 URL | `https://api.github.com/repos/你的用户名/swu-checkin-fixed/...` |
| GitHub Secrets | `SWU_USERNAME` / `SWU_PASSWORD`（账号密码方式）<br>或 `SWU_TOKEN`（token 方式）|
| 命令行里的 `-R` 参数 | `你的用户名/swu-checkin-fixed` |
| 本地辅助脚本 `get_token.bat` / `run_checkin.bat` | 里面的 **Python 路径** 和 **仓库名** |

> 本文档示例里出现的 `rebornnight` 是作者账号，**复用时请换成你自己的 GitHub 用户名**。

## 验证码处理

登录时自动从 `idm.swu.edu.cn` 获取验证码：

| 情况 | 行为 |
|---|---|
| 已安装 `ddddocr` | 自动 OCR 识别，无需人工干预 |
| 未安装 `ddddocr`（ImportError）| 验证码保存为 `captcha.png`，脚本提示手动输入 |
| OCR 识别失败 | 按空验证码重试；连续失败请检查能否访问 `idm.swu.edu.cn` |

> 代码已设置 `trust_env = False` 跳过系统代理环境变量。本地运行建议**关闭 VPN / 全局代理**，否则可能出现 SSL 握手失败。

## 返回码

| 代码 | 含义 |
|------|------|
| `0` | 今日暂无签到任务 |
| `1` | 签到成功 |
| `2` | 今日已签到，无需重复 |
| `3` | 账号或密码验证失败 |
| `4` | 连接错误或请求超时 |
| `5` | 请假中，请检查是否有打卡任务 |

> 对应 `check_in()` 的返回值；直接运行 `python check_in.py` 会打印对应文案。

## 常见问题

**Q：提示缺少账号密码**
先设置 `SWU_USERNAME` / `SWU_PASSWORD` 环境变量再运行。

**Q：返回码 3（账号或密码验证失败）**
检查学号密码是否正确；也可能是验证码识别错误，重跑一次通常能过。

**Q：返回码 4（连接错误 / 超时）**
本地先确认能访问 `of.swu.edu.cn` 且未开代理；GitHub Actions 场景多为美国 Runner 连不上校园网。

**Q：Actions 在美国跑不动怎么办**
改用国内 CI（阿里云·云效、腾讯云 CODING、Gitee Go），或本地 + 系统计划任务（Windows 任务计划程序 / crontab）。

**Q：Actions 显示成功，但其实今天没打卡？**
只要今天状态是「已签到」，脚本会提前返回（返回码 `2`），此时日志显示「今日已签到，无需重复操作」。这是正常逻辑，不代表真的执行了打卡。

**Q：cron-job.org 点「测试运行」报「无法验证」**
见 [Step 5](#step-5--验证) 的说明：GitHub 返回 204 空响应导致，**不影响定时触发**，以 Actions 运行记录为准。

**Q：定时任务没触发**
检查 cron-job.org 的时区与频率；确认 PAT 未过期、具备 `Actions: Read and write` 权限。

**Q：只想手动，不要定时**
在 Actions 页面点 `Run workflow`，或本地运行 `python check_in.py`。

**Q：打卡时段是多少**
代码内置 `21:00–23:30`（`check_in.py` 的 `qdsj` 字段）。

**Q：`getDormitory` 又改结构了怎么办**
代码已改为按 `prop` 字段名取值，字段缺失有默认值。若学校新增/重命名字段，只需在 `by_prop` 里补映射即可。

## 文件说明

```
├── check_in.py              # 主入口：签到主逻辑 + 返回码映射
├── get_info.py              # 登录链（uaaap→federal→idm）+ token 兑换 + 信息查询
├── verify.py                # 仅验证账号密码（登录链同上，不换 token）
├── des.py                   # 3DES 加密实现（strEnc），对应前端 JS 逻辑
├── requirements.txt         # Python 依赖（requests + ddddocr）
└── .github/workflows/
    └── checkin.yml          # GitHub Actions 签到任务（workflow_dispatch）
```

## 项目来源

签到逻辑源自 [Sorynthia/swu-checkin](https://github.com/Sorynthia/swu-checkin)，由 [@rebornnight](https://github.com/rebornnight) 维护修复。

## 免责声明

1. 本项目仅供**学习交流与技术研究**使用，请勿用于任何违反校规校纪、法律法规的用途。
2. 使用者应自行了解并遵守西南大学及当地关于考勤、签到的相关规定；使用本项目产生的一切后果（包括但不限于学校处分、账号封禁、数据泄露等）**由使用者自行承担**。
3. 本项目涉及自动登录与打卡操作，请合理使用，不建议代替本人真实出勤行为。
4. 作者不对因使用本项目而造成的任何直接或间接损失负责，亦不对第三方修改、二次分发后的版本负责。
5. 作者**不负责本项目的后续维护与使用支持**；本项目按「现状」提供，如因学校系统升级、接口变更等导致失效，请使用者自行处理。
6. 使用本项目即视为同意以上条款；不同意请勿使用。
