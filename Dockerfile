FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml .
COPY pdnav ./pdnav
RUN pip install --no-cache-dir .
CMD ["python","-m","pdnav","serve","--host","0.0.0.0"]
