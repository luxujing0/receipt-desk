# 把一批通知变成待办清单

在作品根目录运行。只用虚构的单收款方数据。无需登录，不接银行，不发催款消息，不自动记账。

## 一分钟试用

Python 3.11 或更新版本，人工模式仅需标准库。每次指定尚不存在的输出目录，父目录须已存在。

~~~sh
python -X utf8 -B batch/batch.py example example-input
python -X utf8 -B batch/batch.py manual example-input example-out
~~~

双击 **example-out/followup.html**，直接在浏览器中处理整批样例。页面内嵌生成时的核对结果，可以断网使用。右上角注明是人工标签还是本地 Spark V2 分类。两种模式都保留原始 CSV。

1. 在「待办」里搜索 BANK-09。J14 的 100.00 USD 是同币有效凭据，通知却说款项尚未发出，因此规则相符额为 0.00。零只表示这次没有匹配，实际到账仍需另行核实。
2. 在备注写下“周五确认归属”，点「标为已跟进」。切换到「已跟进」可以查看备注、撤销标记。筛选和翻页保留本页修改。「待办」只含尚未跟进的 REVIEW 和 WAIT，其他单可在「全部订单」中查看。
3. 点「导出全部 CSV」，确认已下载 followup-reviewed.csv。即使只搜了一单，文件仍包含所有订单。备注写入 notes，新增 followed_up 列用 yes / no 记录跟进状态。原分流、币种和金额保持不变。页面不写回输入文件，也不自动保存或重新导入备注，刷新或离开前请先导出。原始通知与流水号同样包含在 HTML 和导出文件里，请妥善保管。

**再试一次。** 试着把 example-input/statement.csv 中 BANK-01 的两行状态都改成 PENDING，换个输出目录重跑。J02 会从 MATCH 变为 REVIEW，美元匹配额由 45.00 变为 0.00。只改一行则会触发同号冲突。原始样例包含 16 单、18 条通知和 1 条重复流水，四种币种各匹配 299.00 CNY、45.00 USD、7.50 USDC 和 2000 sats。

- followup.csv 每单一行，含最新通知时间、全文、判断依据和下一步。notes 留给人工跟进。WAIT 表示仍需等待，CLOSED 表示通知称未通过且无入账凭证。MATCH 仍需核实账户和来源。
- due、evidence、matched 分别为约定金额、可计入的流水金额和通过规则的匹配额。输出使用常规显示单位，输入使用整数。totals.csv 分币种合计 matched，不换汇。
- 示例标签来自事先编写的样例答案。manual 用人工标签和通知全文调用原版核对逻辑，source 为 manual。该结果不能用于证明模型准确率。

## 替换样例

UTF-8 CSV，可带 BOM。使用英文逗号、双引号转义和以下固定表头，每文件最多 10,000 条数据。ID 只用大写英文字母、数字和连字符，不能以连字符开头，最长 36 字符。

| 文件 | 表头 | 规则 |
| --- | --- | --- |
| orders.csv | job,title,unit,due | job 唯一，标题 1 至 120 字符 |
| messages.csv | id,job,at,text | id 唯一，每单至少一条。at 如 2026-12-01T12:00:00+08:00，同一订单不可同时。按时间取最新一条，全文 1 至 2000 字符 |
| statement.csv | ref,job,unit,amount,status | 可仅含表头。状态为 CREDIT、PENDING、REVERSED 或 DEBIT，每条需归属已有订单 |
| labels.csv | id,label | 仅人工模式需要，逐消息标注一次。REVIEW 评审中、APPROVED 已验收、SENT 声称已付、DECLINED 已拒绝、UNCLEAR 无法判断 |

due 和 amount 输入 1 到 10¹² 的十进制正整数，不带前导零。CNY、USD、USDC 均按本演示约定用百分之一单位，sats 用整数聪。完全相同的流水去重。同号冲突时，所有关联订单转人工复核。币种不符、非入账状态和可疑通知也会阻止匹配。无法归属的流水会中止整批，请先核查再重跑。

输出 CSV 带 BOM，对潜在公式前缀添加单引号。建议在表格软件里用“从文本导入”，将 ID、流水号、时间和通知列指定为文本，防止自动改写。原始文件保留不变。若运行报错，勿使用残缺输出。

## 可选的本地 Spark V2 模式

仅适用于已按主 README 准备好可信本地 Node、SparkACEHarness、运行时、Python 环境和指定权重的机器。本工具不下载任何资源。替换下列两个路径为本机实际路径。

~~~sh
python -X utf8 -B batch/batch.py spark example-input spark-out --node "/path/to/node" --lab "/path/to/LAB"
~~~

此模式忽略 labels.csv，校验冻结宿主与技能文件，暂存三份输入数据和空答案占位，再由 V2 宿主逐条分类。宿主保留完整通知作为依据。推理成功后再次核对输出队列，生成 followup.html，导出 source 为 spark-v2 的两张 CSV。inference 子目录保留输入副本、推理记录及静态工作簿，终端可能显示通知原文。不要输入真实隐私数据。工作簿受 Excel 单元格长度及数值精度限制，大批量请先用人工模式检查。

~~~sh
python -X utf8 -B batch/test_batch.py -v
node batch/test_followup.mjs
~~~

Python 测试覆盖人工模式、输入验证、冲突处理、CSV 转义、网页防注入及无答案暂存，也用随包保存的 60 单 V2 结果验证跟进页。可选的 Node 24 测试只用内置模块，模拟筛选、翻页、备注、撤销、导出与公式前缀防护。两者都不会启动模型。脚本检查下载内容，实际落盘由浏览器控制。
