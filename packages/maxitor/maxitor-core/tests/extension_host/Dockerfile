FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends sudo \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 24000 stand \
    && useradd --uid 24001 --gid stand --create-home serving \
    && useradd --uid 24002 --gid stand --create-home installer
COPY requirements.txt /requirements.txt
RUN python -m pip download --require-hashes --only-binary=:all: --no-deps -q -d /pins -r /requirements.txt
COPY wheels/ /pins/
RUN python -m pip install --no-index --no-deps /pins/*.whl && python -m pip check
WORKDIR /stand
CMD ["sleep", "infinity"]
