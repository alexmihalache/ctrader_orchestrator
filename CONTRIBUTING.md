# Contributing to cTrader Orchestrator

Thank you for your interest in contributing! This project is experimental and contributions are welcome.

## Important Notes

- This project is provided as-is with no guarantees of support or maintenance
- Read the [LICENSE](LICENSE) file for terms and disclaimers
- Review [CLAUDE.md](CLAUDE.md) for the AI agent contract and development principles

## How to Contribute

### Reporting Issues

If you encounter bugs or have feature requests:

1. Check if the issue already exists in the GitHub Issues
2. Create a new issue with:
   - Clear title and description
   - Steps to reproduce (for bugs)
   - Expected vs actual behavior
   - Your environment details (OS, Python version, cTrader version)

### Submitting Pull Requests

1. **Fork** the repository
2. **Create a branch** for your changes: `git checkout -b feature/your-feature-name`
3. **Make your changes** following the code style below
4. **Test your changes** thoroughly
5. **Commit** with clear messages describing what and why
6. **Push** to your fork: `git push origin feature/your-feature-name`
7. **Open a Pull Request** with:
   - Description of changes
   - Reference to related issues
   - Test results or verification steps

## Code Style

This project follows the guidelines defined in `.cursor/rules/`:

### Python Code

- Follow standards in `.cursor/rules/10-python.mdc`
- Keep scripts runnable with typed functions
- Avoid magical globals
- Add comments only to justify decisions or non-obvious logic (no filler)
- Provide verification steps for behavior changes

### C# Code

- Follow standards in `.cursor/rules/11-csharp-ctrader.mdc`
- Standard .NET naming and structure conventions

### General Principles

From `.cursor/rules/00-core.mdc`:
- Ask if requirements are ambiguous; do not guess
- Do not hallucinate APIs
- Prefer the smallest change that satisfies the request
- Keep diffs minimal and avoid unrelated refactors
- Always provide a verification step (tests/command) for behavior changes

From `.cursor/rules/01-value-budget.mdc`:
- Prioritize: 1) Correct behavior + runnable, 2) Tests/build pass, 3) Optional cleanup
- Only fix lint/format if: (a) CI/pre-commit will fail, (b) it fixes a blocking defect, or (c) user asked
- Touch only necessary files

## Testing

- Ensure your changes don't break existing functionality
- Add tests for new features when applicable
- Provide exact commands to verify your changes

### Running Tests

```bash
# Install dependencies
uv sync

# Run tests (if test suite exists)
pytest

# Run CLI smoke test
python run_cli.py --help
```

## Research Contributions

For contributions to the research methodology or quant workflows:

- Review `.cursor/rules/quant_research_loop.mdc` for research discipline
- Follow the experiment structure in `research/experiments/`
- Update the methods registry in `research/methods/` if adding new techniques
- See `.cursor/rules/simons_research.mdc` for null-first, xEV principles

## Questions?

- Open a GitHub Discussion for general questions
- Open an Issue for specific bugs or feature requests
- Check existing documentation in `documentation/` and `docs/`

## License

By contributing, you agree that your contributions will be licensed under the same MIT License that covers this project. See [LICENSE](LICENSE) for details.

---

**Note:** This is an experimental project. Contributions are appreciated but the maintainer(s) provide no guarantees of review time, acceptance, or ongoing support.
