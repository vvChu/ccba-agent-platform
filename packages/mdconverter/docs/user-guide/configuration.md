# Configuration

Configure mdconvert using environment variables or `.env` file.

## Environment Variables

### AI Gateway (Primary)

| Variable | Description | Default |
|----------|-------------|---------|
| `AI_GATEWAY_URL` | AI Gateway URL (Server Spark) | `http://<TAILSCALE_GATEWAY_IP>:8090/v1` |
| `AI_GATEWAY_KEY` | AI Gateway API key | — |

### mdconverter Settings

| Variable | Description | Default |
|----------|-------------|---------|
| `MDCONVERT_MAX_OUTPUT_TOKENS` | Max tokens for LLM output | 65536 |
| `MDCONVERT_TIMEOUT_SECONDS` | Request timeout | 600 |
| `MDCONVERT_TEMPERATURE` | LLM temperature | 0.1 |
| `MDCONVERT_MIN_CONTENT_LENGTH` | Min output length | 100 |
| `MDCONVERT_HIGH_QUALITY_THRESHOLD` | Quality score threshold | 95 |
| `MDCONVERT_LLAMA_CLOUD_API_KEY` | LlamaCloud API key (optional) | None |

## .env File

Create a `.env` file in your project root:

```bash
# AI Gateway
AI_GATEWAY_URL=http://<TAILSCALE_GATEWAY_IP>:8090/v1
AI_GATEWAY_KEY=your-key-here

# Conversion Settings
MDCONVERT_MAX_OUTPUT_TOKENS=65536
MDCONVERT_TIMEOUT_SECONDS=600
```

## View Current Config

```bash
mdconvert config show
```

## Model Fallback Chain

The converter tries models in this order via AI Gateway:

1. `qwen-local-primary` — Local GPU (private, fast)
2. `tier-fast` (`gemini-4-hydrogen-medium`) — Cloud (multimodal)
3. `claude-sonnet-5-5` — Cloud (best coding)
4. `gemini-4-hydrogen-high` — Cloud (deep reasoning, 1M context)

If one fails, it automatically falls back to the next.

---

## Antigravity IDE Custom Skills

The platform integrates custom workspace skills under `.agents/skills/` to provide slash command shortcuts directly in the Antigravity chat interface:

- `/ccba-plan` — Scaffolds and manages implementation plans using `plan_manager.py`.
- `/ccba-cook` — Conducts code implementation and verification checks.
- `/ccba-team` — Coordinates multi-agent tasks using `team_coordinator.py`.
- `/ccba-kit` — Dynamically routes and executes any of the 87+ ClaudeKit or Marketing skills on-demand.
  - *Example*: `/ccba-kit find auth` to search for authentication skills.
  - *Example*: `/ccba-kit email` to generate marketing email templates.
