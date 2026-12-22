# 开放 Shadow DOM 精确定位与发布测试报告

2026-12-22 · Windows x64 · VS2019 / v142 / C++14 Release · 0.1.13-poc 本地 shadow 版。对应[计划及验收状态](54_ShadowDOM页面精确定位与小红书发布能力优化计划.md)、[脱敏结果和程序哈希](execution/evidence/shadow-20261222.json)。

本地受管 Chrome 已验证：普通文档和嵌套组件都叫“发布”时，可选中右侧内部按钮，只发布一次，不点到暂存。第 1–5 节是早期本地测试；随后站点验证见第 6–9 节。本次没有指定授权测试帐号、发布权限、稿件和封面；附件只用于确定复现条件，以下 CSS 和文案仅属于本地夹具。

## 1. 从桌面复现

1. 按[本地包说明](53_本地运行包使用说明.md)完整解压，运行 `Self-Test.cmd`。使用 Python 3.12 在包内 `source` 或源码根目录运行 `python -X utf8 tests/fixtures/web_app.py --port 3000`。另准备一个小文件，例如 `C:\Lab\cover.txt`。常规桌面使用不依赖 Python。
2. 双击 `Start-Workbench.cmd`，以 `http://127.0.0.1:3000/shadow.html` 新建环境，启动，打开地址，取得控制权。页面 `#count` 依次记录普通点击、暂存、内部发布，初始 `0/0/0`。
3. 在选择器框输入“发布”，选“凭据与调试 → 查找功能”。区分 `#normal` 和路径为 `#portal → xhs-publish-btn` 的 `#publish`。只读搜索不会点击。选“元素拾取（预览）→ 开始鼠标拾取”，在浏览器点右侧发布，再“读取所选元素”。核对自动回填的路径。探查高亮和点击预览后计数应仍为 `0/0/0`。取消时选“退出拾取”。
4. 可先试文件绑定：选择器框填 `{"selector":"#media","labelSelector":"#choose"}`，值框填现有文件的完整路径，选择“元素拾取（预览）→ 绑定文件”。`fileBindingVerified:true` 只证明浏览器文件列表与请求一致。服务端是否已收件须另行核对。
5. 选择器框粘贴下列一行，预览后点击。预期 `hitVerified:true`、`businessOutcome:confirmed`、`#result` 为“已发布1”、`#count` 为 `0/0/1`。再次发出同一有条件点击应返回 `POSTCONDITION_ALREADY_MET`，计数不增加。

```json
{"selector":"#publish","shadowHostPath":["#portal","xhs-publish-btn"],"postcondition":{"selector":"#result","shadowHostPath":["#portal","xhs-publish-btn"],"expected":"已发布1","timeoutMs":1000}}
```

**自动回放**：在“流程与数据”选择 [workflow-shadow-publish.json](../tests/fixtures/workflow-shadow-publish.json)，校验并发布流程，使用以下输入运行（替换文件路径）。流程会重新打开夹具，计数从零开始。先核对帐号，再填写标题、绑定封面、点击、检查文本及计数。测试页没有连接真实发布服务器。“发布流程”保存定义，“运行流程”才操作网页。

```json
{"account":"本地作者","title":"本地稿件","cover":"C:\\Lab\\cover.txt","confirmPublish":true}
```

## 2. AI 和脚本调用顺序

使用同一环境运行 `profile_create`（允许来源 `http://127.0.0.1:3000`）、`browser_start`、`lease_acquire`、`browser_navigate`。下表各行均须把实际 `profileId` 和完整 `lease` 合并进参数；用上一步返回值替换 `ref`。CLI 每行发送 `{"id":1,"command":"工具名","arguments":{}}`；MCP 初始化后 `tools/call` 的 `params` 为 `{"name":"工具名","arguments":{}}`；鉴权本机 HTTP 用 `POST /v1/tools/工具名`，请求体直接传参数。可运行代码见[三协议验收脚本](../tests/integration_shadow_dom.py)及[工具契约](contracts/tools-v1.json)。

| 工具 | 除环境和租约外的参数 | 核对结果 |
| --- | --- | --- |
| `page_discover` | `{"query":"发布","role":"button","includeOpenShadow":true}` | 2 个候选；不传开关只有主文档 1 个 |
| `page_snapshot` | `{}` | 按 `role/name/scope/shadowHostPath` 区分；重新快照会清除旧引用 |
| `page_locate` | `{"selector":"#media"}` | 获取文件框引用 |
| `page_upload` | `{"ref":"文件框引用","labelSelector":"#choose","path":"C:\\Lab\\cover.txt"}` | 文件列表只有 1 个且名称、大小相符 |
| `page_locate` | `{"selector":"#publish","shadowHostPath":["#portal","xhs-publish-btn"]}` | 返回真实按钮引用，不能传宿主中心坐标 |
| `page_preview` | `{"ref":"按钮引用","action":"click"}` | 核对 `readyNow`、`blockedBy`；不触发点击 |
| `page_click` | `{"ref":"按钮引用","postcondition":{"selector":"#result","shadowHostPath":["#portal","xhs-publish-btn"],"expected":"已发布1","timeoutMs":1000}}` | 严格比较可见文本，条件独立指定根路径 |

普通 CSS 不跨根。宿主链从外到内，最多 8 段，每个选择器最多 2048 字符，每一步必须唯一。`page_inspect` 可直接传定位参数；拾取可依次用 `page_pick_start`、人工选择、`page_pick_read`，取消用 `page_pick_stop`。重建、导航、换页或失效后重新定位。工作流 DSL 1.1 的 `fill/click/select/assertText/readText/upload` 支持宿主路径。新发布流程显式设 `postcondition.requireChange:true`；带宿主路径的点击也启用严格核验，保留普通旧流程原有断言行为。直接调用 `page_click` 有后置条件即按严格模式检查，无条件只返回 `not-asserted`。

## 3. 缺陷、修复和测试证据

| 复现及影响 | 修复和验证 |
| --- | --- |
| 旧版跨根 CSS 找不到按钮。普通点击后 `1/0/0`，再点宽宿主返回已派发，实际仍 `1/0/0` | 从根逐级唯一定位内部按钮，滚动后在可见矩形取最多 9 个点，逐层检查命中，移动鼠标后再核验。新版拒绝盲点宿主，内部点击后 `1/0/1`，无暂存。独立流程回放为 `0/0/1`。 |
| 开发目录曾仅有 chrome.exe，创建进程报 14001 | 对照 `runtime-origin.json` 核对完整归档的长度及 SHA-256，恢复运行时资源，重新启动通过。复制时保留整个 browser 目录。 |
| 快照遍历文本框和日期控件的浏览器内部节点，登录页出现 `CDP_RESPONSE_UNKNOWN` | 核对 DOM 所属根，跳过原生私有子树、封闭树和输入派生文本；保留日期控件本身。登录页重测 124 条命令及三协议日期用例通过。 |
| 候选重复、预先已有成功文案、网页无响应或提交中断易造成误判 | `LOCATOR_AMBIGUOUS` 拒绝取首项；已满足拒绝提交。派发后无法确认返回 `ACTION_OUTCOME_UNKNOWN` 或流程 `WORKFLOW_POSTCONDITION_UNCONFIRMED`、`outcome-unknown`，检查业务记录，禁止自动重发。 |
| 隐藏文件框无法直接操作，页面也可能马上清空选择 | 限同一个根内唯一可见且双向关联的标签；检查本地普通文件、大小上限 100 MiB 和已有路径限制。错误标签、多标签、目录、普通隐藏点击均拒绝，立即清空则结果未知。 |

## 4. 本机回归结果

- 原生解决方案 Release：0 警告、0 错误，核心、存储、窗口冒烟通过；独立 CMake 构建及 CTest 3/3 通过。97 个工具的契约生成检查无漂移。编译与重跑命令见[源码指南](49_源码编译环境搭建指南.md)。
- CLI、MCP、HTTP 各 14 组通过：含单层填写读回、18 层容器下的两层开放根、同名候选、连续两次拾取与退出零点击、隐藏/零尺寸/禁用/遮挡/滚动、重渲染、导航失效、账号不符、确认缺失、文件绑定及后置结果。桌面 6 组 24 步通过，含真实菜单和选择器回填。
- 750 按钮页返回 500 个节点并截断；70 层页面标 `depth`，持续替换元素页标 `changed`，都可继续显式定位稳定目标。AX 深度 48，结果预算 500 节点、扫描 2500 节点、估算 768 KiB、遍历阶段 5 秒；协议调用另有等待时间。`truncated` 时不能把未列出解读为页面不存在。功能搜索独立限制 20000 元素、2000 控件、256 个根。
- 专项期间既有回归：浏览器 6 场景、凭据与调试 8 组、工作流 20 个流程和 34 个反例及 13 组检查（含断线重启不重放）、文件 5 组、探查 6 组、录制 11 组、发现 5 组、本地内容站 15 组。最后修改快照后重测了浏览器、凭据、三协议和桌面。脱敏摘要只保存计数、测试名称及哈希，原始运行数据未打入包。
- 源码审计 135 个自有文件，标记 0、错误 0。扩展检索 TODO/FIXME、stub/mock、占位、简化及假成功，并复核实际派发、文件回读和业务计数。未发现本专项用固定成功值替代浏览器操作。HTML `placeholder` 为网页属性；历史说明及本地 `CommercePolicy` 报价预览不等于正式支付，付费扩展 `amountMinor:-1` 需要后台定价。代理实际仅 HTTP/SOCKS5。此检查不能证明其他产品规划全部完成。

## 5. 部署和外部验收边界

候选包在含中文和空格的新目录解压，2168 个清单文件逐一校验通过。桌面打开时自检 41 项通过，原数据目录未改变；双击入口 `Self-Test.cmd` 也通过。部署共 10 组通过，含正常桌面启停、CLI/MCP/API、后台重启、文档改写与缺运行库两个拒绝场景，以及解压源码独立 VS2019 Release 重编译和测试。报告见脱敏摘要的 `candidatePackage` 与 `candidateSelfTest`，其哈希指候选 ZIP。最终包同步了验收记录，实际分发哈希以同目录 `.zip.sha256.json` 为准。

本机部署使用独立目录，保留旧包回退。运行数据不可混入交付包。没有第二台物理机的验收结果。

早期 SD12 未实测：真实站点需指定测试环境、帐号、授权范围、稿件、封面和成功判据。先只读核对身份和页面，拾取并预览实际内部按钮，明确获准后只提交一次，再检查该帐号下匹配稿件的发布记录或详情状态。状态不明先查后台，不自动重试。主框架之外、封闭根、开放根自动录制及任意网站自动适配不在本次验收范围。文件绑定不证明闲鱼已收件，本地计数不证明小红书发布成功。

## 6. 2026-12-22 追加：封闭根内部节点与小红书真实提交

小红书发布页底部 `xhs-publish-btn` 使用 closed shadow root。旧版快照把 closed 宿主的整棵子树标为私有节点，`page_locate` 与 `page_click` 只能取到宿主，而宿主中心横坐标落在“暂存离开”“发布”两按钮之间的空隙，点击被确认派发但不触发发布。本次只读放开封闭根内部节点，未新增工具，契约仍为 97 个。

- 快照：closed 宿主仍跳过并计入 `unsupportedNodes`，但其子节点不再加入私有集合，其余私有规则（用户代理子树、输入派生文本）不变。
- 检查：`DescribeElement` 接受 `mode` 为 `closed` 的根，返回 `scope:"closed-shadow"`；命中点仍逐层用真实 `elementFromPoint` 核验，不做宿主中心盲点。
- 解引用：`Resolve` 改为从目标自身的 `getRootNode()` 反推根链并逐层比对宿主元素，不再依赖被封闭的 `host.shadowRoot`，语义与开放根一致。
- 仍拒绝的目标：`page_inspect`/`page_click` 直接指向 closed 宿主本身，报错提示改用 `page_snapshot` 得到的内部节点引用。
- 边界：`page_locate`、`page_discover`、拾取和录制仍只进入开放根，封闭根入口只有快照引用，因此 capabilities 的 `closedShadowDom` 保持 `false`。

实测（本地受管 Chrome，已登录帐号）：图文 → 文字配图 → 填写文案 → 生成图片 → 下一步，快照得到 `scope:"closed-shadow"` 的“发布”按钮（`clickReady:true`）；`page_preview` 返回 `hitPoint 633.5,816`、`blockedBy:[]`；`page_click` 返回 `hitVerified:true`，页面跳回带 `published=true` 的发布页，“笔记管理”列出该笔记并处于审核中，提交一次，未点“暂存离开”。截图见本机测试目录 `evidence/s75_publish_page`、`s76_publish2`、`s77_note_manager`。

## 7. 2026-12-22 追加：隐藏文件框的入口关联验证（闲鱼）

闲鱼发布页的图片上传是 0×0 隐藏 `input[type=file]`，外层只有可点的图标或容器，没有原生 `<label>`，`input.labels` 为空，旧规则只认双向绑定的原生标签，因此 `page_upload` 一律拒绝。

`labelSelector` 现在接受两类元素：原生 `<label>` 维持原严格校验；非标签的可见入口改为行为验证——开启 `Page.setInterceptFileChooserDialog`（系统文件对话框不会弹出），用既有校验点击真点一次该入口，等待 `Page.fileChooserOpened`，事件里的 `backendNodeId` 必须等于本文件框才绑定文件；对不上，或四秒内没有选择器事件，都判 `UPLOAD_ASSOCIATION_INVALID` 且不写文件。

实测（闲鱼发闲置页）：入口取宝贝图片区图标节点，返回 `uploaded:true`，页面出现首图缩略图与“添加细节图”；同页把入口换成标题输入框（可见但不打开选择器），返回 `UPLOAD_ASSOCIATION_INVALID: Trigger did not open a file chooser; no file was bound`，文件框未被写入。

同批改动修正了收尾复核：闲鱼收到 change 后立即重建文件框，旧节点随即失效。此时不再判 `ACTION_OUTCOME_UNKNOWN`，而是据实返回 `fileBindingVerified:false`、`inputReplacedAfterSet:true`、`businessOutcome:"not-asserted"`，表示文件已派发且页面已消费、本地无法再读回文件列表；若节点仍在而文件列表不匹配，仍判 `ACTION_OUTCOME_UNKNOWN` 要求先核对。截图见 `evidence/g85_upload`。

## 8. 2026-12-22 追加：闲鱼整单发布全流程实测

同一套工具打通“发闲置”整单流程，全程未新增工具，测试商品已上架。

- 图片：`page_snapshot` 取宝贝图片区内 `＋添加首图` 的容器节点作 `labelSelector`，`page_upload` 成功；同区块的兄弟容器被正确拒绝，说明关联判定不是“能点就收”。
- 描述：编辑区是 `[contenteditable='true']` 的 DIV，`page_fill` 直接写入，右侧 0/1500 计数同步。
- 分类：该控件不是原生 `select`，也没有 `role=combobox`，网页端按描述文本自动推荐。描述写成“自动化测试商品…”时被推荐成「软件/网站开发」，页面随即提示“网页版暂不支持发布此分类，请使用闲鱼APP扫码继续发布”，此时点发布只能走扫码；把描述换成实物（手机壳）后自动变为「手机壳」，同时出现品牌、成色两个字段，扫码提示消失。自动化要避开服务/虚拟类目，或按实物语义写描述。
- 价格：两个 `role=textbox`（价格、原价）逐个 `page_fill`，页面实时算出预估软件服务费 0.6% 与预估到手价，可作为填写成功的旁证。
- 发布：底部 `button` 在主页框，命中点 `520,817`，`hitVerified:true` 后页面跳到 对应的商品详情页，详情页显示标题、￥9.90、原价 ￥19.90、包邮、成色与图片。发布成功判据用 URL 跳转或详情页元素即可，无需依赖弹窗文案。

实测注意：页面在填写过程中会反复重建局部节点，一次快照拿到的一批 `ref` 不要跨步骤沿用，尤其文件框引用要在每次上传前重新定位；快照偶发 `truncated:["changed"]`，属于页面自身轮询刷新，不是工具截断。截图见 `evidence/y5_upload`、`y10_desc2`、`y11_publish2`。

## 9. 2026-12-22 复测：小红书图文发布重跑

同一二进制、同一帐号重走「图文 → 文字配图 → 生成图片 → 下一步 → 发布」，未改任何代码：发布页快照含 4 个封闭根节点，发布按钮 `hitPoint 633.5,816`、`blockedBy:[]`、`hitVerified:true`，页面跳转 `publish/success`，笔记管理 13:50 新增一条“审核中”。修复可复现。

复测中新增一条自动化注意事项：`page_discover` 返回的是文档内片段选择器，本次「文字配图」给出 `button:nth-of-type(2)`，`page_locate` 判为唯一却点到了同名的另一处（命中点 752,455，页面无变化）。改用快照节点的完整选择器并核对命中点，或直接用快照 `ref`，可稳定命中（647,455.5）。同理，编辑器里的「生成图片」在无障碍树里没有可读名称，只能按命中点区域选取候选节点；底部「下一步」有 `role=button name=下一步`，可直接用快照 `ref`。截图见 `evidence/x7_publish_page`、`x7_after_publish`、`x8_note_manager`。

## 10. 2026-12-22 GitHub 发布前回归

原测试要求快照完全排除封闭组件，和第 6 节新增的快照引用行为冲突。修订本地夹具和断言后，验证 CSS 宿主链仍拒绝进入封闭根，快照引用可以预览且不触发操作，点击通过命中校验，按钮收到真实事件并改变文本。VS2019 x64 Release 编译无警告、无错误；CLI、MCP、HTTP 各 15 项通过。本轮只运行本地夹具，未向外部站点提交。第 1–5 节原始哈希属于前一构建，当前程序以发布包清单为准。
