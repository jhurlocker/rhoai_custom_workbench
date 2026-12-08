# Data Science workbench + Models-as-a-Service (MaaS)

This RHOAI 3.5 CPU datascience workbench includes `humanize`, `python-dotenv`,
and `more-itertools`, and can call models published through Models-as-a-Service.

## One-time setup

1. Create a MaaS API key in the OpenShift AI dashboard. Copy it when shown.
2. When creating or editing this workbench, add:
   - `MAAS_API_KEY`: your key, supplied as a **Secret**.
   - `MAAS_API_URL`: your administrator's MaaS discovery endpoint, such as
     `https://maas.apps.example.com`. Skip this if the image administrator preset it.
3. Open a terminal. The workbench environment overrides any image URL default.

## Discover a model

The image includes curl. These examples use Python's JSON support so jq is not
required. Never put the key in a notebook, image, recipe, or git repository.

```bash
curl --fail --silent --show-error "$MAAS_API_URL/v1/models" \
  -H "Authorization: Bearer $MAAS_API_KEY" | python -m json.tool
```

Select a model ID and its inference URL from the response (or use the inference
URL supplied by your MaaS administrator), then send a request:

```bash
export MODEL_ID='the-model-id'
export MODEL_URL='https://the-model-inference-endpoint'
python - <<'PY' > /tmp/maas-request.json
import json, os
print(json.dumps({"model": os.environ["MODEL_ID"], "messages": [
    {"role": "user", "content": "Say hello in one sentence."}], "max_tokens": 100}))
PY
curl --fail --silent --show-error "$MODEL_URL/v1/chat/completions" \
  -H "Authorization: Bearer $MAAS_API_KEY" \
  -H 'Content-Type: application/json' \
  --data-binary @/tmp/maas-request.json | python -m json.tool
```

## Troubleshooting

- `401`/`403`: confirm your key, subscription, model permissions, and endpoint.
- `429`: wait for the rate limit to reset or ask your administrator about quotas.
- Keep keys out of shared notebooks and shell history.

This README is seeded into a new workbench home from a copy installed outside
the PVC mount. Your own `$HOME/README.md` is never replaced on restart.
