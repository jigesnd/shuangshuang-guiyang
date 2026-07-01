# 爽爽贵阳 · 后端 Dockerfile
FROM python:3.11-slim

WORKDIR /app

# 系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ \
    && rm -rf /var/lib/apt/lists/*

# Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 代码
COPY . .

# 数据目录
RUN mkdir -p /app/data/vector_store /app/data/raw /app/data/processed

# 暴露端口
EXPOSE 8000

# 启动
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
