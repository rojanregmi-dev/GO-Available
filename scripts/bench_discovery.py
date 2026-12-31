"""Run from the repo root with the app Python, passing the Locust executable."""

import os, socket, subprocess, sys, time
from pathlib import Path
from uuid import uuid4
from urllib.request import urlopen
import psycopg

db = "goa_bench_" + uuid4().hex
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
url = f"http://127.0.0.1:{port}"
env = dict(
    os.environ,
    PYTHON_DOTENV_DISABLED="1",
    DJANGO_DEBUG="false",
    DJANGO_SECRET_KEY=db,
    SUPABASE_URL="https://bench.invalid",
    DATABASE_URL="postgresql:///" + db,
    REDIS_URL="redis://127.0.0.1:6379/0",
    RATE_LIMIT_REDIS_URL="redis://127.0.0.1:6379/0",
    RATE_LIMIT_NAMESPACE=db,
    HTTP_IP_PER_MINUTE="30000",
)
cwd = Path(sys.argv[2] if len(sys.argv) > 2 else ".") / "services/discovery"
with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
    admin.execute("CREATE DATABASE " + db)
    try:
        subprocess.run(
            [sys.executable, "manage.py", "migrate", "--verbosity", "0"],
            cwd=cwd,
            env=env,
            check=True,
        )
        with psycopg.connect(env["DATABASE_URL"], autocommit=True) as conn:
            conn.execute("""INSERT INTO api_listing
            (id,user_id,supabase_user_id,title,mode,place,note,theme,photo,starts_at,ends_at,latitude,longitude,capacity,filled_count,created_at,updated_at,create_fingerprint)
            SELECT gen_random_uuid(),gen_random_uuid(),gen_random_uuid(),'Game','ACTIVITY','Park','','','',
            now() + (i-2000)*interval '1 second', now()+interval '1 day',
            29.88+(i%100-50)*0.002,-97.94+(((i*37)/100)%100-50)*0.002,8,0,now(),now(),''
            FROM generate_series(1,10000) i""")
            conn.execute("ANALYZE api_listing")
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "gunicorn",
                "config.wsgi:application",
                "--workers",
                "2",
                "--threads",
                "2",
                "-b",
                url[7:],
            ],
            cwd=cwd,
            env=env,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(80):
                try:
                    with urlopen(url + "/api/v1/ready", timeout=2):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Discovery failed readiness")
            import json

            with urlopen(
                url
                + "/api/v1/discovery/nearby?period=NOW&latitude=29.88&longitude=-97.94&radius_meters=5000",
                timeout=5,
            ) as sample:
                assert len(json.load(sample)) >= 20, "Empty benchmark fixture"
            subprocess.run(
                [
                    sys.argv[1],
                    "-f",
                    "scripts/locustfile.py",
                    "--headless",
                    "--only-summary",
                    "-H",
                    url,
                    "-u",
                    "8",
                    "-r",
                    "8",
                    "-t",
                    "15s",
                ],
                check=True,
            )
        finally:
            server.terminate()
            server.wait(timeout=35)
    finally:
        admin.execute("DROP DATABASE " + db + " WITH (FORCE)")
