# 操作与字段

输入为 JSON 对象。`source freeze` 接受 `window`、`documents`。文档字段有 `doc`、`revision`、`length`、`valid`。`valid` 为由包含下界和不包含上界构成的区间数组。

`pack store` 接受 `window`、`plan`、`chunks`。切块至少给出 `chunk`、`doc`、`revision`、`first`、`end`。缺省 `worker` 是 `local`。切块与冻结有效掩码的交集记为其 `usable` 区间；跨 padding 的区间只保留有效片段。`receipt ack` 接受 `plan`、`receipts`。回执字段有 `chunk`、`attempt`、`status`、`count` 和 `worker`。状态为 `ok`、`interrupted` 或 `bad`。每个切块只取最高 attempt 的回执；只有 `ok` 证明该切块的有效位置已完成，`interrupted`/`bad` 的 `count` 没有逐位置证据。

## 进度与归并口径

`metrics report` 接受 `plan`，可过滤 `worker`。所有完成量按“不同源位置”统计：在同一 (文档, 修订) 内对所有最高修订为 `ok` 的切块的 `usable` 区间求并集，再按冻结掩码裁剪。不同文档的相同数字位置是不同 token，不会合并；同一来源内重叠/重复的位置只计一次。状态以合并后的稀疏区间保存（半开区间列表），不按所有可能位置建立长期密集数组，因此可容纳很大的坐标。

报告字段：

- `valid_positions`（同 `expected`）：冻结窗口内的不同有效位置总数。
- `proven_positions`（同 `reported_done`）：已被 `ok` 回执证明的不同位置数。
- `remaining_positions`：尚未证明的有效位置数。
- `scheduled`：按切块逐块累加的有效 token 面积（重复执行会重复计入，仅反映计划面积，不是完成证据）。
- `incomplete_tokens`：非 `ok` 回执上报计数之和，仅作账面参考。
- `done_ratio` = `proven_positions / valid_positions`；空窗口为 `null` 且 `state` 为 `empty`。只有 `remaining_positions == 0` 时 `state` 才是 `ready`，这是当前可安全承诺的完成程度。
- `document_progress`：每文档给出 `revision`、`valid`/`proven`/`remaining` 计数及 `valid_spans`、`proven_spans`、`remaining_spans` 稀疏区间，以及切块级 `waiting`/`partial` 计数。

空窗口、乱序回执、重复回执、跨 padding 区间都有确定含义：空窗口比例为 `null`；乱序/重复回执不改变并集结果；跨 padding 的区间只贡献有效片段。

## 时隙与归还

`cycle open` 登记 `cycle` 及 `total`。`cycle hold` 使用 `cycle`、`job`、`plan`、`tokens`。`cycle wait` 使用 `cycle`、`job`、`tokens`，后继作业一次必须领齐其登记数量，不支持部分领取。`grant status` 读取一个预算封存及领取记录。

`grant release` 用 `cycle`、`job`、`grant`，可选 `policy`：

- 缺省 `retain`：窗口未全部证明时保留整笔训练预留，使恢复可以重扫整个窗口；后继作业继续等待，且不会产生任何 grant。完整完成时照常归还全部账面预留。
- `early-release`：只归还已被不同位置证明支持的额度。每次只释放“自该作业上一次归还以来新证明”的位置数；剩余预留必须仍能覆盖全部未通过的有效位置（否则报错且不写）。已释放额度一旦可被其他作业花费便不可召回。部分归还的响应与 `checkpoint full`/`checkpoint resume` 会给出 `remaining_positions` 与 `remaining_ranges`，反映仍能执行的源范围。

`grant claim` 在 `cycle`、`grant`、`job` 之外需要 `request` 作为幂等键，`job` 是预算消费方且必须已用 `cycle wait` 登记。同一 `(job, request)` 重放返回原收据（`status: existing`）且只扣一次；`request` 在整个 cycle 内是唯一身份，被其他作业、其他 grant 或不同金额复用都会冲突报错，不会建立第二张收据。
