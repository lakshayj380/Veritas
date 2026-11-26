"""Short, isolated local HTTP benchmark using a synthetic empty database."""
import concurrent.futures
import json
import os
from pathlib import Path
import secrets
import socket
import statistics
import subprocess
import sys
import tempfile
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]


def benchmark(client, base, path, concurrency, seconds=5):
    end = time.perf_counter() + seconds
    def worker():
        durations, statuses = [], {}
        while time.perf_counter() < end:
            start = time.perf_counter()
            try:
                response = client.get(base + path, timeout=10)
                status = str(response.status_code)
            except httpx.HTTPError:
                status = 'network_error'
            durations.append((time.perf_counter() - start) * 1000)
            statuses[status] = statuses.get(status, 0) + 1
        return durations, statuses
    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(lambda _: worker(), range(concurrency)))
    elapsed = time.perf_counter() - started
    latencies = sorted(value for values, _ in results for value in values)
    counts = {}
    for _, statuses in results:
        for status, count in statuses.items():
            counts[status] = counts.get(status, 0) + count
    successful = counts.get('200', 0)
    return {'endpoint': path, 'concurrency': concurrency, 'elapsed_seconds': round(elapsed, 2),
            'successful_requests': successful, 'requests_per_second': round(successful / elapsed, 1),
            'status_counts': counts, 'latency_p50_ms': round(statistics.median(latencies), 1),
            'latency_p95_ms': round(latencies[max(0, int(len(latencies) * .95) - 1)], 1)}


def main():
    with tempfile.TemporaryDirectory(prefix='medshield-rps-', dir=ROOT) as temp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = os.environ.copy()
        password = secrets.token_urlsafe(24)
        env.update(MEDSHIELD_DATA_DIR=temp, MEDSHIELD_DATABASE_PROFILE='local_offline',
                   MEDSHIELD_DATABASE_URL='sqlite:///' + str(Path(temp, 'test.db')).replace('\\', '/'),
                   MEDSHIELD_SEED_DEMO='0', MEDSHIELD_DEMO_PASSWORD=password, MEDSHIELD_SANDBOX='0',
                   MEDSHIELD_MASTER_KEY='', VAULT_ADDR='', VAULT_TOKEN='', FIREBASE_PROJECT_ID='',
                   MEDSHIELD_TROCR_MODEL_DIR='', MEDSHIELD_COOKIE_SECURE='0')
        code = ('from medshield.storage.db import init_db; from medshield.seed import seed_accounts; '
                'init_db(); seed_accounts(); import uvicorn; '
                f"uvicorn.run('medshield.api.app:app', host='127.0.0.1', port={port}, log_level='warning', access_log=False)")
        server = subprocess.Popen([sys.executable, '-c', code], cwd=ROOT / 'backend', env=env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f'http://127.0.0.1:{port}'
        try:
            with httpx.Client(trust_env=False, limits=httpx.Limits(max_connections=30, max_keepalive_connections=30)) as client:
                for _ in range(200):
                    try:
                        if client.get(base + '/api/health', timeout=1).status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    if server.poll() is not None:
                        raise RuntimeError('benchmark server failed to start')
                    time.sleep(.1)
                else:
                    raise RuntimeError('benchmark server startup timed out')
                login = client.post(base + '/api/auth/login', json={'email': 'admin@citycare.demo', 'password': password})
                login.raise_for_status()
                # Warm both endpoints before recording steady-state HTTP throughput.
                for path in ('/api/health', '/api/documents/overview'):
                    client.get(base + path).raise_for_status()
                for path in ('/api/health', '/api/documents/overview'):
                    for concurrency in (1, 10):
                        print(json.dumps(benchmark(client, base, path, concurrency)), flush=True)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            # Windows can briefly retain SQLite file handles after process exit.
            time.sleep(1)


if __name__ == '__main__':
    main()
