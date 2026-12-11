#!/bin/bash
# Prepares the node for the workshop once OpenSearch is up. Safe to run on every start:
#   1. lets ml-commons run models on this node and load them from a local file;
#   2. registers the MiniLM model shipped in the image (once) and deploys it;
#   3. creates the ingest pipeline "marvel-embed", which turns text into vectors.
# Progress goes to the container log; "workshop: READY" means everything is set.
set -u

ES="http://localhost:9200"
WS=/usr/share/opensearch/workshop
MODEL_NAME="workshop-minilm"
POLL_S=3
MAX_POLLS=200
JSON=(-H 'Content-Type: application/json')

log() { echo "workshop: $*"; }
field() { sed -n "s/.*\"$1\":\"\([^\"]*\)\".*/\1/p" | head -1; }

# OpenSearch's health check address answers only once the node is up.
until curl -sf "$ES/_cluster/health?wait_for_status=yellow&timeout=5s" >/dev/null; do sleep "$POLL_S"; done
log "OpenSearch is up, preparing the model (about a minute)"

curl -sf -XPUT "$ES/_cluster/settings" "${JSON[@]}" -d '{"persistent": {
  "plugins.ml_commons.only_run_on_ml_node": false,
  "plugins.ml_commons.native_memory_threshold": 99,
  "plugins.ml_commons.allow_registering_model_via_url": true,
  "plugins.ml_commons.allow_registering_model_via_local_file": true,
  "plugins.ml_commons.model_access_control_enabled": false}}' >/dev/null \
  || { log "ERROR: could not change the ml-commons settings"; exit 1; }

find_model() {
  curl -s -XPOST "$ES/_plugins/_ml/models/_search" "${JSON[@]}" -d "{\"size\": 1, \"query\": {\"bool\": {
    \"must\": [{\"match_phrase\": {\"name\": \"$MODEL_NAME\"}}],
    \"must_not\": [{\"exists\": {\"field\": \"chunk_number\"}}]}}}" | field _id
}

wait_task() {
  local task=$1 state out
  for _ in $(seq "$MAX_POLLS"); do
    out=$(curl -s "$ES/_plugins/_ml/tasks/$task")
    state=$(echo "$out" | field state)
    case "$state" in
      COMPLETED) echo "$out"; return 0 ;;
      FAILED|COMPLETED_WITH_ERROR) log "ERROR: task $task: $out"; return 1 ;;
    esac
    sleep "$POLL_S"
  done
  log "ERROR: task $task did not finish"; return 1
}

model_id=$(find_model)
if [ -z "$model_id" ]; then
  task=$(curl -s -XPOST "$ES/_plugins/_ml/models/_register" "${JSON[@]}" --data-binary @"$WS/register.json" | field task_id)
  [ -n "$task" ] || { log "ERROR: model registration was refused"; exit 1; }
  model_id=$(wait_task "$task" | field model_id) || exit 1
  log "model registered: $model_id"
fi

# Always deploy: after a restart the saved state can still say DEPLOYED while the
# model is not loaded yet, and deploying a loaded model is harmless.
task=$(curl -s -XPOST "$ES/_plugins/_ml/models/$model_id/_deploy" | field task_id)
wait_task "$task" >/dev/null || exit 1

# A finished deploy task does not always mean the model answers yet (after a
# restart ml-commons also redeploys on its own), so wait until it really embeds.
ready=""
for _ in $(seq "$MAX_POLLS"); do
  if curl -s -XPOST "$ES/_plugins/_ml/_predict/text_embedding/$model_id" "${JSON[@]}" \
       -d '{"text_docs": ["hello"], "target_response": ["sentence_embedding"]}' | grep -q '"data"'; then
    ready=yes; break
  fi
  sleep "$POLL_S"
done
[ -n "$ready" ] || { log "ERROR: the model was deployed but does not answer"; exit 1; }
log "model deployed and answering: $model_id"

sed "s/MODEL_ID/$model_id/" "$WS/marvel-embed.json" \
  | curl -sf -XPUT "$ES/_ingest/pipeline/marvel-embed" "${JSON[@]}" --data-binary @- >/dev/null \
  || { log "ERROR: could not create the marvel-embed pipeline"; exit 1; }
log "ingest pipeline marvel-embed ready"

# Typed-question search. Agents run inside OpenSearch: one tool turns the question
# into a vector, the next runs knn (or infino_hybrid) with it. ml-commons tools only
# call "remote" models, so a connector points a remote model at this node's own
# _predict for MiniLM.
curl -sf -XPUT "$ES/_cluster/settings" "${JSON[@]}" -d '{"persistent": {
  "plugins.ml_commons.trusted_connector_endpoints_regex": ["^http://localhost:9200/.*$"],
  "plugins.ml_commons.connector.private_ip_enabled": true,
  "plugins.ml_commons.agent_framework_enabled": true}}' >/dev/null \
  || { log "ERROR: could not change the agent settings"; exit 1; }

find_by_name() {  # $1: connectors | models | agents, $2: name
  curl -s -XPOST "$ES/_plugins/_ml/$1/_search" "${JSON[@]}" -d "{\"size\": 1, \"query\": {\"bool\": {
    \"must\": [{\"term\": {\"name.keyword\": \"$2\"}}],
    \"must_not\": [{\"exists\": {\"field\": \"chunk_number\"}}]}}}" | field _id
}

ask_model=$(find_by_name models workshop-ask-embed)
if [ -z "$ask_model" ]; then
  connector=$(sed "s/MODEL_ID/$model_id/" "$WS/ask-connector.json" \
    | curl -s -XPOST "$ES/_plugins/_ml/connectors/_create" "${JSON[@]}" --data-binary @- | field connector_id)
  [ -n "$connector" ] || { log "ERROR: could not create the question connector"; exit 1; }
  task=$(curl -s -XPOST "$ES/_plugins/_ml/models/_register" "${JSON[@]}" \
    -d "{\"name\": \"workshop-ask-embed\", \"function_name\": \"remote\", \"connector_id\": \"$connector\"}" | field task_id)
  ask_model=$(wait_task "$task" | field model_id) || exit 1
fi
task=$(curl -s -XPOST "$ES/_plugins/_ml/models/$ask_model/_deploy" | field task_id)
wait_task "$task" >/dev/null || exit 1

for kind in semantic hybrid; do
  agent=$(find_by_name agents "marvel-$kind")
  if [ -z "$agent" ]; then
    agent=$(sed "s/ASK_MODEL_ID/$ask_model/" "$WS/agent-$kind.json" \
      | curl -s -XPOST "$ES/_plugins/_ml/agents/_register" "${JSON[@]}" --data-binary @- | field agent_id)
    [ -n "$agent" ] || { log "ERROR: could not create the marvel-$kind agent"; exit 1; }
  fi
  log "agent marvel-$kind ready: $agent"
done
log "READY (model id $model_id)"
