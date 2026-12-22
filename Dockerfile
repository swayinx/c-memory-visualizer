FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    gdb \
    bubblewrap \
    libc6-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

# Precompile tracer runtime objects for fast first request
RUN gcc -c -g -O2 -fPIC server/tracer_runtime.c -o server/tracer_runtime_c.o \
 && g++ -c -g -O2 -fPIC -std=c++17 server/tracer_runtime.cpp -o server/tracer_runtime_cpp.o

EXPOSE 3000

CMD ["python3", "server/runner_server.py", "--host", "0.0.0.0", "--port", "3000"]
