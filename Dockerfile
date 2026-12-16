FROM python:3.12-slim
WORKDIR /work
RUN pip install --no-cache-dir pytest
COPY . /work
CMD ["python", "-m", "pytest", "-q"]
