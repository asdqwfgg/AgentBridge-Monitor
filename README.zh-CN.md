# AgentBridge Monitor

**本地优先、只读的 Coding Agent 协作观察器。**

在一个独立的 Windows 桌面窗口里，看见监督 Agent 到底下发了什么指令、执行 Agent
实际做了什么、调用了哪些工具、返回了什么、如何被验收，以及逐请求的 Token 用量与
API 估算费用。

它不是 Agent 控制器，不是任务调度器，也不是科研数据大屏：不创建任务、不审核、
不执行 Shell、不写入任何 Agent 数据库。

[English](README.md) · [简体中文](README.zh-CN.md)

![指令与执行](docs/screenshots/main-instruction.png)

| 工具调用与返回合并 | 验收与修订链 |
|---|---|
| ![工具调用](docs/screenshots/tool-call.png) | ![验收](docs/screenshots/review.png) |
| **本地搜索** | **数据源与隐私设置** |
| ![搜索](docs/screenshots/search.png) | ![设置](docs/screenshots/settings.png) |

所有截图均使用内置合成演示数据。

## 为什么需要它

Coding Agent 正在变成"一个模型监督、另一个模型执行"的协作形态（例如 Codex 委派
DeepSeek 执行）。现有界面只展示碎片：监督方看到 task_id，执行方看到 prompt，真正的
指令、工具调用、验收结论和费用散落在不同日志里。AgentBridge Monitor 用本地记录重建
这条协作链，并为每一条关联标注真实来源。

与普通会话查看器不同，它可以：

* 展示真正下发给执行方的**实际指令**，而不是自动生成的任务标题；
* 按 callId 把工具调用与返回结果合并成一个节点；
* 把同一任务的**多次 Revision** 连续呈现；
* 在对应执行轮次旁展示监督方的**真实验收结论**；
* 按执行轮次与任务归因**请求级用量与估算费用**；
* 把任务关联到真实操作系统进程与本地计算作业；
* 在**没有** AgentBridge 时，也能浏览 Codex 或 DSH 会话。

## 它不是什么

* 不提供任务创建、取消、自动审核、Shell 执行或 goal.md 修改；
* 不做遥测、云同步，不上传任何会话；
* 不要求 API Key：本地会话直接读取；
* 不编造数据：缺失字段、未关联、未定价模型都显示为未知。

## 三种运行模式

| 模式 | 前置条件 | 能看到什么 |
|---|---|---|
| **协作模式** | 兼容的 AgentBridge 运行时数据库 | 任务、Revision、Codex↔DeepSeek 关联、审核、进程关系 |
| **独立模式** | 仅 `CODEX_HOME` / `DSH_HOME` 会话 | Codex / DSH 会话、执行过程、本地可得的用量 |
| **演示模式** | 未安装任何 Agent | 内置**合成**示例数据，明确标注 |

数据源状态始终明确：已连接、未配置、路径不存在、格式不支持、读取失败、空目录、
正在索引。未知状态不会显示成 0。

## 安装

从 [Releases](https://github.com/asdqwfgg/AgentBridge-Monitor/releases) 下载：

* `AgentBridge-Monitor_*_x64-setup.exe` — Windows 10/11 x64 安装器（当前用户安装，无需管理员权限）；
* `AgentBridge-Monitor_*_x64-portable.zip` — 解压即用。

安装器会检测 WebView2 运行时并在缺失时提示安装。Python 数据层已打包，**目标机器不需要
安装 Python、Node.js、Rust 或 Anaconda**。

安装包**未做代码签名**，Windows SmartScreen 可能提示未知发布者；请核对 Release 中的
校验值。

## 首次启动

1. 选择语言；
2. 应用扫描常规位置并显示发现结果：
   `CODEX_HOME` / `%USERPROFILE%\.codex`、`DSH_HOME` / `%USERPROFILE%\.dsh`，
   以及 `%LOCALAPPDATA%\AgentBridge`、`%USERPROFILE%\AgentBridge`；
3. 可在 **设置 → 数据源** 手动指定路径；
4. 没有任何数据源时，可以加载演示数据先体验界面。

配置保存在 `%APPDATA%\AgentBridgeMonitor\config.json`，安装目录与用户配置分离，只写入
本应用自己的配置。

## 支持的数据格式

* **DSH**（0.2.x）：`sessions/<project>/<session>/session.v4.jsonl.zstd`
  （多帧 zstd JSONL，包含逐请求 usage、工具调用与结果）；
* **Codex**（v26+）：`thread_history_1.sqlite` 分页历史（`thread_turns`、
  `thread_items`）加 `state_5.sqlite` 线程元数据；监督者的派单与验收调用从
  `mcpToolCall` 的参数中读取。旧版 `sessions/YYYY/MM/DD/rollout-*.jsonl` 仍受支持。
* **AgentBridge（可选）**：`runtime/bridge.sqlite3` 以 `mode=ro` 只读打开，
  以及其实时 NDJSON 执行日志；
* **本地计算（可选）**：用户配置的输出目录，包含 `seed_*/training.json` 与
  checkpoint 元数据；永不加载张量文件。

数据格式按内容识别，不依赖固定盘符或用户名。

## AgentBridge 兼容条件

协作模式要求参考实现的 AgentBridge 任务表结构：`tasks` 表包含 `task_id`、
`revision`、`session_id`、`review_*`、`log_paths`、`process_id`、
`process_start_time`，以及名为 `<task>.<aN.M>.jsonl` 的 NDJSON 执行日志。
若数据库不包含该结构，会显示**格式不支持**并保持独立模式。

AgentBridge 调度器本身**不属于**本仓库，也不在此公开。协作模式完全可选，独立模式
不需要 AgentBridge。

## 隐私与安全

* 仅本地：数据服务只绑定 `127.0.0.1`，要求每次启动生成的随机令牌，校验 `Host` 与
  `Origin`，只暴露固定只读路由；
* 唯一的写入端点只保存本应用自己的设置；
* 生产 SQLite 以只读方式打开；不修改任何会话、任务库或科研文件；
* 不读取 API Key、浏览器 Token 或凭据；只有本地已配置的余额控件缓存了余额时才显示；
* 导出默认脱敏；Markdown 与工具输出一律按文本渲染，不执行 HTML；
* 无遥测、运行期无外网请求；唯一的可选网络功能是用户主动触发的 GitHub Release 检查。

详见 [PRIVACY.md](docs/PRIVACY.md) 与 [SECURITY.md](SECURITY.md)。

## 从源码构建

开发前提：Node.js 20+、Rust stable（MSVC）、Python 3.11+、WebView2。

```powershell
# 1. Python 数据层 sidecar
cd backend
pip install pyinstaller zstandard
./build_backend.ps1            # -> dist-backend/agentbridge-backend.exe

# 2. 复制 onedir sidecar 到 Tauri 资源目录
New-Item -ItemType Directory -Force ../src-tauri/binaries/agentbridge-backend | Out-Null
copy ../dist-backend/agentbridge-backend/* ../src-tauri/binaries/agentbridge-backend/ -Recurse

# 3. 桌面程序
cd ..
npm install
npm run tauri build            # NSIS 安装器 + 发行 exe
```

开发模式（不打包 Python）见 [docs/BUILD.md](docs/BUILD.md)。

## 快捷键

| 快捷键 | 动作 |
|---|---|
| `Ctrl+K` | 全局搜索 |
| `Ctrl+F` | 当前任务内搜索 |
| `Esc` | 关闭弹窗/详情 |
| 右键任务 | 固定/取消固定 |

只注册应用内快捷键，不注册系统级全局热键。

## 常见问题

**需要联网吗？** 不需要，全部本地读取。

**需要 API Key 吗？** 不需要。

**为什么费用显示"未知"？** 模型不在已核验费率表内、会话早于本地日志、或缺少账户余额
来源。未知不会显示成 0。

**为什么旧任务显示"Codex 会话未命中"？** 指令来自任务记录（objective / 修订历史），
但原始 Codex rollout 可能已被清理——或者那个 Codex 回合仍在进行中，因为 Codex 在回合
结束时才持久化条目。来源说明会明确标注。

**能控制我的 Agent 吗？** 不能，对任何 Agent 都没有写入路径。

## 许可证

MIT，见 [LICENSE](LICENSE)。第三方组件与设计参考见
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。公开截图仅使用合成演示数据。
