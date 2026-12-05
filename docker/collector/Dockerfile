FROM python:3.12.7-slim-bookworm

RUN useradd --create-home --uid 10001 aklbus
WORKDIR /workspace
COPY pyproject.toml ./
COPY src ./src
RUN python -m pip install --no-cache-dir .
USER aklbus
ENTRYPOINT ["python", "-m", "aklbus.adapters.local_collector"]

