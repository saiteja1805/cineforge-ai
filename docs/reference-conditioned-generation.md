# Reference-conditioned image generation

CineForge can pass a registered character reference image to Cloudflare Workers AI
when the configured model supports image inputs.

## Configuration

Keep the current text-only FLUX.1 schnell model for text-to-image generation:

```env
IMAGE_PROVIDER=cloudflare
CLOUDFLARE_IMAGE_MODEL=@cf/black-forest-labs/flux-1-schnell
```

To enable reference-conditioned generation, explicitly switch to:

```env
CLOUDFLARE_IMAGE_MODEL=@cf/black-forest-labs/flux-2-klein-9b
```

**Cost note:** FLUX.2 Klein 9B is a separately priced Workers AI model. Check your
Cloudflare dashboard pricing and account limits before enabling it. This setting
is not changed automatically by the application.

## Reference image requirements

- Up to four reference images per request.
- CineForge resizes each input to fit within 511 x 511 pixels.
- The provider sends the files as multipart fields named
  `input_image_0` through `input_image_3`.
- The existing FLUX.1 schnell model remains text-only. The application raises a
  clear error rather than silently pretending to use references.

## Current scope

This change adds reference conditioning to the existing character-reference
image generation endpoint. Scene-level image generation and video generation
are separate future milestones.
