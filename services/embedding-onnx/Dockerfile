# syntax=docker/dockerfile:1
FROM python:3.12-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --only-binary=:all: onnxruntime==1.31.0 numpy==2.4.4 tokenizers==0.23.3
COPY server.py bge.sha256 /app/
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/bin/sh", "-ec", "sha256sum --strict --check /app/bge.sha256; exec python -B /app/server.py \"$@\"", "embedding-onnx"]

FROM runtime AS bundled
USER root
ARG HF_ENDPOINT=https://huggingface.co
ADD --checksum=sha256:b9837c19ce154ff0726d398ee77abbc03a7faf0476c6f93016c84e531be7ebb5 ${HF_ENDPOINT}/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781/onnx/model_int8.onnx /opt/bge/model_int8.onnx
ADD --checksum=sha256:48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26 ${HF_ENDPOINT}/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781/tokenizer.json /opt/bge/tokenizer.json
RUN chmod 0444 /opt/bge/model_int8.onnx /opt/bge/tokenizer.json
USER 65532:65532
