# Test image mirroring the add-on runtime (see ../Dockerfile): Alpine + the same
# jinjanator / prettier / inotify-tools / gettext toolchain, plus pytest.
FROM python:3.12-alpine

RUN apk add --no-cache bash inotify-tools gettext nodejs npm \
  && npm install -g prettier

COPY requirements.txt /tmp/requirements.txt
COPY tests/requirements.txt /tmp/test-requirements.txt
RUN pip3 install --no-cache-dir -r /tmp/requirements.txt -r /tmp/test-requirements.txt

WORKDIR /app
