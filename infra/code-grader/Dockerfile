# Grades code written by models with LiveCodeBench's own evaluator, at the commit the response bank used.
# The network is used only here, while building. Every grading run starts with --network none.
# The flags of a run are in src/tollgate/live/code_grader.py.

FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254 AS source
# A git commit hash fixes the content, so this cannot change under us.
ADD https://github.com/LiveCodeBench/LiveCodeBench.git#28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24 /livecodebench

FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254
COPY requirements.txt /opt/grader/requirements.txt
RUN pip install --no-cache-dir --no-deps --only-binary :all: --require-hashes -r /opt/grader/requirements.txt
COPY --from=source /livecodebench/LICENSE /opt/livecodebench/LICENSE
COPY --from=source /livecodebench/lcb_runner /opt/livecodebench/lcb_runner
COPY grade_job.py /opt/grader/grade_job.py
RUN python -m compileall -q /opt/livecodebench /opt/grader
# One thread per solution, so that the time limit means the same whatever runs next to it.
ENV PYTHONPATH=/opt/livecodebench PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
USER 10001:10001
WORKDIR /tmp
ENTRYPOINT ["python", "/opt/grader/grade_job.py"]
