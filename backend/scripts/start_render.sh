#!/usr/bin/env bash
set -euo pipefail

port=${PORT:-10000}
if [[ ! $port =~ ^[1-9][0-9]{0,4}$ ]] ||
   (( port < 1024 || port > 65535 || port == 8000 )); then
    echo "PORT must be an unprivileged TCP port other than 8000." >&2
    exit 1
fi

runtime_dir=$(mktemp -d)
api_pid=''
nginx_pid=''
cleanup() {
    for pid in "$nginx_pid" "$api_pid"; do
        if [[ -n $pid ]]; then kill -TERM "$pid" 2>/dev/null || true; fi
    done
    wait || true
    rm -rf -- "$runtime_dir"
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

# Reuse the local proxy and SPA fallback. Keep API redirects relative to Render.
sed -e "s/listen 8080;/listen 0.0.0.0:$port;/" \
    -e '/^[[:space:]]*location \/api\/ {/i\
    location = /api { absolute_redirect off; return 307 /api/docs; }\
    location = /api/ { absolute_redirect off; return 307 /api/docs; }
' \
    -e 's|proxy_pass http://api:8000/;|proxy_pass http://127.0.0.1:8000/; proxy_set_header Host $http_host; proxy_set_header X-Forwarded-Proto $public_scheme;|' \
    /etc/nginx/synaplogix-server.conf > "$runtime_dir/server.conf"
cat > "$runtime_dir/nginx.conf" <<EOF
daemon off;
worker_processes 1;
pid $runtime_dir/nginx.pid;
error_log stderr;
events {}
http {
    include /etc/nginx/mime.types;
    map \$http_x_forwarded_proto \$public_scheme {
        default \$scheme;
        http http;
        https https;
    }
    access_log /dev/stdout;
    client_body_temp_path $runtime_dir/client_body;
    proxy_temp_path $runtime_dir/proxy;
    fastcgi_temp_path $runtime_dir/fastcgi;
    uwsgi_temp_path $runtime_dir/uwsgi;
    scgi_temp_path $runtime_dir/scgi;
    include $runtime_dir/server.conf;
}
EOF

# The demo is public: keep at most two optimizations pending on the single
# worker unless the service sets its own limit.
export MAX_ACTIVE_RUNS=${MAX_ACTIVE_RUNS:-2}

# The deployed database is provisioned and migrated separately.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --root-path /api &
api_pid=$!

# Uvicorn binds after application startup. Open the public port only then.
deadline=$(( SECONDS + 60 ))
until ( : >/dev/tcp/127.0.0.1/8000 ) 2>/dev/null; do
    if ! kill -0 "$api_pid" 2>/dev/null || (( SECONDS >= deadline )); then
        echo "Uvicorn did not become ready before starting Nginx." >&2
        exit 1
    fi
    sleep 0.2
done

nginx -c "$runtime_dir/nginx.conf" &
nginx_pid=$!

status=0
wait -n "$api_pid" "$nginx_pid" || status=$?
echo "Nginx or Uvicorn exited (status $status)." >&2
exit "$(( status == 0 ? 1 : status ))"
