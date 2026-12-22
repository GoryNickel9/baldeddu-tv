#!/usr/bin/env bash
# Publish the two local images that passed deploy/homelab/smoke.sh.
set -euo pipefail
[[ $GITHUB_REPOSITORY == GoryNickel9/baldeddu-tv && $REV =~ ^[0-9a-f]{40}$ ]]
server=ghcr.io/gorynickel9/baldeddu-tv
images=("$server" "$server-web")

# GHCR can report "unknown blob" even after the last layer was uploaded.
# Retry the same image on the same runner so uploaded layers can be reused.
retry() {
  local delay
  for delay in 5 10 20 40 80; do
    if "$@"; then return 0; fi
    echo "::warning::Failed: $*. Retrying in ${delay}s." >&2
    sleep "$delay"
  done
  "$@"
}

remote_digest() {
  local digest
  digest=$(docker buildx imagetools inspect "$1" | awk '$1 == "Digest:" {print $2}') || return 1
  [[ $digest =~ ^sha256:[0-9a-f]{64}$ ]] || return 1
  printf '%s\n' "$digest"
}

promote() {
  local image=$1 digest=$2
  # A newer push can arrive during an upload or a retry.
  [[ $(gh api "repos/$GITHUB_REPOSITORY/git/ref/heads/main" --jq .object.sha) == "$REV" ]] || return 1
  docker buildx imagetools create --prefer-index=false -t "$image:latest" "$image@$digest" || return 1
  [[ $(remote_digest "$image:latest") == "$digest" ]]
}

docker tag "local/server:$REV" "$server:$REV"
docker tag "local/web:$REV" "$server-web:$REV"
declare -A digests
for image in "${images[@]}"; do
  ref="$image:$REV"
  expected=$(docker image inspect --format '{{.Id}}' "$ref")
  retry docker push "$ref"
  digest=$(retry remote_digest "$ref")
  retry docker pull "$image@$digest"
  [[ $(docker image inspect --format '{{.Id}}' "$image@$digest") == "$expected" ]]
  digests[$image]=$digest
done

# Give WUD the verified manifests without uploading any layers a second time.
for image in "${images[@]}"; do
  retry promote "$image" "${digests[$image]}"
  echo "$image:latest = ${digests[$image]}" >> "$GITHUB_STEP_SUMMARY"
done
