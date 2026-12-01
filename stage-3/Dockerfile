FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PORT=8080
WORKDIR /srv
COPY requirements.txt constraints.txt ./
RUN pip install "webrouter[search,extract,research]>=0.12.0" -c constraints.txt \
 && pip install -r requirements.txt -c constraints.txt
COPY app/ ./app/
WORKDIR /srv/app
EXPOSE 8080
CMD ["python", "main.py"]
