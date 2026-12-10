# 操作与字段

输入为 JSON 对象。`source freeze` 接受 `window`、`documents`。文档字段有 `doc`、`revision`、`length`、`valid`。`valid` 为由包含下界和不包含上界构成的区间数组。

`pack store` 接受 `window`、`plan`、`chunks`。切块至少给出 `chunk`、`doc`、`revision`、`first`、`end`。缺省 `worker` 是 `local`。`receipt ack` 接受 `plan`、`receipts`。回执字段有 `chunk`、`attempt`、`status`、`count` 和 `worker`。状态为 `ok`、`interrupted` 或 `bad`。最高 attempt 作为进度输入。

`metrics report` 接受 `plan`，可过滤 `worker`。`cycle open` 登记 `cycle` 及 `total`。`cycle hold` 使用 `cycle`、`job`、`plan`、`tokens`。`cycle wait` 使用 `cycle`、`job`、`tokens`。`grant release` 用 `cycle`、`job` 和 `grant`。`grant claim` 为其中增加 `request`，这里的 `job` 是预算消费方。`grant status` 读取一个预算封存及领取记录。

`checkpoint capture` 使用 `cycle`、`job`、`checkpoint`、`tick`。`checkpoint resume` 使用 `cycle`、`job`、`from_checkpoint`。
