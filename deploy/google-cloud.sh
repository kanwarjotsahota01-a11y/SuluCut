#!/usr/bin/env bash
# SuluCut on your own Google Cloud server: always on, its own https link, private to you and the friends you add.
#
# Open https://shell.cloud.google.com (signed in with your Google account), paste this line and press Enter:
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/kanwarjotsahota01-a11y/SuluCut/main/deploy/google-cloud.sh)
#
# The first time it sets the server up (it shows the price and waits for your "yes" before anything costs money).
# Run the same line again any time for: your link, adding friends, updating now, pausing, or deleting it all.
set -uo pipefail

REPO="${SULUCUT_REPO:-https://github.com/kanwarjotsahota01-a11y/SuluCut.git}"
NAME="sulucut"
ZONE="${SULUCUT_ZONE:-us-central1-a}"
REGION="${ZONE%-*}"
DISK_GB=50

say() { printf '\n'; printf '  %s\n' "$@"; }
die() { printf '\n  %s\n\n' "$@" >&2; exit 1; }
ask() { local a; read -rp "  $1 " a; printf '%s' "$a"; }

command -v gcloud >/dev/null 2>&1 || die "Run this in Google Cloud Shell: open https://shell.cloud.google.com and paste the line again."

# ------------------------------------------------------------------ which project
PROJECT="${SULUCUT_PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
[ "$PROJECT" = "(unset)" ] && PROJECT=""
if [ -n "$PROJECT" ] && [ -z "${SULUCUT_PROJECT:-}" ]; then
  other="$(ask "Google Cloud project: $PROJECT. Press Enter to use it, or type another project's name:")"
  [ -n "$other" ] && PROJECT="$other"
fi
if [ -z "$PROJECT" ] || ! gcloud projects describe "$PROJECT" >/dev/null 2>&1; then
  say "Your Google Cloud projects:"
  gcloud projects list --format="value(projectId)" 2>/dev/null | sed 's/^/     /'
  [ -n "$PROJECT" ] || PROJECT="$(ask "Type the project to put SuluCut in (or a new name, like sulucut-$RANDOM):")"
  [ -n "$PROJECT" ] || die "No project chosen."
  if ! gcloud projects describe "$PROJECT" >/dev/null 2>&1; then
    gcloud projects create "$PROJECT" --name="SuluCut" || die "That project couldn't be made. Pick another name (small letters, numbers and dashes)."
  fi
fi
gcloud config set project "$PROJECT" >/dev/null 2>&1
say "Project: $PROJECT"

billing="$(gcloud billing projects describe "$PROJECT" --format='value(billingEnabled)' 2>/dev/null || true)"
if [ "$billing" = "False" ]; then
  die "Billing is off for the project $PROJECT, and Google needs it on to run a server." \
      "Turn it on here (new Google Cloud accounts get the free trial: \$300 to use in 90 days):" \
      "   https://console.cloud.google.com/billing/linkedaccount?project=$PROJECT" \
      "Then paste the same line again."
fi

ssh_to() {    # run a command on the server, with a keyboard if it asks something
  mkdir -p ~/.ssh
  [ -f ~/.ssh/google_compute_engine ] || ssh-keygen -q -t rsa -N "" -f ~/.ssh/google_compute_engine
  gcloud compute ssh "$NAME" --zone "$ZONE" --quiet --command "$1" -- -t 2>/dev/null
}
link_of() {
  local ip; ip="$(gcloud compute addresses describe "$NAME-ip" --region "$REGION" --format='value(address)' 2>/dev/null)"
  [ -n "$ip" ] && printf 'https://%s.sslip.io' "${ip//./-}"
}
APP="cd /opt/sulucut && sudo docker compose exec app python -m studio.online"

# ------------------------------------------------------------------ already set up: what to do now
if gcloud compute instances describe "$NAME" --zone "$ZONE" >/dev/null 2>&1; then
  state="$(gcloud compute instances describe "$NAME" --zone "$ZONE" --format='value(status)')"
  LINK="$(link_of)"
  say "Your SuluCut: $LINK   (the server is ${state,,})"
  printf '\n   1  Add or remove a friend, or change my email or password\n   2  Update SuluCut now (it also updates by itself every 30 minutes)\n   3  Pause the server (stops most of the cost; your videos stay)\n   4  Start it again\n   5  Delete everything (the server, its videos and clips)\n   6  Close\n'
  case "$(ask "Type a number and press Enter:")" in
    1) ssh_to "$APP" ;;
    2) ssh_to "sudo /usr/local/bin/sulucut-update now" && say "Updated. Open $LINK" ;;
    3) gcloud compute instances stop "$NAME" --zone "$ZONE" && say "Paused. The disk and the address still cost about \$9 a month. Choose 4 to start it again." ;;
    4) gcloud compute instances start "$NAME" --zone "$ZONE" && say "Starting. In two minutes open $LINK" ;;
    5) if [ "$(ask "This deletes the server with every video and clip on it. Type DELETE to go on:")" = "DELETE" ]; then
         gcloud compute instances delete "$NAME" --zone "$ZONE" --quiet
         gcloud compute addresses delete "$NAME-ip" --region "$REGION" --quiet
         gcloud compute firewall-rules delete "$NAME-web" --quiet
         say "Deleted. Nothing of SuluCut is left in $PROJECT, so it costs nothing any more."
       else say "Nothing was deleted."; fi ;;
  esac
  echo; exit 0
fi

# ------------------------------------------------------------------ a new server: the price first
say "SuluCut on Google Cloud: a server of your own, always on, with its own https link." \
    "Only you and the friends you add can sign in."
printf '\n  Which size?\n\n   1  Standard: 2 processors, 8 GB memory. About $49 a month. Best: all languages, live streams.\n   2  Small: 2 shared processors, 4 GB memory. About $25 a month. English, a few videos a day.\n'
case "$(ask "Type 1 or 2 and press Enter:")" in
  2) TYPE="e2-medium"; COMPUTE=25 ;;
  *) TYPE="e2-standard-2"; COMPUTE=49 ;;
esac
TOTAL=$((COMPUTE + 9))
say "What it costs, from Google's prices (in $REGION):" \
    "   the server ($TYPE)" "      about \$$COMPUTE a month" \
    "   a ${DISK_GB} GB disk for videos" "      about \$5 a month" \
    "   its fixed internet address" "      about \$4 a month" \
    "   watching clips online" "      the first 1 GB a month is free, then about \$0.12 a GB" \
    "   Together: about \$$TOTAL a month, charged by Google to the billing account of $PROJECT." \
    "" \
    "With Google's free trial (new accounts: \$300 for 90 days) the first 90 days cost nothing, and Google" \
    "doesn't charge your card unless you upgrade to a paid account. Pause or delete it any time by pasting the line again."
[ "$(ask "Type yes to create it:")" = "yes" ] || die "Nothing was created."

say "Turning on Google's server service for $PROJECT (a minute)..."
gcloud services enable compute.googleapis.com || die "Google didn't turn it on. Check billing is on for $PROJECT, then try again."

if ! gcloud compute firewall-rules describe "$NAME-web" >/dev/null 2>&1; then
  gcloud compute firewall-rules create "$NAME-web" --allow=tcp:80,tcp:443 --target-tags="$NAME-web" \
    --description="SuluCut: the website (https)" >/dev/null || die "The firewall rule couldn't be made."
fi
gcloud compute addresses describe "$NAME-ip" --region "$REGION" >/dev/null 2>&1 \
  || gcloud compute addresses create "$NAME-ip" --region "$REGION" >/dev/null || die "The address couldn't be reserved."
IP="$(gcloud compute addresses describe "$NAME-ip" --region "$REGION" --format='value(address)')"
LINK="https://${IP//./-}.sslip.io"

BOOT="$(mktemp)"
cat > "$BOOT" <<'BOOTSCRIPT'
#!/bin/bash
# Runs on the server at every start: installs Docker and SuluCut the first time, then starts it.
exec >>/var/log/sulucut-setup.log 2>&1
set -x
meta() { curl -fs -H Metadata-Flavor:Google "http://metadata.google.internal/computeMetadata/v1/instance/$1"; }
if ! command -v docker >/dev/null; then curl -fsSL https://get.docker.com | sh; fi
command -v git >/dev/null || { apt-get update && apt-get install -y git; }
if [ ! -f /swapfile ]; then
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile && echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
swapon -a
[ -d /opt/sulucut/.git ] || git clone "$(meta attributes/sulucut-repo)" /opt/sulucut
cd /opt/sulucut || exit 1
if [ ! -f .env ]; then
  IP="$(meta network-interfaces/0/access-configs/0/external-ip)"
  umask 077
  cat > .env <<ENV
# Made by deploy/google-cloud.sh. Your AI key goes in from the website: Settings, AI.
SULUCUT_DOMAIN=${IP//./-}.sslip.io
POSTGRES_PASSWORD=$(openssl rand -hex 24)
COMPOSE_PROFILES=own-https,recorder
SULUCUT_RECORDER=1
SULUCUT_ACCOUNTS=1
SULUCUT_PRIVATE=1
SULUCUT_SELF_UPDATING=1
ENV
fi
mkdir -p secrets
cat > /usr/local/bin/sulucut-update <<'UPDATE'
#!/bin/bash
# The newest SuluCut from GitHub, every 30 minutes (and "sulucut-update now" by hand). Live recordings carry on:
# they run in their own container, which is left alone.
cd /opt/sulucut || exit 0
git fetch -q origin main || exit 0
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ] || [ "${1:-}" = "now" ]; then
  git merge -q --ff-only origin/main || git reset -q --hard origin/main
  docker compose build app && docker compose up -d --no-deps app caddy && docker image prune -f >/dev/null
fi
UPDATE
chmod +x /usr/local/bin/sulucut-update
cat > /etc/systemd/system/sulucut-update.service <<'UNIT'
[Unit]
Description=Update SuluCut
[Service]
Type=oneshot
ExecStart=/usr/local/bin/sulucut-update
UNIT
cat > /etc/systemd/system/sulucut-update.timer <<'UNIT'
[Unit]
Description=Update SuluCut every 30 minutes
[Timer]
OnBootSec=10min
OnUnitActiveSec=30min
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now sulucut-update.timer
docker compose build app && docker compose up -d
BOOTSCRIPT

say "Creating your server..."
gcloud compute instances create "$NAME" --zone "$ZONE" --machine-type "$TYPE" \
  --image-family=debian-12 --image-project=debian-cloud --boot-disk-size="${DISK_GB}GB" --boot-disk-type=pd-balanced \
  --address="$IP" --tags="$NAME-web" \
  --metadata="sulucut-repo=$REPO" --metadata-from-file="startup-script=$BOOT" >/dev/null \
  || die "The server couldn't be created. Run the line again to try once more."
rm -f "$BOOT"

say "Setting SuluCut up on it: Docker, SuluCut, the speech model. This takes about 10 minutes..."
for _ in $(seq 1 120); do
  if curl -fsS --max-time 5 "$LINK/healthz" >/dev/null 2>&1; then break; fi
  printf '.'; sleep 10
done
echo
curl -fsS --max-time 5 "$LINK/healthz" >/dev/null 2>&1 \
  || die "It is taking longer than usual. Wait 10 minutes, then paste the line again and choose 1."

say "Now choose how YOU sign in to your SuluCut."
for _ in 1 2 3 4 5 6; do
  ssh_to "$APP owner" && break
  sleep 15
done

say "============================================================" \
    " Your SuluCut is online, always:" \
    "" \
    "    $LINK" \
    "" \
    " Sign in with the email and password you just chose." \
    " Then open Settings, AI and add your AI key." \
    " Add friends: paste the same line again and choose 1." \
    " It updates itself from GitHub every 30 minutes." \
    "============================================================"
echo
