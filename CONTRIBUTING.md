# Contributing to Igris

Help someone get their first spoken reply on Windows, improve the desktop interface or work on the Python and Rust components. You can help with documentation without installing a model.

[Good first issues](https://github.com/tonyb760/Igris/contribute) · [All issues](https://github.com/tonyb760/Igris/issues) · [Ask a question](https://github.com/tonyb760/Igris/discussions)

## Pick a contribution

| If you want to… | Start here | Include in your pull request |
| --- | --- | --- |
| Improve setup instructions | [Windows guide](docs/windows-guide.md) | The step that caused confusion and a preview of your fix |
| Test the assistant | [Quick start](README.md#quick-start) | Windows version, Igris release, model, expected and actual behavior |
| Change the desktop interface | [Frontend](frontend/) | A screenshot with sample data, keyboard checks and frontend test results |
| Fix a Python bug | [Application](src/igris/) and [tests](tests/) | A regression test and the command you used to run it |
| Work on native code | [Rust crates](rust/) | Build and test results on your platform |

For small fixes, open a pull request directly. To claim an issue, comment with your plan and wait for a maintainer to confirm. If you need to step away, let others know. Discuss changes to permissions, new dependencies, major features and breaking changes before starting work.

## Report a problem

Search [existing issues](https://github.com/tonyb760/Igris/issues) first. Include the smallest steps that reproduce the problem, whether you used the installer or source, and whether your model runs locally or in the cloud. Use sample documents and redact usernames, paths and account details. Never attach keys, voice profiles, private transcripts or your entire `~/.igris` folder.

For vulnerabilities, use the [private reporting process](SECURITY.md).

## Set up a development checkout

Fork Igris and clone your fork. From the repository root, create a branch for one change. For documentation edits, preview the Markdown and check each changed link. No Python or Node setup is needed for that.

For Python, use [uv](https://docs.astral.sh/uv/getting-started/installation/) with Python 3.11–3.13. The [Windows CI workflow](.github/workflows/ci.yml) uses Python 3.12 and Node.js 24.

```powershell
git switch -c fix/my-change
uv sync --extra dev --extra server
uv run pre-commit install
uv run ruff check src/ tests/
uv run pytest tests/hardware/test_hardware_profiles.py -q
```

The last command is an example. Run the tests for the area you changed. For the desktop interface, use Node.js 24 and npm from the [requirements](docs/windows-guide.md#requirements).

```powershell
cd frontend
npm ci
npm test
npm run build
cd ..
```

See the [development guide](docs/development/contributing.md) for framework conventions and the [Windows workflow](.github/workflows/ci.yml) for native builds and the complete CI test selection.

## Open a pull request

Link the issue, explain the user-visible change and list checks you ran. Flag anything you could not verify. For automation changes, describe how to cancel the action and how permission denial behaves. Keep unrelated formatting changes separate.

### Commit Messages

We use [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add FAISS memory backend
fix: handle empty tool responses in orchestrator
docs: update engine discovery documentation
test: add coverage for BM25 backend
refactor: simplify agent base class helpers
```

Keep the first line under 72 characters. Reference relevant issues (e.g., `fixes #42`).

### What Makes a Good PR

- **Focused** — one feature, fix, or refactor per PR
- **Tested** — includes unit tests covering new code paths
- **Documented** — updates docstrings and docs if adding public API
- **Backwards compatible** — avoids breaking existing interfaces without discussion

---

## Recognition and conduct

GitHub lists [contributors](https://github.com/tonyb760/Igris/graphs/contributors) by commit history. We also recognize contributions in release notes. Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).
