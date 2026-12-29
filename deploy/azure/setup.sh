#!/bin/bash
# Puts Growth Engine on one Azure server that is only on when you need it. Run it in this folder's project, in Azure Cloud Shell or on your Mac:
#   bash deploy/azure/setup.sh          the first time, and again to finish a setup that stopped halfway
#   bash deploy/azure/setup.sh update   sends newer code to the server
#   bash deploy/azure/setup.sh remove   deletes the server and everything on it
# It finds a region and a size that your subscription allows. To choose yourself:  REGION=southeastasia SIZE=Standard_B2as_v2 bash deploy/azure/setup.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
GROUP=${GROUP:-growth-engine} REGION=${REGION:-} SIZE=${SIZE:-}
# Close to Sri Lanka first. Every size here has 2 processors and 8 GB of memory, the cheapest first.
REGIONS="centralindia southindia southeastasia malaysiawest indonesiacentral uaenorth eastasia japaneast koreacentral australiaeast"
SIZES="Standard_B2ms Standard_B2as_v2 Standard_B2s_v2 Standard_D2as_v5 Standard_D2s_v5 Standard_D2as_v4 Standard_D2s_v4 Standard_D2s_v3"
NAME=growth-engine

say() { printf '\n%s\n' "$*"; }
stop() { printf '\n%s\n' "$*" >&2; exit 1; }
ask() { local answer; read -r -p "$1 " answer; [ "$answer" = "$2" ]; }
state() { az vm get-instance-view -g "$GROUP" -n $NAME --query "instanceView.statuses[?starts_with(code, 'PowerState/')].code | [0]" -o tsv 2> /dev/null || true; }
storage() { az storage account list -g "$GROUP" --query "[?starts_with(name, 'growth')].name | [0]" -o tsv; }

on_server() { # runs vm.sh there and gives back what it said
  local said
  said=$(az vm run-command invoke -g "$GROUP" -n $NAME --command-id RunShellScript --scripts @deploy/azure/vm.sh --parameters "$@" --query 'value[0].message' -o tsv) || stop "Azure could not reach the server. Run this again in a few minutes."
  printf '%s' "$said"
}
wanted() { sed -n "s/^$1=//p" <<< "$2" | head -n 1; }

choose() { # finds a region that your subscription allows, and a size that is available there
  local allowed region size offered places=""
  allowed=$(az policy assignment list --query "[?parameters.listOfAllowedLocations.value!=null].parameters.listOfAllowedLocations.value[]" -o tsv 2> /dev/null | tr -d ' \r' | tr '[:upper:]' '[:lower:]' | sort -u || true)
  if [ -n "$REGION" ]; then places=$REGION
  elif [ -z "$allowed" ]; then places="centralindia southeastasia"
  else
    for region in $REGIONS; do grep -qx "$region" <<< "$allowed" && places="$places $region"; done
    for region in $allowed; do grep -qw "$region" <<< "$places" || places="$places $region"; done
    say "Your subscription allows these regions: $(tr '\n' ' ' <<< "$allowed")"
  fi
  for region in $places; do
    say "Looking for a server in $region. This takes a minute."
    offered=$(az vm list-skus -l "$region" --resource-type virtualMachines --query "[?!(restrictions[?type=='Location'])].name" -o tsv 2> /dev/null | tr -d '\r' || true)
    for size in ${SIZE:-$SIZES}; do
      if grep -qx "$size" <<< "$offered"; then REGION=$region SIZE=$size; return; fi
    done
  done
  stop "No fitting server is available for your subscription right now, in: $places
Try again later, or choose one yourself: REGION=... SIZE=... bash deploy/azure/setup.sh"
}

command -v az > /dev/null || stop "The Azure command line is missing. Open https://shell.azure.com, or on a Mac: brew install azure-cli"
az account show > /dev/null 2>&1 || az login > /dev/null
git rev-parse HEAD > /dev/null 2>&1 || stop "Run this inside the growth-engine folder that you cloned from GitHub."

if [ "${1:-}" = remove ]; then
  say "This deletes the server, your ideas, your calendar and the daily copies in the Azure group \"$GROUP\"."
  ask "Type the word delete to go on:" delete || stop "Nothing was deleted."
  az group delete -n "$GROUP" --yes
  exit 0
fi

if [ -z "$(state)" ]; then
  [ "${1:-}" = update ] && stop "There is no server yet. Run this without the word update."
  choose
  old=$(az group show -n "$GROUP" --query location -o tsv 2> /dev/null || true)
  if [ -n "$old" ] && [ "$old" != "$REGION" ]; then
    say "An earlier try left the group \"$GROUP\" in $old. It has no server in it, and must go before a new start in $REGION."
    ask "Type the word delete to remove it:" delete || stop "Nothing was changed."
    az group delete -n "$GROUP" --yes
  fi
  say "This makes one server ($SIZE in $REGION) in your subscription \"$(az account show --query name -o tsv)\". It costs money while it is on, and a little for its disk and address while it is off."
  ask "Type yes to go on:" yes || stop "Nothing was made."
  say "1 of 4. Making the server. This takes about 5 minutes."
  for part in Microsoft.Compute Microsoft.Network Microsoft.Storage Microsoft.Logic Microsoft.DevTestLab; do az provider register -n $part --wait > /dev/null; done
  az group create -n "$GROUP" -l "$REGION" > /dev/null
  # Azure wants a key to make a server. Nothing on the internet can use it, because the server accepts no connections from there.
  key=$HOME/.ssh/growth-engine
  [ -f "$key" ] || { mkdir -p "$HOME/.ssh"; ssh-keygen -q -t ed25519 -N '' -C growth-engine -f "$key"; }
  az deployment group create -g "$GROUP" -n growth-engine -f deploy/azure/main.bicep -p vmSize="$SIZE" sshPublicKey="$(cat "$key.pub")" > /dev/null \
    || stop "Azure could not make everything. If it speaks about a quota, look at Subscriptions > Usage + quotas in the Azure portal.
If it speaks about roles, your account must be Owner of the subscription."
fi

if [ "$(state)" != PowerState/running ]; then
  say "Starting the server."
  az vm start -g "$GROUP" -n $NAME
fi

say "2 of 4. Sending the code and building. The first time takes 15 to 30 minutes, because it downloads a lot.
Cloud Shell closes when you do nothing for 20 minutes, so press a key now and then. If it closes, run the same command again."
account=$(storage)
code=$(mktemp -d)/growth-engine.tar.gz
git archive --format=tar.gz -o "$code" HEAD
az storage blob upload --account-name "$account" --auth-mode key -c code -n growth-engine.tar.gz -f "$code" --overwrite --only-show-errors > /dev/null
rm "$code"
said=$(on_server install "$account")
grep -q GE_INSTALLED <<< "$said" || stop "The server could not finish. It said:
$said"
[ "${1:-}" = update ] && { say "The server has the newest code."; exit 0; }

say "3 of 4. Your private connection."
said=$(on_server join)
if ! grep -q GE_JOINED <<< "$said"; then
  link=$(wanted GE_JOIN "$said")
  [ -n "$link" ] || stop "Tailscale gave no link. Run this again."
  say "Open this link, sign in to Tailscale (free for yourself) and accept the server:
  $link
Also install Tailscale on your Mac and your phone, with the same account: https://tailscale.com/download"
  read -r -p "Press Enter when you have done this. " _
fi

while true; do
  said=$(on_server open)
  address=$(wanted GE_ADDRESS "$said")
  [ -n "$address" ] && break
  if grep -q GE_NOT_JOINED <<< "$said"; then
    say "The server is not in your Tailscale network yet. Open the link above first."
  else
    say "Tailscale must allow private https addresses. Switch on MagicDNS and HTTPS Certificates here:
  $(wanted GE_HTTPS "$said")
  https://login.tailscale.com/admin/dns"
  fi
  read -r -p "Press Enter to try again. " _
done

say "4 of 4. Your start link."
id=$(az vm show -g "$GROUP" -n $NAME --query id -o tsv)
az tag update --resource-id "$id" --operation Merge --tags address="$address" > /dev/null
flow=$(az resource show -g "$GROUP" -n $NAME-start --resource-type Microsoft.Logic/workflows --query id -o tsv)
start=$(az rest --method post --url "https://management.azure.com$flow/triggers/open/listCallbackUrl?api-version=2019-05-01" --query value -o tsv)
password=$(az vm run-command invoke -g "$GROUP" -n $NAME --command-id RunShellScript --scripts "sed -n 's/^DASHBOARD_KEY=/KEY=/p' /opt/growth-engine/.env" --query 'value[0].message' -o tsv | sed -n 's/^KEY=//p')

say "Done.

Your screens:    $address
Postiz:          $address:8443
Password:        $password
Start link:      $start

Save the last two in a password manager, and put the start link on your phone's Home Screen. Whoever has the link can start the server, but cannot open it.
In Tailscale, open the menu of growth-engine and choose Disable key expiry, or it leaves your network after some months.
The server now switches itself off when you do nothing for 20 minutes. Next: docs/azure.md"
