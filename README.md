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

## 可选容器

```sh
docker compose up --build -d
curl http://localhost:21296/healthz
docker compose down
```
