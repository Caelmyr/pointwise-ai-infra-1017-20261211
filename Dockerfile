FROM python:3.11-slim
WORKDIR /service
COPY src /service/src
ENV PYTHONPATH=/service/src PYTHONDONTWRITEBYTECODE=1 SPOOL_STATE=/ledger/ledger.json
EXPOSE 8090
CMD ["python3", "-m", "spoolbudget", "serve", "--bind", "0.0.0.0"]
