FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY bluesky_pr_monitor ./bluesky_pr_monitor
RUN python -m pip install --no-cache-dir '.[stream]' \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin monitor
USER 10001:10001
WORKDIR /home/monitor
ENTRYPOINT ["bluesky-pr-monitor"]
CMD ["--mcp"]
