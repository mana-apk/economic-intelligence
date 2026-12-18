FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 EIP_DATA_DIR=/data
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-postgres.txt && useradd --uid 10001 --create-home eip && mkdir /data && chown eip:eip /data
COPY backend ./backend
COPY public ./public
COPY src ./src
COPY scripts ./scripts
RUN python -c "import shutil; shutil.copytree('public','dist'); shutil.copytree('src','dist/src')"
USER eip
EXPOSE 8000
CMD ["uvicorn","backend.main:app","--host","0.0.0.0","--port","8000","--workers","1","--no-access-log"]
