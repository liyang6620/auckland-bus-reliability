FROM apache/spark:3.5.3-scala2.12-java17-python3-ubuntu

USER root
WORKDIR /workspace
COPY pyproject.toml ./
COPY src ./src
COPY scripts/local_available_now.py ./scripts/local_available_now.py
COPY scripts/local_events_available_now.py ./scripts/local_events_available_now.py
COPY scripts/materialize_event_window.py ./scripts/materialize_event_window.py
COPY pipelines/publish_ready.py ./pipelines/publish_ready.py
RUN python3 -m pip install --no-cache-dir .
USER 185
ENTRYPOINT []

