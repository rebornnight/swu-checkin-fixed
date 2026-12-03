# swu-checkin-fixed

西南大学**每日查寝自动签到**脚本：自动提交当日宿舍打卡，定时任务跑在 GitHub Actions 上。

> ⚠️ 本项目仅供**学习交流与技术研究**，请勿用于违反校规校纪、法律法规的用途。使用产生的一切后果由使用者自行承担，详见文末 [免责声明](#免责声明)。

---

## 📅 状态变更记录

### 🔴 2026-12-02 · 统一认证失效，临时改用 token

学校统一身份认证（西大 2.0 认证）登录链路故障：

```
of.swu.edu.cn 生成的 redirect_uri 带 :443
        ↓
uaaap.swu.edu.cn 拒绝 → 「未认证授权的服务」
```

表现为 `verify()` 能通过，但拿不到 `fighter-auth-token`，打卡流程走不完。
当时临时改为「扫码获取 token → 用 token 直接打卡」。

### ✅ 2026-12-03 · 登录已恢复，改回账号密码优先

实测学校联邦登录已恢复：

```
✅ check_login_status.py  → 联邦登录已恢复
✅ verify()               → 通过
✅ get_token()            → 成功拿到 token
```

**当前策略：优先账号密码登录，token 仅作备用。**

| 情况 | 脚本行为 |
|---|---|
| 配置了 `SWU_USERNAME` / `SWU_PASSWORD` | **优先用账号密码登录**（不会过期，最可靠）|
| 账号密码登录失败 | 自动回退使用 `SWU_TOKEN`（若已配置）|
| 两者都不可用 | 返回码 `3` / `6`，Actions 变红提醒 |

### ⚠️ 使用须知（重要）

1. **token 有效期很短** —— 实测约 **2 小时**（2026-12-02 19:40 获取 → 当天 21:02 仍可用 → 22:02 已失效）。因此 token 只适合应急，**日常请用账号密码方式**。
2. **请自行检查当天是否打卡成功** —— 建议每天看一眼 GitHub Actions 运行日志（或学校 App 的打卡记录），确认当日出现「签到成功」。**本项目不对打卡结果负责。**
3. token 失效时日志会显示「登录凭证已失效」（返回码 `6`），Actions 会变红提醒，重新扫码获取即可。
4. 学校系统随时可能再次改版导致本项目失效，届时请以学校官方通知为准。

---

## 目录

- [重要变更](#-重要变更2026-12-02)
  - [✅ 2026-12-03 更新：学校登录已恢复](#-2026-12-03-更新学校登录已恢复)
  - [⚠️ 使用须知](#️-使用须知重要)
- [功能特性](#功能特性)
- [最近更新](#最近更新)
- [工作原理](#工作原理)
- [快速开始](#快速开始)
  - [方式一：GitHub Actions 定时打卡（推荐）](#方式一github-actions--cron-joborg-定时打卡推荐)
  - [方式二：本地运行](#方式二本地运行调试--手动打卡)
  - [方式三：扫码获取 token（备用）](#方式三扫码获取-token️-备用方案)
- [Fork 复用时必须修改的地方](#-fork--复用时必须修改的地方)
- [返回码](#返回码)
- [常见问题](#常见问题)
- [文件说明](#文件说明)
- [项目来源](#项目来源)
- [免责声明](#免责声明)

---

## 功能特性

| 能力 | 说明 |
|---|---|
| **账号密码登录** | SWU 统一身份认证联邦登录（`of` → `uaaap` → `idm`），**主方案** |
| **Token 打卡** | 用 `fighter-auth-token` 直接打卡、跳过登录，**备用方案**（仅约 2 小时有效）|
| 自动打卡 | 查询今日任务 → 自动填宿舍定位 → 提交签到 |
| **坐标校验** | 提交前调 `cqlc/verify` 确认坐标在签到范围内，不在则回退默认坐标 |
| 打卡时段 | 21:00–23:30（代码内置 `qdsj = ["21:00", "23:30"]`）|
| 幂等去重 | 今日已签到直接返回，重复触发无副作用 |
| 定时触发 | GitHub Actions + cron-job.org 外部触发（比 Actions 自带 `schedule` 准时）|
| 失败告警 | 返回码 `3` / `4` / `6` 时退出码非 0，Actions 会变红 |
| 接口兼容 | 按 `prop` 字段名取值，学校接口改版不影响 |

## 最近更新

### 2026-12-03 · 学校登录恢复，账号密码改回主方案

- 实测学校联邦登录已恢复（`verify()` / `get_token()` 均正常）
- **脚本改为优先账号密码登录**，`SWU_TOKEN` 仅作登录失败时的回退
- 失败时退出码非 0，避免 Actions「绿色但没打卡」
- 修正 token 有效期结论：实测约 **2 小时**（此前估算有误）

### 2026-12-02 · 统一认证失效，曾临时改为扫码 token

学校统一认证故障期间新增 **token 打卡**能力：

- 支持环境变量 `SWU_TOKEN` / Secret `SWU_TOKEN`
- 有 token 时完全跳过登录，直接查任务、提交打卡
- token 失效时返回码 `6`，提示重新扫码
- 新增辅助工具 `get_token_from_browser.py`（扫码后自动读取 token）
- 提交前增加**坐标校验**：调 `cqlc/verify` 确认坐标落在签到范围内，不在则自动回退到默认坐标

### 2026-11-30 · 修复 `getDormitory` 接口变更引发的崩溃

学校接口返回结构发生变化：

| | `columnList` 结构 |
|---|---|
| **旧版** | 3 项：`[坐标对象(含 latitude/longitude), qsqddd, qdbj]` |
| **新版** | 2 项：`[{prop:"qsqddd", value:"..."}, {prop:"qdbj", value:"300米"}]`，**不再返回经纬度** |

原代码硬编码下标 `dormitory[0]/[1]/[2]`，接口一变就直接 `IndexError: list index out of range`。

**修复方式**：按 `prop` 字段名取值；字段缺失用默认值；坐标缺失时用北碚校区中心点 `29.8200, 106.4280` 兜底。

## 工作原理

### 主方案（账号密码登录，推荐）

```
GitHub Actions 每天定时执行
        ↓
of.swu.edu.cn → 获取 state
  → uaaap.swu.edu.cn（带 federalEnable=true）→ 302 到 idm.swu.edu.cn
  → 提取动态 random 密钥 / goto / SunQueryParamsString
  → 获取验证码（ddddocr OCR）
  → strEnc() 3DES 加密账号密码 → POST 登录
  → 跟随重定向获取 uaaap 签发的 ST
  → exchange-token 换取 fighter-auth-token
        ↓
查今日任务 → 坐标校验（cqlc/verify）→ 提交打卡
```

### 备用方案（token 打卡）

```
钉钉扫码登录 of.swu.edu.cn
        ↓
浏览器 localStorage 得到 access_token（即 fighter-auth-token）
        ↓
配置到 Secret: SWU_TOKEN（约 2 小时有效）
        ↓
脚本跳过登录 → 查今日任务 → 坐标校验 → 提交打卡
```

## 快速开始

> **当前状态**：学校账号密码登录已恢复（2026-12-03 实测），推荐使用 **方式一（GitHub Actions 全自动）**。
> 扫码 token 方式（方式三）**仅作应急备用** —— 它只有约 2 小时有效期。

### 方式一：GitHub Actions + cron-job.org 定时打卡（推荐）

配一次之后全自动，每天 21:05 / 22:05 / 23:05 自动登录并打卡，不需要任何人工操作。

> 为什么不用 GitHub 自带的 `schedule`？实测它的定时触发很不稳定（常延迟数十分钟甚至漏触发）。改用 cron-job.org 准时调用 GitHub API 触发 `workflow_dispatch`。

#### Step 1 · 把仓库推到你的 GitHub

Fork 本仓库，或新建自己的仓库后推送。

#### Step 2 · 配置 Secrets

仓库 → `Settings` → `Secrets and variables` → `Actions` → `New repository secret`：

| 名称 | 值 | 必需 |
|------|-----|------|
| `SWU_USERNAME` | 学号 | ✅ 必填 |
| `SWU_PASSWORD` | 密码 | ✅ 必填 |
| `SWU_TOKEN` | 16 位 token | 可选（备用，见方式三）|

> 脚本**优先用账号密码登录**；只有登录失败时才回退使用 `SWU_TOKEN`（如果配了）。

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

- 整点（21:00）学校服务器并发高，容易打卡失败，错开几分钟成功率更高
- 多次触发不怕重复：脚本幂等（返回码 `2` = 今日已签到，自动跳过）

如果时区设成 UTC，需要换算：北京时间 21:05 / 22:05 / 23:05 = UTC 13:05 / 14:05 / 15:05。

#### Step 5 · 验证

推荐在 **GitHub Actions 页面**验证：

- 打开仓库的 `Actions` 标签 → 查看最新运行日志
- 或命令行：`gh run list -R 你的用户名/swu-checkin-fixed -L 5`

成功时日志显示：

```
已从环境变量读取账号密码。
[坐标校验] (29.820000, 106.428000) ✅ 在范围内 当前在签到范围内
签到成功。
```

> **关于 cron-job.org 的「测试运行」按钮**
>
> GitHub 的 `dispatches` 接口按规范返回 **204 No Content（空响应体）**，cron-job.org 的测试运行功能读不到内容，可能提示「无法验证您的测试运行请求」。**这不影响实际定时触发**——只要 Actions 里有新运行记录，就说明触发成功。
>
> 另外，GitHub 对**未认证**请求按 IP 限流 60 次/小时（带 token 是 5000 次/小时），用浏览器直接打开 API 地址会很快耗尽额度并返回 403，属正常现象。

### 方式二：本地运行（调试 / 手动打卡）

#### 环境要求

- Python 3.8+（CI 使用 3.11）
- 依赖见 [`requirements.txt`](requirements.txt)：`requests` + `ddddocr`

#### 安装依赖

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

#### 设置环境变量

```powershell
$env:SWU_USERNAME = "你的学号"
$env:SWU_PASSWORD = "你的密码"
```

```bash
export SWU_USERNAME="你的学号"
export SWU_PASSWORD="你的密码"
```

#### 运行

```bash
python check_in.py
```

返回码含义见[返回码](#返回码)。

#### 只验证账号密码（不打卡）

```bash
python -c "from verify import verify; print(verify('学号', '密码'))"
```

`verify()` 只走到 idm 登录成功为止（不换 token、不打卡）：成功返回响应对象，失败返回 `None`。

> 注意：**`verify()` 通过 ≠ 能打卡**。统一认证可能正常，但换取 token 的环节故障（2026-12 初就是这个情况）。

#### 检查学校登录是否恢复

```bash
python check_login_status.py
```

- 退出码 `0` = 联邦登录正常
- 退出码 `1` = 学校侧异常

### 方式三：扫码获取 token（⚠️ 备用方案）

> ⚠️ **仅当学校统一认证再次故障、账号密码登录不可用时才用这个。**
>
> 实测 token 有效期**只有约 2 小时**（2026-12-02 19:40 获取 → 21:02 仍可用 → 22:02 已失效），
> 每天都要重新扫码，**不适合作为日常方案**。

#### 1. 获取 token

**Windows：双击 `get_token.bat`**（会弹出独立 Chrome，扫码后自动读取）

**其它方式：手动复制**

1. 浏览器打开 https://of.swu.edu.cn，点「登录」→ 钉钉扫码
2. 按 `F12` → `Application`（应用）→ `Local Storage` → `https://of.swu.edu.cn`
3. 找 key **`access_token`**，复制它的值（16 位字符）

#### 2. 本地使用

```powershell
$env:SWU_TOKEN = "你复制的token"
python check_in.py
```

> 只配 `SWU_TOKEN` 时脚本会跳过登录直接打卡；如果同时配了账号密码，会优先用账号密码。

#### 3. 配成 Secret（应急）

```bash
gh secret set SWU_TOKEN -R 你的用户名/swu-checkin-fixed -b "你的token"
```

或网页：`Settings → Secrets and variables → Actions → New repository secret`，名称填 `SWU_TOKEN`。

> token 失效后日志会显示「登录凭证已失效」，重新扫码获取并更新 Secret 即可。

## 📌 Fork / 复用时必须修改的地方

| 位置 | 改成什么 |
|---|---|
| cron-job.org 任务里的 URL | `https://api.github.com/repos/你的用户名/swu-checkin-fixed/...` |
| GitHub Secrets | `SWU_TOKEN`（推荐）<br>或 `SWU_USERNAME` / `SWU_PASSWORD` |
| 命令行里的 `-R` 参数 | `你的用户名/swu-checkin-fixed` |
| 本地辅助脚本 `get_token.bat` / `run_checkin.bat` | 里面的 **Python 路径** |

> 本文档示例里出现的 `rebornnight` 是作者账号，**复用时请换成你自己的 GitHub 用户名**。

## 返回码

| 代码 | 含义 |
|------|------|
| `0` | 今日暂无签到任务 |
| `1` | 签到成功 |
| `2` | 今日已签到，无需重复 |
| `3` | 账号或密码验证失败 |
| `4` | 连接错误或请求超时 |
| `5` | 请假中，请检查是否有打卡任务 |
| `6` | 登录凭证（token）已失效，请重新扫码获取 |

> 对应 `check_in()` 的返回值；直接运行 `python check_in.py` 会打印对应文案。

## 常见问题

**Q：日志显示「今日暂无签到任务」**
还没到打卡时段（21:00–23:30），学校尚未生成当日任务。到点后再跑即可。

**Q：返回码 6 / 「登录凭证已失效」**
只有配置了 `SWU_TOKEN` 才会出现。token 实测约 **2 小时**就过期，重新扫码获取新 token 并更新 Secret 即可。
**日常不需要理会** —— 只要配了账号密码，脚本会优先用账号密码，不会走到 token。

**Q：账号密码明明是对的，为什么打卡失败？**
先跑 `python check_login_status.py`：
- 退出码 `0` → 登录正常，问题可能出在坐标或任务状态，看日志里的 `[坐标校验]` 行
- 退出码 `1` → 学校侧又改了，可临时用 token 方式应急

**Q：为什么不能全自动（不用扫码）？**
**现在已经是全自动了** —— 账号密码方式不需要扫码。扫码只是 2026-12-02 登录故障期间的临时方案。

**Q：返回码 4（连接错误 / 超时）**
本地先确认能访问 `of.swu.edu.cn` 且未开代理；GitHub Actions 场景多为美国 Runner 连不上校园网。

**Q：Actions 显示成功，但其实今天没打卡？**
- 若日志是「今日已签到，无需重复操作」→ 正常（返回码 `2`）
- 若日志是「登录凭证已失效」→ 说明旧版本脚本没有正确退出，现已修复（返回码 `6` 会让 Actions 变红）

**Q：cron-job.org 点「测试运行」报「无法验证」**
见 [Step 5](#step-5--验证) 的说明：GitHub 返回 204 空响应导致，**不影响定时触发**，以 Actions 运行记录为准。

**Q：定时任务没触发**
检查 cron-job.org 的时区与频率；确认 PAT 未过期、具备 `Actions: Read and write` 权限。

**Q：`getDormitory` 又改结构了怎么办**
代码已改为按 `prop` 字段名取值，字段缺失有默认值。若学校新增/重命名字段，只需在 `by_prop` 里补映射即可。

**Q：坐标校验提示「不在范围内」怎么办**
说明默认坐标不适用。可把 `check_in.py` 里的 `DEFAULT_LAT` / `DEFAULT_LNG` 改成你宿舍附近的坐标（可在宿舍信息接口的 `qsqddd` 地址基础上微调）。

## 文件说明

```
├── check_in.py                 # 主入口：签到主逻辑 + 坐标校验 + 返回码映射
├── get_info.py                 # 登录链（uaaap→federal→idm）+ token 兑换 + 信息查询
├── verify.py                   # 仅验证账号密码（登录链同上，不换 token）
├── des.py                      # 3DES 加密实现（strEnc），对应前端 JS 逻辑
├── get_token_from_browser.py   # 扫码后自动读取 token（CDP 接管浏览器）— 备用
├── check_login_status.py       # 检测学校登录是否恢复
├── get_token.bat               # Windows：双击 → 扫码取 token → 自动打卡（备用）
├── run_checkin.bat             # Windows：双击 → 用已有 token 打卡（备用）
├── requirements.txt            # Python 依赖（requests + ddddocr）
└── .github/workflows/
    └── checkin.yml             # GitHub Actions 签到任务（workflow_dispatch）
```

> Windows 用户只需要两个 `.bat`：首次双击 `get_token.bat` 扫码，之后每天双击 `run_checkin.bat`。

## 项目来源

签到逻辑源自 [Sorynthia/swu-checkin](https://github.com/Sorynthia/swu-checkin)，由 [@rebornnight](https://github.com/rebornnight) 维护修复。

## 免责声明

1. 本项目仅供**学习交流与技术研究**使用，请勿用于任何违反校规校纪、法律法规的用途。
2. 使用者应自行了解并遵守西南大学及当地关于考勤、签到的相关规定；使用本项目产生的一切后果（包括但不限于学校处分、账号封禁、数据泄露等）**由使用者自行承担**。
3. 本项目涉及自动登录与打卡操作，请合理使用，不建议代替本人真实出勤行为。
4. 作者不对因使用本项目而造成的任何直接或间接损失负责，亦不对第三方修改、二次分发后的版本负责。
5. 作者**不负责本项目的后续维护与使用支持**；本项目按「现状」提供，如因学校系统升级、接口变更等导致失效，请使用者自行处理。
6. **token 有效期由学校服务器控制，本项目无法预知，也不对 token 的失效时间作任何保证。** 使用者应自行确认每日是否打卡成功（建议每天查看 Actions 运行日志或学校 App 的打卡记录）；因 token 过期、学校改版等原因导致的打卡失败，作者不承担任何责任。
7. 使用本项目即视为同意以上条款；不同意请勿使用。
