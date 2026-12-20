# Scene planning and shot breakdown

## API

- `POST /api/v1/projects/{project_id}/shots/plan` builds and persists a shot-level timeline from the saved screenplay.
- `GET /api/v1/projects/{project_id}/shots` retrieves the saved breakdown.

## Rules

- Screenplay scene durations must add up exactly to the project's requested duration.
- Each scene is split into shots no longer than eight seconds; very short scenes remain a single shot.
- Shot start and end times are contiguous and use seconds from the start of the film.
- Existing screenplay prompts, camera direction, dialogue, narration, sound effects and continuity notes are carried into each shot.
- This stage plans shots only. It does not call an image or video provider and does not incur generation costs.

## Test

```powershell
$env:PYTHONPATH = "backend"
python -m pytest backend/tests -q
```
