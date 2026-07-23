# Wwise MCP Server

一个基于 **[FastMCP](https://github.com/jlowin/fastmcp)** 构建的 MCP（Model Context Protocol）服务器，
把 **Wwise Authoring API（WAAPI）** 封装成工具，让 Cursor / Claude / VS Code 等支持 MCP 的 AI 客户端
可以直接查询与操作正在运行的 Wwise 工程。

本项目在开源版 **WwiseMCP** 的基础上重做并**大幅扩展了 API 覆盖面**（约 120 个 WAAPI 操作），
同时融合了 `Wwise-MCP-1.0` 的健壮连接层与运行时能力。

---

## 这个工具适合用来做什么？

> **定位：它更像是"给 Agent 用的 WAAPI 副驾"，而不是替代人工操作 Wwise 的快捷方式。**

需要坦白的一点：对于**熟练的音频设计师/程序**，同样一套操作，直接在 Wwise 里手动点、或自己写 WAAPI 脚本，往往比让 AI 一个个调用工具**更快**。逐个 MCP 调用做大批量、精细的确定性操作并不划算（Token消耗）。

它真正的价值在于**辅助 Agent 开发和调试 WAAPI 脚本**，典型场景：

- **了解工程现状**：让 Agent 快速摸清层级结构、对象属性、Bank 组成、Profiler 运行数据，
而不用你手动截图/复述。
- **澄清模糊需求**：需求不明确时，Agent 可以"边查边试"——先查询、试着改一两个对象、看结果，
再和你确认，把模糊描述落成可执行方案。
- **运行测试与验证**：写完脚本后，用 `post_event`、Capture Log、Profiler 数据等即时验证效果，
形成"改脚本 → 跑 → 看结果 → 再改"的闭环沙盒。
- **生成/迭代 WAAPI 脚本**：Agent 先用这些工具探明可行做法，再把稳定流程沉淀成独立的批处理脚本。



## 能帮你做什么

一句话：**让 Agent 替你在 Wwise 里"看"和"动手"**——

- **替你完成 Wwise 操作**：改属性、建对象、导音频、加随机化、生成 SoundBank、试听事件……你用大白话说，Agent 去点。
- **让 Agent 读到 Wwise 的实时信息**：层级结构、对象属性、总线/Event 组成、Profiler 与 Capture Log 数据，Agent 能直接读到，不用你截图或复述。
- **把模糊需求变成结果（搭配 Wwise-WAAPI-Skill）**：本 MCP 负责"读工程现状 / 执行操作 / 试听验证"；
而**编写 WAAPI 脚本所需的参数架构**由随附的 **Wwise-WAAPI-Skill** 提供（它教 Agent 各接口的参数结构）。
二者分工配合——Skill 让 Agent"会写"，MCP 让 Agent"能看、能跑、能验证"——才能把复杂/批量需求稳定落地。
单用本 MCP 也能完成日常查询与操作，但涉及成规模的脚本化改动时，建议同时启用该 Skill。

你**不用关心下面的工具名、参数、JSON**——直接用自然语言对接了本 MCP 的 Agent 说话即可。下面是一些例子：

- **了解工程现状**
  - "先 ping 一下 Wwise，然后把 Actor-Mixer Hierarchy 下所有 Sound 的名字、路径和音量列出来。"
  - "这个工程一共有多少个 Event？挑 10 个给我看看它们各自触发的动作。"
  - "帮我看看 `Master Audio Bus` 底下的总线结构。"
- **落地模糊需求（边查边改）**
  - "脚步声整体有点吵，帮我把 Footsteps 容器下所有 Sound 的音量降 3 dB，改之前先开一个撤销分组，改完把改了哪些列给我。"
  - "给 `Explosion` 这个 Sound 加一个随机音高，范围 ±200 cents。"
  - "把 `sfx/ui/` 目录下这几个 wav 导入到 UI 的 Default Work Unit 里，各建一个 Sound SFX。"
- **运行时试听 / 验证效果**
  - "注册一个游戏对象，投 `Play_Engine` 事件，同时用 2 秒把 RPM 从 800 渐变到 6000，听听交叉淡入对不对。"
  - "开始 Profiler 捕获，帮我播放 `Play_Footstep` 3 秒，把这段时间的 Capture Log 里所有报错/告警抓出来。"
  - "让 `emitter_1` 这个音源在 4 秒内从我左边飞到右边，做个 fly-by 测试。"
- **SoundBank / 收尾**
  - "重新生成 `Main` 和 `Voice` 两个 SoundBank，写到磁盘，并顺便重建 Init Bank。"
  - "保存工程。"

> 提示：涉及批量修改时，可以让 Agent 先"开撤销分组、改、结束分组"，出问题在 Wwise 里一步 `Ctrl+Z` 即可回退。
>
> 后面的「工具总览」「用法与示例」是给需要了解细节的开发者 / Agent 看的**参考资料**，日常使用可以跳过。



## 特点

- **API 覆盖广**：约 120 个 WAAPI 操作，覆盖对象增删改查、音频导入、SoundBank、Profiler、
声音引擎运行时、Authoring UI、撤销等。
- **工具门面化（约 120 → 16）**：把同类操作按领域合并为少量"门面工具"（用 `action` 参数分发），
显著降低工具数量，提升 AI 的工具选择准确率、减少上下文占用。**每个操作的完整说明都逐字保留**，
底层调用行为不变；需要时可用 `WWISE_MCP_FLAT_TOOLS=1` 一键回退到原来的扁平布局。
- **健壮连接层**（`wwise_session.py`）：线程安全的定时优先级队列调度器，支持自动重连、背压保护、
可配置超时，以及**定时 / fire-and-forget** 调用。
- **运行时演出能力**：非阻塞地编排延迟事件、RTPC 渐变、移动音源（见 `wwise_runtime`）。
- **内置参考资源与提示（MCP resources / prompts）**：随服务器附带 WAQL 语法、对象节点类型、
属性/引用表等 JSON 资源，并提供引导性 prompt，帮助 Agent 少走弯路。
- **分层异常 + 文件日志**：滚动日志 `WwiseMCP.log`（2MB × 5），排障方便。



## 环境要求

- **Wwise**：**2024 版本及以上**，已开启 WAAPI（`User Preferences > Enable Wwise Authoring API`），默认端口 8080 / 8095。
- **操作系统**：Windows（打包的 exe 为 Windows 版）。
- 仅"从源码运行/自行打包"时才需要：Python ≥ 3.10（推荐 3.12）与 [uv](https://github.com/astral-sh/uv)。

---



## 安装：在各客户端中接入

分发形态是**单个可执行文件** `WwiseMCP.exe`（自带运行环境，无需装 Python / uv）。 把它放到任意固定位置即可，可以**放在任何磁盘位置**，例如 `C:\Tools\WwiseMCP\WwiseMCP.exe`。

> 服务器会在 **exe 所在目录**写出日志 `WwiseMCP.log`，所以建议放一个有写权限的目录。

通用配置只需要 `command` 指向 exe（可选用 `env` 设置环境变量）。下面按客户端给出写法。

### Cursor

编辑 `%USERPROFILE%\.cursor\mcp.json`（全局）或项目根目录的 `.cursor\mcp.json`：

```json
{
  "mcpServers": {
    "wwise": {
      "command": "C:/Tools/WwiseMCP/WwiseMCP.exe",
      "env": { "WWISE_WAAPI_TIMEOUT": "60.0" }
    }
  }
}
```

**在 Cursor 设置里添加 / 确认（图形界面）**

1. 打开 **Cursor Settings**（快捷键 `Ctrl+Shift+J`）→ 左侧 **Tools & Integrations**（旧版本叫 **MCP**）。
2. 在 **MCP Tools** 区域点 **New MCP Server / Add**，会直接打开上面的 `mcp.json`；把上面的配置粘进去、改好 exe 路径后保存。
  （也可以手动编辑 `%USERPROFILE%\.cursor\mcp.json` 后回到此页。）
3. 保存后回到该页，应能看到名为 `wwise` 的服务器条目：
  - 左侧开关处于**开启**状态；
  - 状态圆点为**绿色**，并显示可用工具数量（门面模式下约 16 个）。
  - 若是灰色/红色或没出现：点该条目的**刷新**图标，或把开关关掉再打开；仍不行时确认 exe 路径正确、且 Wwise 已在运行。
4. 想临时停用本服务器，把该条目的开关关掉即可（无需删配置）。

**首次连接自检**

确保 **Wwise 已打开对应工程、且已启用 WAAPI** 后，在 Cursor 对话里说一句：

> 帮我 ping 一下 Wwise，确认 MCP 连上了。

Agent 会调用 `ping_waapi`；返回成功即表示连接就绪，之后就能用「能帮你做什么」里的那些自然语言指令了。

### Claude Desktop（桌面 App，用 JSON 配置）

桌面版没有 `claude mcp add` 命令，走配置文件：

1. 打开 Claude Desktop → **Settings → Developer → Edit Config**（或直接编辑 `%APPDATA%\Claude\claude_desktop_config.json`）。
2. 填入与 Cursor 相同的内容（同样是 `mcpServers` 根键）：

```json
{
  "mcpServers": {
    "wwise": {
      "command": "C:/Tools/WwiseMCP/WwiseMCP.exe",
      "env": { "WWISE_WAAPI_TIMEOUT": "60.0" }
    }
  }
}
```

3. **完全退出并重启** Claude Desktop。连上后，输入框旁的工具图标里能看到 `wwise` 的工具。

### Claude Code（命令行 CLI，用 `claude mcp add`）

> 你想到的 `claude mcp add` 是**这个**——Claude 的命令行工具，不是桌面 App。

在终端里一条命令即可添加（选项都要放在服务器名 **之前**，`--` 之后才是要运行的程序）：

```powershell
claude mcp add --env WWISE_WAAPI_TIMEOUT=60.0 --scope user wwise -- C:/Tools/WwiseMCP/WwiseMCP.exe
```

- `--scope user`：对你所有项目可用；改成 `project` 会写进项目根的 `.mcp.json` 与团队共享，`local`（默认）仅当前项目。
- `--env KEY=value`：可重复；本项目是原生 exe、无需额外参数，所以 `--` 后只写 exe 路径即可（npx 类才需要 `cmd /c` 包裹）。

常用管理命令：`claude mcp list`（列出）、`claude mcp get wwise`（查看详情）、`claude mcp remove wwise`（删除）；
会话中输入 `/mcp` 可查看连接状态。也可以用 `claude mcp add-from-claude-desktop` 从桌面版导入已配置的服务器。

### VS Code（GitHub Copilot）—— ⚠️ 兼容性较差

VS Code 的配置格式与其它客户端**不同**：根键是 `servers`（不是 `mcpServers`），且每个 server
**必须显式写** `"type": "stdio"`。放在工作区 `.vscode/mcp.json` 或用户配置里：

```json
{
  "servers": {
    "wwise": {
      "type": "stdio",
      "command": "C:/Tools/WwiseMCP/WwiseMCP.exe",
      "env": { "WWISE_WAAPI_TIMEOUT": "60.0" }
    }
  }
}
```

> **注意（VS Code 已知问题）**：VS Code 对本地 stdio MCP 的进程管理不够稳，长时间使用后
> **可能在后台残留 / 反复拉起多个相同的** `WwiseMCP.exe` **进程**，导致抢占 WAAPI 连接、MCP 响应变慢。
> 如遇变慢：在任务管理器里结束多余的 `WwiseMCP.exe`，或重载窗口 / 重启 VS Code 让其重新拉起单一进程。
> 若对稳定性有要求，优先推荐 Cursor / Claude Desktop。



## 可配置环境变量


| 变量                     | 默认值                              | 说明                                                                      |
| ---------------------- | -------------------------------- | ----------------------------------------------------------------------- |
| `WWISE_WAAPI_URL`      | 库默认（`ws://127.0.0.1:8080/waapi`） | WAAPI WebSocket 地址                                                      |
| `WWISE_WAAPI_TIMEOUT`  | `60.0`                           | 单次 WAAPI 调用等待回复的超时（秒）。慢操作（生成 SoundBank 等）不宜过小                           |
| `WWISE_MCP_FLAT_TOOLS` | 未设置（=门面模式）                       | 设为 `1`/`true`/`yes`/`on` 时**回退到约 120 个独立工具**的扁平布局；不设或为空则使用合并后的 16 个门面工具 |


---



## 工具总览

服务器共暴露 **16 个工具**：6 个高频核心操作保留为**独立工具**，其余按领域合并为 10 个**门面工具**。

**门面工具的调用方式**：`action` 传操作名，`params` 传该操作的参数字典（无参操作可省略 `params`）。
例如：`wwise_undo` 传 `action="end_undo_group"`、`params={"display_name": "My edits"}`。
每个门面工具的说明里都逐字列出了它的所有 `action` 及原始参数文档。

### 核心独立工具（6 个）


| Tool                  | WAAPI                              | 说明                  |
| --------------------- | ---------------------------------- | ------------------- |
| `get_objects`         | `ak.wwise.core.object.get`         | 用 WAQL 查询对象         |
| `create_object`       | `ak.wwise.core.object.create`      | 在指定父级下创建对象          |
| `set_objects`         | `ak.wwise.core.object.set`         | 批量设置对象的属性/引用/列表/子对象 |
| `import_audio_files`  | `ak.wwise.core.audio.import`       | 导入音频文件并创建对象         |
| `generate_soundbanks` | `ak.wwise.core.soundbank.generate` | 生成 SoundBank        |
| `post_event`          | `ak.soundengine.postEvent`         | 向声音引擎投递 Event       |




### `wwise_object` — 对象操作（除查询/创建/批量设置外）


| action                                    | WAAPI                                               | 说明                |
| ----------------------------------------- | --------------------------------------------------- | ----------------- |
| `delete_object`                           | `ak.wwise.core.object.delete`                       | 删除对象              |
| `copy_object`                             | `ak.wwise.core.object.copy`                         | 复制对象到新父级          |
| `move_object`                             | `ak.wwise.core.object.move`                         | 移动对象到新父级          |
| `diff_objects`                            | `ak.wwise.core.object.diff`                         | 对比两个对象的属性/列表差异    |
| `get_object_attenuation_curve`            | `ak.wwise.core.object.getAttenuationCurve`          | 读取衰减曲线            |
| `set_object_attenuation_curve`            | `ak.wwise.core.object.setAttenuationCurve`          | 设置衰减曲线            |
| `get_all_object_types`                    | `ak.wwise.core.object.getTypes`                     | 列出所有对象类型          |
| `get_object_property_info`                | `ak.wwise.core.object.getPropertyInfo`              | 查询某属性的元信息         |
| `get_object_property_and_reference_names` | `ak.wwise.core.object.getPropertyAndReferenceNames` | 列出某类型的属性/引用/列表名   |
| `is_object_linked`                        | `ak.wwise.core.object.isLinked`                     | 属性/引用是否绑定到指定平台    |
| `set_object_property`                     | `ak.wwise.core.object.setProperty`                  | 设置单个属性            |
| `set_object_reference`                    | `ak.wwise.core.object.setReference`                 | 设置单个引用            |
| `set_object_state_groups`                 | `ak.wwise.core.object.setStateGroups`               | 设置对象的 State Group |
| `set_object_stateProperties`              | `ak.wwise.core.object.setStateProperties`           | 设置 States 页的属性列   |
| `set_object_randomizer`                   | `ak.wwise.core.object.setRandomizer`                | 设置属性的随机化器         |




### `wwise_soundengine` — 声音引擎运行时（`ak.soundengine.*`）


| action                                 | WAAPI                              | 说明                      |
| -------------------------------------- | ---------------------------------- | ----------------------- |
| `execute_action_on_event`              | `executeActionOnEvent`             | 对 Event 引用的节点执行动作       |
| `get_state`                            | `getState`                         | 读取 State Group 当前 State |
| `get_switch`                           | `getSwitch`                        | 读取某游戏对象的 Switch         |
| `set_state`                            | `setState`                         | 设置 State                |
| `set_switch`                           | `setSwitch`                        | 设置 Switch               |
| `post_trigger`                         | `postTrigger`                      | 投递 Trigger              |
| `post_msg_monitor`                     | `postMsgMonitor`                   | 在 Capture Log 显示消息      |
| `load_bank`                            | `loadBank`                         | 加载 SoundBank            |
| `unload_bank`                          | `unloadBank`                       | 卸载 SoundBank            |
| `register_game_obj`                    | `registerGameObj`                  | 注册游戏对象                  |
| `unregister_game_obj`                  | `unregisterGameObj`                | 注销游戏对象                  |
| `set_rtpc_value`                       | `setRTPCValue`                     | 设置 RTPC 值               |
| `reset_rtpc_value`                     | `resetRTPCValue`                   | 重置 RTPC 为默认值            |
| `seek_on_event`                        | `seekOnEvent`                      | 在 Event 播放中 seek        |
| `set_default_listeners`                | `setDefaultListeners`              | 设置默认监听器                 |
| `set_listeners`                        | `setListeners`                     | 设置某对象的监听器               |
| `set_listener_spatialization`          | `setListenerSpatialization`        | 设置监听器空间化参数              |
| `set_position`                         | `setPosition`                      | 设置游戏对象 3D 位置            |
| `set_multiple_positions`               | `setMultiplePositions`             | 设置多重位置                  |
| `set_object_obstruction_and_occlusion` | `setObjectObstructionAndOcclusion` | 设置遮挡/阻挡                 |
| `set_scaling_factor`                   | `setScalingFactor`                 | 设置衰减缩放系数                |
| `set_game_object_aux_send_values`      | `setGameObjectAuxSendValues`       | 设置 Aux Send             |
| `set_game_object_output_bus_volume`    | `setGameObjectOutputBusVolume`     | 设置输出总线音量                |
| `stop_all`                             | `stopAll`                          | 停止（某游戏对象的）全部播放          |
| `stop_playing_id`                      | `stopPlayingID`                    | 按 playing ID 停止播放       |




### `wwise_ui` — Authoring UI（`ak.wwise.ui.*`）


| action                         | WAAPI                            | 说明              |
| ------------------------------ | -------------------------------- | --------------- |
| `execute_ui_command`           | `ui.commands.execute`            | 执行 Authoring 命令 |
| `get_ui_commands`              | `ui.commands.getCommands`        | 列出可用命令 ID       |
| `register_ui_commands`         | `ui.commands.register`           | 注册 add-on 命令    |
| `unregister_ui_commands`       | `ui.commands.unregister`         | 注销命令            |
| `get_selected_objects`         | `ui.getSelectedObjects`          | 获取当前选中对象        |
| `open_project`                 | `ui.project.open`                | 打开工程            |
| `close_project`                | `ui.project.close`               | 关闭工程（默认方式）      |
| `create_project`               | `ui.project.create`              | 新建工程            |
| `get_layout`                   | `ui.layout.getLayout`            | 序列化某布局为 JSON    |
| `get_layout_names`             | `ui.layout.getLayoutNames`       | 列出工厂布局名         |
| `get_current_layout_name`      | `ui.layout.getCurrentLayoutName` | 当前布局名           |
| `get_layout_view_types`        | `ui.layout.getViewTypes`         | 列出所有视图类型        |
| `get_or_create_layout_view`    | `ui.layout.getOrCreateView`      | 获取/创建视图         |
| `get_layout_view_instances`    | `ui.layout.getViewInstances`     | 列出布局内视图实例       |
| `set_layout`                   | `ui.layout.setLayout`            | 注册/保存布局         |
| `switch_layout`                | `ui.layout.switchLayout`         | 切换布局            |
| `move_layout_splitter`         | `ui.layout.moveSplitter`         | 移动分割条           |
| `remove_layout`                | `ui.layout.removeLayout`         | 删除临时布局          |
| `dock_layout_view`             | `ui.layout.dockView`             | 停靠视图            |
| `undock_layout_view`           | `ui.layout.undockView`           | 浮动视图            |
| `get_layout_element_rectangle` | `ui.layout.getElementRectangle`  | 获取元素屏幕矩形        |
| `capture_screen`               | `ui.captureScreen`               | 截取 UI 画面        |




### `wwise_profiler` — Profiler 请求/响应数据（`ak.wwise.core.profiler.*`）


| action                    | WAAPI                   | 说明                 |
| ------------------------- | ----------------------- | ------------------ |
| `start_profiler_capture`  | `startCapture`          | 开始 capture         |
| `stop_profiler_capture`   | `stopCapture`           | 停止 capture         |
| `save_capture`            | `saveCapture`           | 保存 `.prof`         |
| `enable_profiler_data`    | `enableProfilerData`    | 选择要捕获的数据类型         |
| `get_cursor_time`         | `getCursorTime`         | 读取时间游标             |
| `get_audio_objects`       | `getAudioObjects`       | 某时刻的 Audio Objects |
| `get_busses`              | `getBusses`             | 某时刻的总线             |
| `get_cpu_usage`           | `getCpuUsage`           | CPU 占用             |
| `get_game_objects`        | `getGameObjects`        | 某时刻的游戏对象           |
| `get_loaded_media`        | `getLoadedMedia`        | 已加载媒体              |
| `get_streamed_media`      | `getStreamedMedia`      | 流式媒体               |
| `get_meters`              | `getMeters`             | 电平表数据              |
| `get_performance_monitor` | `getPerformanceMonitor` | 性能计数器              |
| `get_rtpcs`               | `getRTPCs`              | 活跃 RTPC            |
| `get_voices`              | `getVoices`             | 活跃 voices          |
| `get_voice_contributions` | `getVoiceContributions` | voice 贡献链路         |
| `register_meter`          | `registerMeter`         | 注册总线电平表            |
| `unregister_meter`        | `unregisterMeter`       | 注销电平表              |




### `wwise_misc` — 杂项、工程与 WAAPI 自省


| action                           | WAAPI                                        | 说明                    |
| -------------------------------- | -------------------------------------------- | --------------------- |
| `ping_waapi`                     | `ak.wwise.core.ping`                         | 健康检查：确认 WAAPI 可用      |
| `get_global_info`                | `ak.wwise.core.getInfo`                      | 全局 Wwise 信息           |
| `get_project_info`               | `ak.wwise.core.getProjectInfo`               | 工程信息（平台/语言/目录）        |
| `get_log_info`                   | `ak.wwise.core.log.get`                      | 读取某频道日志               |
| `save_project`                   | `ak.wwise.core.project.save`                 | 保存工程                  |
| `set_sound_active_source`        | `ak.wwise.core.sound.setActiveSource`        | 设置 Sound 的活动源         |
| `add_blend_container_assignment` | `ak.wwise.core.blendContainer.addAssignment` | 添加 Blend Track 分配     |
| `console_close_wwise_project`    | `ak.wwise.console.project.close`             | WwiseConsole 同步关闭工程   |
| `get_waapi_functions`            | `ak.wwise.waapi.getFunctions`                | 列出所有 WAAPI 函数 URI     |
| `get_waapi_topics`               | `ak.wwise.waapi.getTopics`                   | 列出可订阅 topic           |
| `get_waapi_schema`               | `ak.wwise.waapi.getSchema`                   | 获取某 URI 的 JSON schema |




### `wwise_audio` — 静音/独奏与波形峰值


| action                                     | WAAPI                                                          | 说明        |
| ------------------------------------------ | -------------------------------------------------------------- | --------- |
| `set_audio_solo`                           | `ak.wwise.core.audio.solo`                                     | Solo 对象   |
| `set_audio_mute`                           | `ak.wwise.core.audio.mute`                                     | Mute 对象   |
| `reset_audio_solo`                         | `ak.wwise.core.audio.resetSolo`                                | 取消所有 Solo |
| `reset_audio_mute`                         | `ak.wwise.core.audio.resetMute`                                | 取消所有 Mute |
| `get_audio_source_min_max_peaks_in_region` | `ak.wwise.core.audioSourcePeaks.getMinMaxPeaksInRegion`        | 区间波形峰值    |
| `get_audio_source_peaks_in_trimmed_region` | `ak.wwise.core.audioSourcePeaks.getMinMaxPeaksInTrimmedRegion` | 修剪区波形峰值   |




### `wwise_soundbank` — SoundBank 包含列表


| action                     | WAAPI                                   | 说明                |
| -------------------------- | --------------------------------------- | ----------------- |
| `get_soundbank_inclusions` | `ak.wwise.core.soundbank.getInclusions` | 读取 SoundBank 包含列表 |
| `set_soundbank_inclusions` | `ak.wwise.core.soundbank.setInclusions` | 增/删/替换包含项         |




### `wwise_undo` — 撤销栈（`ak.wwise.core.undo.*`）


| action                | WAAPI         | 说明     |
| --------------------- | ------------- | ------ |
| `undo_last_operation` | `undo`        | 撤销     |
| `redo_last_operation` | `redo`        | 重做     |
| `begin_undo_group`    | `beginGroup`  | 开始撤销分组 |
| `end_undo_group`      | `endGroup`    | 结束撤销分组 |
| `cancel_undo_group`   | `cancelGroup` | 取消撤销分组 |


---



## 更高层封装工具（`tools/UserDefineLib.py`）

这些**不是** WAAPI 的一对一映射，而是在连接层之上增加了调度、插值、订阅缓冲等能力。

### `wwise_runtime` — 非阻塞定时演出

在调度线程上"未来时刻执行 / 发后不等"，一次调用即可编排一小段时间线（需 Wwise 处于运行/捕获会话）。


| action              | 基于                            | 说明                      |
| ------------------- | ----------------------------- | ----------------------- |
| `schedule_event`    | `ak.soundengine.postEvent`    | 延迟若干毫秒后投递 Event（非阻塞）    |
| `ramp_rtpc`         | `ak.soundengine.setRTPCValue` | 在一段时长内把 RTPC 从起点平滑插值到终点 |
| `ramp_position`     | `ak.soundengine.setPosition`  | 让游戏对象从起点移动到终点（飞过效果等）    |
| `schedule_stop_all` | `ak.soundengine.stopAll`      | 延迟后停止某游戏对象的全部播放         |




### `wwise_capture_log` — 订阅式 Profiler Capture Log

封装发布/订阅 topic `ak.wwise.core.profiler.captureLog.itemAdded`，在缓冲区累积日志项，
适合"边触发事件边收集"的并行采集（需先 `wwise_profiler` 的 `start_profiler_capture`）。


| action                     | 说明                      |
| -------------------------- | ----------------------- |
| `subscribe_capture_log`    | 开始订阅（可选类型过滤、自动过期保护）     |
| `fetch_capture_log`        | 取走已累积的日志项（可选是否清空）       |
| `capture_log_for_duration` | 一次性：订阅 → 等待固定时长 → 返回并退订 |
| `unsubscribe_capture_log`  | 停止订阅并清空未取项              |


---



## 用法与示例



### 调用约定

- **核心独立工具**：参数就是工具自身的形参，直接传即可。
- **门面工具**：只有两个参数——`action`（操作名，见上文各表）和 `params`（该操作的参数字典）。
无参操作可省略 `params`。

门面调用示例（在 Agent 里等价于"用 `wwise_object` 工具、action=`set_object_property`"）：

```json
{
  "action": "set_object_property",
  "params": {
    "object": "\\Actor-Mixer Hierarchy\\Default Work Unit\\Footsteps",
    "property": "Volume",
    "value": -3.0
  }
}
```

> 每个操作的**完整参数文档都逐字保留在对应工具的说明里**，Agent 调用时能直接读到；
> 拿不准字段时，可用 `wwise_object` 的 `get_object_property_and_reference_names` / `get_object_property_info`
> 或读取内置资源 `wwise://references/*` 查证。



### 核心独立工具：参数速览


| 工具                    | 关键参数                                                                                                                            | 能做什么                                              |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| `get_objects`         | `waql`（WAQL 查询串），`return_options`（要返回的字段，如 `["id","name","path","type"]`）                                                       | 按条件查对象，是"了解工程现状"的主力                               |
| `create_object`       | `parent`、`type`、`name`，可选 `onNameConflict`、`children`（嵌套子对象）                                                                    | 在指定父级下建对象（含整棵子树）                                  |
| `set_objects`         | `objects`（对象列表，每项含 `object` 目标 + `@Property`/`@Reference`/`children`/`import`）                                                  | 一次批量改多对象的属性/引用/列表/子对象                             |
| `import_audio_files`  | `import_items`（每项含 `objectPath`、`audioFile` 等）、`import_operation`（`createNew`/`useExisting`/`replaceExisting`）、`return_options` | 导入音频并按路径创建对象（`objectPath` 里用 `<Sound SFX>` 等节点标签） |
| `generate_soundbanks` | `soundbanks`、`platforms`、`languages`，及 `rebuildSoundBanks`/`writeToDisk`/`rebuildInitBank` 等开关                                  | 生成 SoundBank                                      |
| `post_event`          | `event`（GUID/名字/Short ID）、`game_object`（已注册的游戏对象 ID）                                                                            | 向声音引擎投递 Event，做即时试听/验证                            |


**示例**

`get_objects` —— 查所有 Sound，返回 id/name/path：

```json
{ "waql": "$ from type Sound", "return_options": ["id", "name", "path"] }
```

`set_objects` —— 把某容器音量设为 -3 dB 并改名：

```json
{
  "objects": [
    {
      "object": "\\Actor-Mixer Hierarchy\\Default Work Unit\\Footsteps",
      "name": "Footsteps_v2",
      "@Volume": -3.0
    }
  ]
}
```



### 高级封装工具：参数详解

这两个工具是本项目自定义的能力，参数值得单独说明。

`wwise_runtime`**（非阻塞定时演出，需 Wwise 处于运行/捕获会话）**


| action              | 参数                                                                                                   | 说明                                                                            |
| ------------------- | ---------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| `schedule_event`    | `event`、`game_object`、`delay_ms=0`                                                                   | `delay_ms` 毫秒后投递事件；`0`=尽快。立即返回                                                |
| `ramp_rtpc`         | `rtpc`、`start`、`end`、`duration_ms`、`game_object=None`、`step_ms=50`、`delay_ms=0`                      | 在 `duration_ms` 内每 `step_ms` 设一次 RTPC，从 `start` 平滑到 `end`；`game_object` 省略=全局 |
| `ramp_position`     | `game_object`、`start_pos`、`end_pos`、`duration_ms`、`step_ms=100`、`delay_ms=0`、`front=None`、`top=None` | 让音源从 `start_pos` 移到 `end_pos`（`[x,y,z]`），做飞过效果；`front`/`top` 定朝向              |
| `schedule_stop_all` | `game_object`、`delay_ms=0`                                                                           | 延迟后停止该游戏对象上的全部发声                                                              |


示例（`ramp_rtpc`：2 秒把 `RPM` 从 800 拉到 6000）：

```json
{
  "action": "ramp_rtpc",
  "params": { "rtpc": "RPM", "start": 800, "end": 6000, "duration_ms": 2000, "game_object": 100 }
}
```

`wwise_capture_log`**（订阅式 Profiler Capture Log，需先** `start_profiler_capture`**）**


| action                     | 参数                                                 | 说明                           |
| -------------------------- | -------------------------------------------------- | ---------------------------- |
| `subscribe_capture_log`    | `types=None`（按类型过滤）、`max_duration_seconds`（自动过期保护） | 开始订阅，日志项在服务端缓冲区累积            |
| `fetch_capture_log`        | `clear=True`                                       | 取走已累积项；`clear=False` 则保留继续累积 |
| `capture_log_for_duration` | `duration_seconds`、`types=None`                    | 一次性：订阅→等待固定时长→返回并自动退订        |
| `unsubscribe_capture_log`  | 无                                                  | 停止订阅并丢弃未取项                   |


示例（听 3 秒，只收错误与告警）：

```json
{
  "action": "capture_log_for_duration",
  "params": { "duration_seconds": 3.0, "types": ["Error", "Warning"] }
}
```



## 内置 MCP 资源与提示

除工具外，服务器还提供：

- **Resources**（`wwise://references/`*）：`object-nodeType`、`object-properties-and-references`、
`waql-query-expressions`、`object-set-examples`、`object-stateProperties` —— WAQL 语法、对象节点类型、
常用属性/引用表等参考 JSON。
- **Prompts**：`wwise_object_workflow`、`wwise_before_set_objects`、`wwise_before_waql`、
`wwise_reference_full_context` —— 引导 Agent 在做对象操作 / `set_objects` / WAQL 前先加载正确的参考。

---



## 从源码运行（开发者）

```powershell
# 安装 uv（如未安装）
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# 在项目目录下：创建虚拟环境并安装依赖
uv sync

# 运行
uv run main.py
```

> 本 dev 副本复制时已排除 `.venv`，首次使用请先 `uv sync`（会按 `pyproject.toml` / `uv.lock` 重建环境）。



## 打包成独立 exe

```powershell
# pyinstaller 已在 dev 依赖组里；uv sync 后直接构建
uv run pyinstaller --noconfirm --clean main.spec
```

- 产物为单文件 `**dist/WwiseMCP.exe**`（约 28 MB，无控制台窗口）。
- `main.spec` 已把 `resources/` 打包进 exe，并为 `mcp` / `waapi` / `anyio` / `fastmcp` 补齐动态子模块。
- 冒烟自测：exe 应能正常响应 MCP `initialize` 握手（返回 `serverInfo: "Wwise MCP"`）。



## 目录结构


| 路径                                    | 说明                                                    |
| ------------------------------------- | ----------------------------------------------------- |
| `main.py`                             | 入口：配置日志、注册工具/资源/提示，启动 MCP（stdio）                      |
| `server.py`                           | 全局 `FastMCP` 实例                                       |
| `waapi_client.py`                     | WAAPI 调用门面（签名稳定，内部走调度器）                               |
| `wwise_session.py`                    | 线程安全调度器连接层（重连 / 背压 / 定时 / fire-and-forget）            |
| `waapi_errors.py` / `wwise_errors.py` | 分层异常类                                                 |
| `tools/WaapiLib.py`                   | **原生 WAAPI 工具**：所有薄封装、8 个领域门面、6 个核心独立工具               |
| `tools/UserDefineLib.py`              | **自定义高级工具**：`wwise_runtime`、`wwise_capture_log`       |
| `tools/_facade.py`                    | 门面脚手架（自动拼接说明、`action` 分发、`WWISE_MCP_FLAT_TOOLS` 回退开关） |
| `resources/`                          | 内置参考 JSON（打包时一并放进 exe）                                |
| `pyproject.toml` / `uv.lock`          | 依赖定义与锁文件（dev 组含打包用的 `pyinstaller`）                    |
| `main.spec`                           | PyInstaller 打包配置                                      |




## 日志与排障

- 服务器把滚动日志写到 **exe 所在目录**（源码运行时写到 `main.py` 同级）的 `WwiseMCP.log`（2MB × 5）。
- 连不上 Wwise：确认 Wwise 已运行且开启 WAAPI；用工具 `ping_waapi` 快速自检。
- 慢操作误超时：调大 `WWISE_WAAPI_TIMEOUT`。
- VS Code 变慢：结束后台多余的 `WwiseMCP.exe` 进程后重载窗口（见上文安装说明）。

