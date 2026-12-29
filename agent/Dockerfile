# Build for arm64: AgentCore Runtime needs it and the EKS nodes are Graviton.
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY underwriting_agent.py .
RUN useradd --uid 1000 app
USER 1000
# Makes the AgentCore app listen on all interfaces, not only localhost.
ENV DOCKER_CONTAINER=1
EXPOSE 8080
CMD ["opentelemetry-instrument", "python", "underwriting_agent.py"]
