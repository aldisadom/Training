FROM python:3.15.3-slim
WORKDIR /app
COPY *.py ./
COPY www ./www
USER www-data
CMD ["python", "-B", "server.py"]
