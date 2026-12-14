# Third-party attribution

- [Headroom](https://github.com/headroomlabs-ai/headroom) is an upstream Apache-2.0 dependency. `selective_ccr.py` uses its interfaces via `headroom-ai` 0.40.0. This repository includes the AgentMesh integration, with no vendored Headroom source or package.
- [Free Claude Code](https://github.com/free-claude-code-app/free-claude-code), [Ollama](https://ollama.com), [Claude Code](https://code.claude.com/docs), [WSL](https://learn.microsoft.com/windows/wsl/) and provider models are externally maintained components in the installed environment. Obtain any required tooling from its publisher under its applicable terms. The tested local deployment is described separately from this initial extraction.
- [Gitleaks](https://github.com/gitleaks/gitleaks) is used as an external audit tool. The CI workflow downloads a pinned upstream release and checks the publisher-provided SHA-256 file. No scanner executable is vendored.
