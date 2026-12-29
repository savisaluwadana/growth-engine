#!/bin/bash
# Runs on the server, as root. setup.sh sends it there. Running it again is safe: it keeps your data and your .env.
#   vm.sh install <storage>   puts the newest code in place, builds and starts everything
#   vm.sh join                prints the link with which you add this server to your Tailscale network
#   vm.sh open                gives your screens a private https address, and prints it
set -euo pipefail
HOME_DIR=/opt/growth-engine
export DEBIAN_FRONTEND=noninteractive HOME=/root

put() { # name value: sets one line in .env
  local file=$HOME_DIR/.env
  if grep -q "^$1=" "$file"; then sed -i "s|^$1=.*|$1=$2|" "$file"; else echo "$1=$2" >> "$file"; fi
}

get() { # storage: downloads the code that setup.sh sent
  local pass
  pass=$(curl -fsS -H Metadata:true 'http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://storage.azure.com/' | python3 -c 'import json, sys; print(json.load(sys.stdin)["access_token"])') || return 1
  curl -fsS -H "Authorization: Bearer $pass" -H 'x-ms-version: 2023-11-03' -o /tmp/code.tar.gz "https://$1.blob.core.windows.net/code/growth-engine.tar.gz"
}

case "${1:-}" in
install)
  storage=$2
  if ! command -v docker > /dev/null || ! docker compose version > /dev/null 2>&1; then
    apt-get update -q > /dev/null
    apt-get install -yq docker.io docker-compose-v2 docker-buildx iptables curl > /dev/null
  fi
  usermod -aG docker growth
  command -v tailscale > /dev/null || curl -fsSL https://tailscale.com/install.sh | sh > /dev/null 2>&1
  # A little room for the moment when images are built.
  if [ ! -f /swapfile ]; then fallocate -l 4G /swapfile; chmod 600 /swapfile; mkswap /swapfile > /dev/null; swapon /swapfile; echo '/swapfile none swap sw 0 0' >> /etc/fstab; fi

  # A new server needs a few minutes until Azure lets it read its own storage.
  for try in $(seq 30); do [ "$try" = 1 ] || sleep 15; get "$storage" && break; done
  [ -s /tmp/code.tar.gz ]
  mkdir -p $HOME_DIR
  # Your own brand files stay as they are.
  keep=(); [ -d $HOME_DIR/brands ] && keep=(--anchored --exclude=brands)
  tar -xzf /tmp/code.tar.gz -C $HOME_DIR "${keep[@]}"
  rm /tmp/code.tar.gz
  chown -R growth:growth $HOME_DIR
  cd $HOME_DIR
  sudo -H -u growth python3 ge.py init
  put AZURE_STORAGE "$storage"
  sudo -H -u growth docker compose up -d --build --remove-orphans --quiet-pull 2>&1 | tail -n 15
  cp deploy/azure/growth-keeper.service /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable -q growth-keeper
  systemctl restart growth-keeper
  for _ in $(seq 60); do curl -fs http://127.0.0.1:8090/health > /dev/null && break; sleep 5; done
  curl -fsS http://127.0.0.1:8090/health > /dev/null
  docker image prune -f > /dev/null
  echo GE_INSTALLED
  ;;
join)
  if tailscale status > /dev/null 2>&1; then echo GE_JOINED; exit 0; fi
  nohup tailscale up --hostname=growth-engine --ssh > /tmp/join.log 2>&1 &
  for _ in $(seq 30); do grep -qo 'https://login.tailscale.com/[^ ]*' /tmp/join.log && break; sleep 1; done
  echo "GE_JOIN=$(grep -o 'https://login.tailscale.com/[^ ]*' /tmp/join.log | head -n 1)"
  ;;
open)
  tailscale status > /dev/null 2>&1 || { echo GE_NOT_JOINED; exit 0; }
  name=$(tailscale status --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
  for pair in 443:8090 8443:4007 9443:3020; do
    if ! timeout 60 tailscale serve --bg --https="${pair%:*}" "http://127.0.0.1:${pair#*:}" > /tmp/serve.log 2>&1; then
      echo "GE_HTTPS=$(grep -o 'https://login.tailscale.com/[^ ]*' /tmp/serve.log | head -n 1)"
      exit 0
    fi
  done
  put ADDRESS "https://$name"
  put ON_DEMAND true  # only now, so it does not switch off while you are still setting it up
  put POSTIZ_ADDRESS "https://$name:8443"
  put TWENTY_ADDRESS "https://$name:9443"
  cd $HOME_DIR
  # The hub reads .env again, and Postiz gets its new address.
  sudo -H -u growth docker compose up -d --force-recreate hub postiz 2>&1 | tail -n 3
  systemctl restart growth-keeper
  echo "GE_ADDRESS=https://$name"
  ;;
*) echo "Use install, join or open."; exit 1 ;;
esac
