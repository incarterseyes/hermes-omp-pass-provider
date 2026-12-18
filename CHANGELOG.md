# Changelog

## 0.1.0 · Public beta

- Added the `omp-pass` provider for Hermes Agent 1.0.6 and later.
- Integrated personal API keys through Hermes's credential prompt. Optional browser sign-in and token refresh use Hermes's PKCE support.
- Added live model discovery, an offline catalog, streaming, tool calls and model-specific routing.
- Added five-hour and weekly plan limits to `/usage`.

### Known limitations

- The plugin requires in-process loading.
- Third-party use of OMP's OAuth client ID remains unconfirmed. Personal API keys are recommended.
- Claude uses Chat Completions to preserve Stencil's full model IDs.
