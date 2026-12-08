# Data Science workbench + Models-as-a-Service (MaaS)

This RHOAI 3.5 CPU datascience workbench includes `humanize`, `python-dotenv`,
and `more-itertools`, and can call models published through Models-as-a-Service.

## One-time setup

GitOps onboarding presets `MAAS_API_URL`. Add your own MaaS key once:

1. In the OpenShift AI dashboard, create a MaaS API key. Copy it; it is shown once.
2. Edit your workbench → **Environment variables** → add a **Secret** with key
   `MAAS_API_KEY` and your copied value. Save, and restart if prompted.
3. Open a terminal and run the examples below. Keep the key out of terminal output.

When the key expires, create a new one, update the variable, and restart. Your
key belongs to your account; onboarding does not create or rotate it for you.
Argo CD preserves dashboard environment edits and your stopped/running choice.

If your workbench was created without onboarding, also set `MAAS_API_URL` to
your administrator's discovery endpoint, such as `https://<maas-gateway>`.
The workbench environment overrides an image URL default. An explicit
`MAAS_API_KEY` entry overrides any same-named value imported with `envFrom`;
use the dashboard's Secret option rather than a plaintext value.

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
