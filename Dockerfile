FROM public.ecr.aws/lambda/python:3.12
COPY requirements-lambda.txt .
RUN pip install --no-cache-dir -r requirements-lambda.txt
COPY api ${LAMBDA_TASK_ROOT}/api
COPY solver ${LAMBDA_TASK_ROOT}/solver
COPY sim ${LAMBDA_TASK_ROOT}/sim
COPY data ${LAMBDA_TASK_ROOT}/data
COPY web ${LAMBDA_TASK_ROOT}/web
CMD ["api.main.handler"]