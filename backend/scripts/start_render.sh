#!/usr/bin/env bash
set -euo pipefail

port=${PORT:-10000}
if [[ ! $port =~ ^[1-9][0-9]{0,4}$ ]] ||
   (( port < 1024 || port > 65535 || port == 8000 )); then
    echo "PORT must be an unprivileged TCP port other than 8000." >&2
    exit 1
fi

# Render mounts this file at runtime. Never start the public proxy without it.
demo_credentials=/etc/secrets/synaplogix-demo.htpasswd
if [[ ! -f $demo_credentials || ! -r $demo_credentials ]] ||
    [[ $(awk 'END { print NR }' "$demo_credentials") != 1 ]] ||
    ! LC_ALL=C grep -Eq '^demo:\$2[aby]\$[0-9]{2}\$[./A-Za-z0-9]{53}$' "$demo_credentials"; then
    echo "Missing or invalid Render demo credential file." >&2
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

# Reuse the local proxy and SPA fallback. The API root generates the relative
# docs redirect after Nginx has authenticated the request.
sed -e "s/listen 8080;/listen 0.0.0.0:$port;/" \
    -e "/^server {/a\    include $runtime_dir/access.conf;" \
    -e 's|proxy_pass http://api:8000/;|proxy_pass http://127.0.0.1:8000/; proxy_set_header Host $http_host; proxy_set_header X-Forwarded-Proto $public_scheme; proxy_set_header Authorization "";|' \
    /etc/nginx/synaplogix-server.conf > "$runtime_dir/server.conf"
cat > "$runtime_dir/access.conf" <<EOF
auth_basic "SynapLogix demo";
auth_basic_user_file $demo_credentials;

location = /api/live {
    auth_basic off;
    proxy_pass http://127.0.0.1:8000/live;
    proxy_set_header Authorization "";
}

location = /api {
    proxy_pass http://127.0.0.1:8000/;
    proxy_set_header Authorization "";
}

location = /api/ {
    proxy_pass http://127.0.0.1:8000/;
    proxy_set_header Authorization "";
}
EOF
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
