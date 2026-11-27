# Lambda image for the warehouse cycle (strata.runtime.aws.handler).
# Build for arm64 to match the function's architecture:
#   docker build --platform linux/arm64 -t strata:dev .
FROM public.ecr.aws/lambda/python:3.12 AS build
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
WORKDIR /src
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv export --frozen --no-dev --extra postgres --extra s3 --no-emit-project -o requirements.txt \
 && uv pip install --system --target /opt/deps -r requirements.txt \
 && uv pip install --system --target /opt/deps --no-deps .

FROM public.ecr.aws/lambda/python:3.12
COPY --from=build /opt/deps ${LAMBDA_TASK_ROOT}
CMD ["strata.runtime.aws.handler"]
