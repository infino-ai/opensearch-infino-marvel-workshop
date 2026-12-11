# Building the workshop image

The image is the [opensearch-infino](https://github.com/infino-ai/opensearch-infino) image plus:

- `model/`: the MiniLM model from OpenSearch's model repository
  (`https://artifacts.opensearch.org/models/ml-models/huggingface/sentence-transformers/all-MiniLM-L6-v2/1.0.2/torch_script/`,
  the `.zip` and `config.json`);
- `djl/amd64/` and `djl/arm64/`: PyTorch's native libraries, as ml-commons downloads them into
  `data/ml_cache/pytorch/` the first time it deploys a model (copy that folder out of a node of each architecture);
- `setup.sh`: on every start, registers and deploys the model, creates the `marvel-embed` pipeline, and creates the
  `marvel-semantic` and `marvel-hybrid` agents (from `ask-connector.json` and `agent-*.json`);
- `workshop-entrypoint.sh`: on arm64, preloads PyTorch's `libgomp` (otherwise deploying fails with
  "cannot allocate memory in static TLS block"), then starts `setup.sh` and OpenSearch.

`model/` and `djl/` are not in git (about 800 MB). Build each architecture on a machine of that architecture,
from an opensearch-infino image built there:

```bash
docker build -t adityasd314/opensearch-infino-marvel-workshop:amd64 --build-arg BASE=opensearch-infino:3.9.0 --build-arg ARCH=amd64 image/
docker build -t adityasd314/opensearch-infino-marvel-workshop:arm64 --build-arg BASE=opensearch-infino:3.9.0 image/
# push both, then join them under one tag:
docker buildx imagetools create -t adityasd314/opensearch-infino-marvel-workshop:latest \
  adityasd314/opensearch-infino-marvel-workshop:amd64 adityasd314/opensearch-infino-marvel-workshop:arm64
```

Check a build: start it with `docker compose up -d`, then run `bash scripts/selftest.sh`. It deletes the `marvel` index first.
