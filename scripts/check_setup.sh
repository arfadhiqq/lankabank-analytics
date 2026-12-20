#!/usr/bin/env bash
# Laptop health check for the data engineering projects. Run inside Ubuntu (WSL):
#   bash scripts/check_setup.sh
ok()   { printf "  \033[32m[OK]\033[0m   %s\n" "$1"; }
miss() { printf "  \033[31m[MISS]\033[0m %s  ->  %s\n" "$1" "$2"; }
info() { printf "  \033[36m[INFO]\033[0m %s\n" "$1"; }

echo "== Machine (what WSL can see) =="
info "Ubuntu: $(lsb_release -ds 2>/dev/null)"
info "CPU threads given to WSL: $(nproc)"
info "RAM given to WSL: $(free -h | awk '/Mem:/{print $2}')   (free now: $(free -h | awk '/Mem:/{print $7}'))"
info "Swap: $(free -h | awk '/Swap:/{print $2}')"
info "Disk free in home: $(df -h ~ | awk 'NR==2{print $4}')"

echo; echo "== Tools =="
check() { if command -v "$1" >/dev/null 2>&1; then ok "$1  $($2 2>&1 | head -1)"; else miss "$1" "$3"; fi; }
check git     "git --version"            "sudo apt install -y git"
check make    "make --version"           "sudo apt install -y make"
check curl    "curl --version"           "sudo apt install -y curl"
check python3 "python3 --version"        "sudo apt install -y python3"
check uv      "uv --version"             "curl -LsSf https://astral.sh/uv/install.sh | sh"
check docker  "docker --version"         "Docker Desktop > Settings > Resources > WSL integration > enable Ubuntu"
check code    "code --version"           "install VS Code on Windows + the 'WSL' extension"
check duckdb  "duckdb --version"         "optional: curl https://install.duckdb.org | sh"
if docker compose version >/dev/null 2>&1; then ok "docker compose  $(docker compose version --short)"; else miss "docker compose" "comes with Docker Desktop"; fi

echo; echo "== Docker =="
if docker info >/dev/null 2>&1; then
  info "Docker engine memory: $(docker info --format '{{.MemTotal}}' | awk '{printf "%.1f GB", $1/1024/1024/1024}')"
  info "Docker CPUs: $(docker info --format '{{.NCPU}}')"
  info "Running containers: $(docker ps -q | wc -l)"
  docker system df
else
  miss "docker engine" "start Docker Desktop on Windows"
fi

echo; echo "== Git identity =="
[ -n "$(git config --global user.name)" ] && ok "user.name = $(git config --global user.name)" || miss "git user.name" 'git config --global user.name "Your Name"'
[ -n "$(git config --global user.email)" ] && ok "user.email = $(git config --global user.email)" || miss "git user.email" 'git config --global user.email "you@example.com"'
if ssh -o BatchMode=yes -o ConnectTimeout=5 -T git@github.com 2>&1 | grep -q "successfully authenticated"; then
  ok "GitHub SSH key works"
else
  miss "GitHub SSH" "ssh-keygen -t ed25519 -C you@example.com, then add ~/.ssh/id_ed25519.pub on GitHub"
fi

echo; echo "== Ports the projects use (should be free) =="
for p in 5433 3000 8080; do
  if (ss -ltn 2>/dev/null | grep -q ":$p "); then info "port $p is IN USE"; else ok "port $p free"; fi
done
