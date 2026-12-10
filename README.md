# SpoolBudget 训练切块和时隙账本

## 本地运行

需要 Python 3.11。只使用标准库。

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m spoolbudget demo
PYTHONPATH=src python3 -m spoolbudget bench --chunks 800 --rounds 7
PYTHONPATH=src python3 -m spoolbudget fuzz --rounds 40 --seed 122
```

## 训练作业小样

```sh
export PYTHONPATH=src
python3 -m spoolbudget source freeze --input examples/window.json
python3 -m spoolbudget pack store --input examples/full.json
python3 -m spoolbudget receipt ack --input examples/acknowledge.json
printf '%s' '{"plan":"run"}' | python3 -m spoolbudget metrics report
```

`--state` 可在子命令前指定账本文件，缺省 `spool.json`。`serve` 提供 `/healthz` 和 `/routes`，业务操作为 `POST /<分组>/<动作>`，参数同 CLI JSON。详细字段见 `docs/SPEC.md`。

## 验收与额度口径

- 完成量按不同源位置统计：同一 (文档, 修订) 内对最高 attempt 为 `ok` 的切块有效区间求并集；`interrupted`/`bad` 计数无逐位置证据，不计入完成。重叠切块不会重复计入完成位置，不同文档的相同数字位置仍是不同 token。`metrics report` 输出 `valid_positions`、`proven_positions`、`remaining_positions` 与各文档的稀疏区间。
- `grant release` 缺省 `policy=retain`：窗口未全部证明时保留整笔训练预留以便整窗重扫，后继作业等待；`policy=early-release` 只释放新增已证明位置对应的额度，剩余预留仍覆盖全部未证明位置。
- `grant claim` 的 `request` 是 cycle 级幂等键：重放同一请求读回原收据且只扣一次，冲突身份不会建立第二张收据。后继作业必须一次领齐 `cycle wait` 登记的数量。

## 可选容器

```sh
docker compose up --build -d
curl http://localhost:21296/healthz
docker compose down
```
