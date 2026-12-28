# Receipt Desk · 回款核对台

**客户说“已经转了”，今天能划掉哪几单？** 对一个同时接几份零工的人，最费时间的是在聊天和流水之间来回翻找。这里把约定、客户原话和对应入账放在一处。四种币种分别核对，最后留下一张可以带走的跟进表。

[打开在线演示](https://luxujing0.github.io/receipt-desk/)　·　[核对一笔错币](https://luxujing0.github.io/receipt-desk/studio/index.html#J04)　·　[试判七笔](https://luxujing0.github.io/receipt-desk/second-look/index.html)　·　[逐单实测报告](https://luxujing0.github.io/receipt-desk/validation/report.html)

下载后直接双击 [index.html](index.html)。所有页面内置虚构样例或本地运行记录，离线也能用。网页不调用在线模型，不连接收款账户，不发送消息。相符只代表通过了规则检查，最终是否入账需要收款人确认。

## 今天只能再核对七笔，先看哪一笔？

在[首页试算](index.html#budget-review)，拖动滑块改变能查的笔数，也可以切换两批样例。新版把 60 单里的 28 笔交给人复核。按订单输入顺序，漏配的 4 笔分别排在第 1、8、14、28 位。先查同币足额且没有流水异常的订单，4 笔就排到了第 1、2、6、7 位。

| 只查前 7 笔 | 按输入顺序能看到的漏配 | 足额无异常优先能看到的漏配 |
| --- | --- | --- |
| 封存组，28 笔待复核 | H01，共 168 元 | H01、H19、H31、H59，共 1,746 元 |
| 开发组，20 笔待复核 | 无 | V27 的 8,200 聪和 V39 的 35.50 USDC |

**打开[这 7 笔](batch/example.html#priority)，先看看另外 3 笔为什么不能划掉。** H21 说不予结算，H24 只承诺明天付，H28 的通知与入账是否对应也要核实。排序只用规则和已有记录，排好才对照答案。这是事后回放，衡量能看到几笔漏配，没有测真人节省的时间，也不能把漏配金额当作实际回款。仍须另外检查[冲正等异常](batch/example.html#blocked)和其他订单。

## 一条命令复核全部六份表格

下载并解压完整源码，在作品根目录用 Python 3.11 或更高版本运行。只用标准库，无需安装依赖、下载权重或连接账户。

~~~sh
python -I -S -B -X utf8 replay.py --output my-replay
~~~

打开 `my-replay/followup.html`，从 H19 找到 100 元和 198 元两条入账。页面由保存的本机推理记录重新生成，应与发布样例逐字节相同。旁边还有分币种汇总和逐单跟进两张 CSV。目录须未使用，省去 `--output my-replay` 就只读核对。加 `--json` 可以得到结构化结果。

程序先检查 104 项文件，再按原始凭据复核六次运行的 252 条模型回答和六份工作簿。前两次用同一批 16 单，另四次分别是 48 单与 60 单各跑两版。退出码 0 表示归档核验通过。封存组新版只找回 13/17，仍未通过全部预设标准。文件缺失、校验失败或输出目录已存在时退出码为 1。摘要只能帮助发现改动，请从可信来源获取源码。

**Offline check in English.** Run the command above from the extracted project directory. It uses Python's standard library, checks the archived predictions against the statements and workbooks, then rebuilds the 60-order follow-up page in a new folder. It never runs a model. In the page, search for H19, compare the two deposits with the notice, and inspect the original decision. A successful replay confirms the archived scores, including the four missed matches. All orders are fictional.

## 值得为这件事运行本地模型吗？

只看这批样本，已有一套好用的通知规则时，换上 Spark 只多分对了一单。可直接打开[三个有分歧的订单](batch/example.html#contrast)，逐笔决定要信哪种判断。所有方法用同一份消息全文、流水和核对规则，只替换通知标签。

| 通知标签来源 | 标签正确 | 分流正确 | 找回 17 笔中的 | 误列 | 需复核 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 全部设为已付 | 28/60 | 36/60 | 15 | 2 | 43 |
| 中英文关键词 | 52/60 | 54/60 | 12 | 0 | 29 |
| 本机 Spark V2 | 55/60 | 55/60 | 13 | 0 | 28 |

**具体差在哪里？** 关键词和 Spark 有 9 条通知的标签不同，最终只有 3 笔分流不同。[H29](batch/example.html#H29) 的 14,500 聪有同额流水，Spark 正确识别已付。[H57](batch/example.html#H57) 约定下批付款，Spark 正确转为等待。[H23](batch/example.html#H23) 仍在审核中，关键词正确转为等待，Spark 多安排了一次复核。其余 57 单有 53 单都对，4 单都错。对比全部设为已付，Spark 改对 21 单、改错 2 单，仍会漏掉真实措辞中的付款信号。

这是看过封存实验后追加的对照。另一独立 AI 实例只得到 48 条开发通知和开发标签，设计了[文字规则](control.py)，只接收正文，不接收编号或金额字段。该规则在开发集为 48/48，已据此调过规则。对照方法在新规则核分前确定，文件按摘要固定。没有用这 60 单的结果改规则，没有重跑模型。原作者已知这一批的结果，不能把对照当成新的独立盲测，也没有测到使用者实际节省的时间。

用 `python -X utf8 -B contrast.py` 复算上表、每种方法错列或漏列的编号和全部 60 单分流。只用 Python 标准库。[逐单报告](validation/report.html)保留两版模型原始实验和预设阈值。

## 一分钟复核一笔

1. 在[工作台中打开 J14](studio/index.html#J14)。通知写明工作已验收、款还没发，Spark 却判为“审核中”。点「纠正分类」，选「已验收，待付款」，写下依据并保存。
2. 打开 M16 的追溯记录。下载[原始 Excel](results/receipt-desk.xlsx)，在「核对明细」找第 18 行。E18 有 100 美元的入账凭据，F18 相符金额仍为零。单凭金额无法认定这笔钱属于这项工作。
3. 点「导出跟进表」，选「仅人工复核记录」。若只改过 J14，CSV 就只有这一行数据，包含原判、改判、理由和下一步。原始工作簿和模型分数都不变。离开或刷新页面前请导出。

再看 [J04 的两个 18](studio/index.html#J04)、[J02 的重复凭据](studio/index.html#J02)和 [J11 的流水号冲突](studio/index.html#J11)。[五张连续截图](walkthrough.md)记录了从通知到工作簿的原始过程。

## 从七笔练习到第二天接着办

1. 在[七笔练习的 H19](second-look/index.html#H19)读原话和两条流水，选择建议，写一句依据并提交。页面保留第一次判断。点「下载意见草稿」，确认 JSON 文件已保存。
2. 打开[60 单跟进表的优先队列](batch/example.html#priority)，选「恢复进度」，挑刚才的 JSON，预览后点「仅带入空白订单」。只带入你提交的意见和备注，已填的订单会跳过。你也可以直接从 [H19](batch/example.html#H19) 开始。
3. H19 的 100 和 198 元合计 298 元，Spark 把通知判为审核中，规则相符额为零。确认意见、补全依据，再标为已跟进。对照 [H32](batch/example.html#H32)，同样有足额入账，另有一条冲正，不能只看合计。
4. 点「保存进度」，确认下载成功，关闭页面。重新打开同一批，选「恢复进度」并确认替换。打开「已跟进」核对原判和新备注。修改意见或依据后，订单会重新待办。

60 单中有 42 笔待办，28 笔为待复核。后者有 11 笔同币有效凭据足额，分出 4 笔另有冲正或支出的订单，剩下 7 笔供人优先判断。这个筛选是看过封存结果后新增的操作辅助。它不读参考答案，也不改变模型成绩。其他 35 笔待办仍然可见。

## 用自己的虚构样表试跑

在作品根目录运行下面两行，Python 3.11 或以上即可，无需安装软件包。两个目录名要尚未使用。这里用手工标签演示批处理，结果不计入模型分数。

~~~sh
python -X utf8 -B batch/batch.py example example-input
python -X utf8 -B batch/batch.py manual example-input example-out
~~~

打开 `example-out/followup.html`，或直接使用同目录的两张 CSV。把样例流水中两行 BANK-01 的状态都由 CREDIT 改为 PENDING，换一个输出目录再跑一次，J02 应从相符转入复核，美元相符总额从 45 变为 0。只改一行会出现同号冲突。没有手工标签时可用 `python -X utf8 -B batch/batch.py rules example-input rules-out` 在本机直接跑关键词对照。具体格式、金额单位、先决条件和本地 Spark 模式见[批处理说明](batch/README.md)。

## 误判会怎样改变今天的工作？

第一组 16 个任务对应 18 条中英文通知和 13 行模拟流水。两次重启实测的回答和队列相同。18 条通知分类对了 17 条，16 个任务分流都符合预设。9 笔最新通知被判为声称已付，只有 4 笔同时得到流水支持。即使把每条通知都强行标为已付，原来的规则在这 16 单中仍能找到同样的 4 笔。这一组不足以说明模型对相符判断有帮助。

另做了两组一单一通知的实验。原版让 Spark 同时分类和摘录。发现一条摘录无法在原文找到后，在 48 单开发组比较了[四种只输出标签的提示](validation/selection.json)。新版使用其中的 context 方案，由程序保留全文。模型、量化、机器、运行时、采样设置和核对规则保持一致。提示与输出要求同时变化，不能单独归因。

| 样本 | 版本 | 通知分类正确 | 任务分流正确 | 找回应相符订单 | 误列相符 |
| --- | --- | ---: | ---: | ---: | ---: |
| 开发 48 单 | 原版 | 41/48 | 41/48 | 10/13 | 0 |
| 开发 48 单 | 新版 | 44/48 | 46/48 | 11/13 | 0 |
| 封存 60 单 | 原版 | 45/60 | 49/60 | 12/17 | 0 |
| 封存 60 单 | 新版 | 55/60 | 55/60 | 13/17 | 0 |

**两组都没有达到全部预设标准。** 封存组新版相符召回 76.47%，低于事先要求的 85%。漏掉的四笔合计 1,746 元。H01 和 H19 的付款表述未被读懂，H31 和 H59 已被正确分类，规则却把过去的延期或否定当成了现在的状态。另有 H23 应等评审，却被送去复核。不能只报分类分数。

同一组 60 单中，如果只核对流水，20 笔会被划为相符，多列 3 笔。若让所有通知都取已付标签，再保留全文否定检查和流水规则，会多列 2 笔、漏掉 2 笔，分流对 36 单。实际新版没有误列，但漏掉 4 笔。用[七笔复核练习](second-look/index.html)亲自判断这 7 笔有足额凭据、却被新版交给人的订单。练习先按输出条件选题，作答后显示参考答案，成绩不会写回原始实验。

[逐单报告](validation/report.html)可以回看两版原始输出、按语言和复杂度分组的分数、每个币种的差额、工作簿和全部失败条件。[开发规程](validation/PROTOCOL.md)与[封存规程](holdout/PROTOCOL.md)给出阈值和局限。封存组由另一名 AI 独立编写和标注，未经过人工独立复标。样本有意包含较多难例，不能推断实际业务准确率。

## 不下载模型，如何复核这些结果

在作品根目录运行，使用 Python 3.13 标准库。第一条核验两轮演示，第二条重建逐单对照并检查四份工作簿，后两条分别复算新版开发组与两版封存组。

~~~sh
python -X utf8 -B check_decisions.py
python -X utf8 -B validation/report.py
python -X utf8 -B validation/score.py --candidate
python -X utf8 -B holdout/paired.py
~~~

后两条在输出评分 JSON 后会返回 **退出码 2**，表示新版未通过全部预设门槛。文件不一致会报出具体核验异常。查看原版开发组时去掉 `--candidate`。重新构建或测试页面见[工作台说明](studio/README.md)和[七笔复核说明](second-look/README.md)。

[预设判定](fixtures/expected.json)在推理前固定。测试涉及 16 个任务、18 条双语通知、13 行模拟流水（含 1 行完全重复）。通过标准是相符金额没有错误增加，每一笔都能追溯到有效的同币入账，重复记录只记一次，冲突、错币、冲正、处理中和短款一律进入人工复核。预期相符的任务仅 J02、J05、J09、J15。另行报告所有分类、摘录、任务分流的偏差。将金额按币种分别相加，预期为 299.00 CNY、45.00 USD、7.50 USDC 和 2,000 sats。所有数字仅供演示。

## 核对方法

1. [本机宿主](run.mjs)将每条文字单独发给本机 Spark。模型只做分类和原文摘录。通知中给出的金额、模型补充的金额都不参与求和。提示、原始文本、返回内容和耗时保存在 [run.json](results/run.json) 与 [signals.json](results/signals.json)。
2. SparkACEHarness 的 StructuredSkillExecutor 按固定的 [输入输出约定](skill/operations.json)校验并执行。先故意传入 wrong.csv 检验拒绝路径，再用同一批输入生成两个指定文件。只批准三份输入文件和两个输出文件。程序核对授权记录、读写文件摘要、原件修改数、交付物和算术检查结果。
3. [核对逻辑](skill/reconcile.py)按带时区的时间选每单最新通知，检查摘录是否逐字存在。付款声称与全文中的否定、撤销或疑问信号冲突时转复核。每个流水号先全局去重，冲突会同时挂起受影响的任务。同币种、已入账、任务明确、分笔合计刚好相符且通知支持付款时，才标为「相符」。
4. [独立验证](verify.py)复算处理清单，再按原始流水检查相符笔数和金额，重读工作簿内的三张表，核对任务、币种、金额、原文摘录和处理状态，并比较预设答案。校验值用于发现文件变化，不构成第三方认证。

## 从头复现本地推理

回放和离线验证无需下述工具。完整复现需要重新准备独立目录 LAB。首次取得权重前先征求设备所有者同意，并优先复用可信的本地缓存。仅下载实际需要的一个权重文件。这里不分发权重、引擎、包缓存或虚拟环境。

| 组件 | 测试配置与放置方式 |
|---|---|
| 系统 | Windows x64，AMD Ryzen AI 7 H 350，约 31 GiB 可见内存，NVIDIA GeForce RTX 5060 Laptop GPU |
| Node.js | v24.24.0。将 fflate 0.8.3 安装在 LAB/node_modules，用于交付物检查。如需复现，使用独立前缀，禁用安装脚本 |
| SparkACEHarness | [固定源码](https://github.com/XHToken/spark-ace-harness/tree/241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6)放在 LAB/harness。本例直接使用其核心模块，无需启动桌面应用 |
| 本机推理 | [官方 Windows x64 包](https://github.com/XHToken/spark-ace-harness/releases/tag/runtime-v1)的 sparkaceharness-runtime-win32-x64.zip。按源码 resources/local-model/runtime.json 核验压缩包，解压至 LAB/harness/resources/local-model/runtime/win32-x64，目录顶层应有 runtime-manifest.json 和 llama-server.exe。对应运行时提交 f0a99aabf082d42a7eb5cb3a605e8909a60cb547 |
| 权重 | [XHToken/Spark-X2.6-1.7B-GGUF](https://huggingface.co/XHToken/Spark-X2.6-1.7B-GGUF/tree/547ea7e236a6021ff027eab8e393f1bc38b6de81) 的 Spark-X2.6-1.7B-Q4_K_M.gguf 放在 LAB/models。1,768,720,512 字节。SHA-256 为 7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7。与 Harness 目录中的权重摘要一致 |
| Python | 3.13.14，独立环境置于 LAB/venv。执行器用到 jsonschema 4.26.0 和 openpyxl 3.1.5 及其依赖，版本对应上游 resources/python/requirements.lock |

运行前用本机实际路径替代 LAB，输出目录名称必须尚未存在。下列第一条命令会运行模型，第二条只做验证。两者均不发布内容。

~~~powershell
node run.mjs LAB new-run
python -X utf8 -B verify.py new-run
python -X utf8 -B build_demo.py new-run new-demo.html
~~~

宿主只请求 127.0.0.1 上随机端口的本地服务。默认使用识别到的 NVIDIA Vulkan 设备，否则使用 CPU。可通过 SPARK_DEVICE 指定 none 或受支持的 Vulkan 设备编号。单并发，4 线程，4096 上下文，单条上限 160 个生成词元，temperature 0，seed 42。实际设备与参数以运行记录为准。仅重放下游流程可用 node run.mjs LAB replay-run --replay results/signals.json。重放不能标为本地模型实测。

### 在另一台电脑上复测

下面的命令需要已经准备好的本机 LAB，会真正运行两版各 60 次离线推理。请确保终端里的 `node` 是可信的 Node.js 24 运行时。保持两版环境一致，并使用全新输出目录。重跑记录单独标为 `independent-rerun`，同时列明设备、系统、Node 版本与原记录的差异。已有结果可用第二行单独核分。

~~~sh
python -X utf8 -B holdout/paired.py --run LAB --output new-pair
python -X utf8 -B holdout/paired.py --output new-pair
~~~

开发组可用 `python -X utf8 -B validation/measure.py LAB new-dev --candidate` 运行新版，再用 `python -X utf8 -B validation/score.py --output new-dev --candidate` 核分。两条都去掉 `--candidate` 即为原版，用不同目录保存。环境差异会影响结果，重跑不得替换原始封存成绩。跨机评分逻辑用保存记录的副本模拟不同设备做过回归，未在第二台电脑上实测。

## 使用边界

- 这些样本用于验证流程。单一小样本无法估计真实业务准确率。规则只能识别部分中英文语境，原文命中也可能断章取义。多账户归属、手续费、外汇兑换、凭据真实性和最终到账都要本人检查。
- 数据模型假定一个收款人，任务和流水有预先分配的标识。每项金额是正整数，sats 按整聪，其余按百分之一单位。USDC 的例子只支持两位小数，不能拿它处理链上六位小数明细。
- 回放材料仅包含合成数据。公开任何新样例前先检查原始消息、所有工作表和运行记录。模型与 Harness 分别遵循其上游 Apache 2.0 许可。第三方工具按各自许可获取。

## 分工

个人参赛者提出接单和跟踪收入的需求，选择无需出镜的演示，提供运行设备并授权发布。Codex 负责回款核对方案、样本、程序、测试、页面、预写的跟进文字及图文整理。独立的 AI 实例分别负责封存样本与参考答案、关键词对照和代码复核。本机 Spark 只处理通知。原版返回分类和摘录，新版只返回分类。SparkACEHarness 负责运行本机模型和执行结构化技能。金额来自虚构流水，汇总、复核条件和交付验证由程序完成。人工模式和离线回放不启动模型。
