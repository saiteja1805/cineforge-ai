# Reference-conditioned image generation

CineForge can pass a registered character reference image to Cloudflare Workers AI.

## Configuration

Keep the current text-to-image model:

```env
IMAGE_PROVIDER=cloudflare
CLOUDFLARE_IMAGE_MODEL=@cf/black-forest-labs/flux-1-schnell
```

To enable reference-conditioned generation, explicitly switch to:

```env
CLOUDFLARE_IMAGE_MODEL=@cf/black-forest-labs/flux-2-klein-9b
```

FLUX.2 Klein 9B accepts multipart form data for **all** requests, including text-only
generation. It supports up to four reference images using fields named
`input_image_0` through `input_image_3`. Each input image must be smaller than
512 x 512 pixels. The model runs at a fixed four inference steps; do not send a
`steps` parameter.

**Cost note:** FLUX.2 Klein 9B is a separately priced Workers AI model. Check your
Cloudflare dashboard and current model pricing before enabling it. The application
does not switch models automatically.

## Character reference behavior

- The service looks up the latest completed reference for the same project and character.
- If a reference exists, it is sent to FLUX.2 Klein 9B.
- If no reference exists (for example, Tara before her first approved reference),
  FLUX.2 Klein still receives a valid multipart text-only request.
- FLUX.1 schnell remains on its existing JSON request and does not receive reference files.

## Local tests

From the repository root, activate the project virtual environment and run:

```powershell
pip install pytest
$env:PYTHONPATH = "backend"
python -m pytest backend/tests -q
```

These tests mock Cloudflare HTTP responses. They validate request construction and
image validation without spending Workers AI credits. A separate live API smoke test
is still required to verify the credentials, account permissions and model availability.
