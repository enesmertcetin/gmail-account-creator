# Gmail Oluşturma

This folder contains a single large automation script for creating Gmail accounts with browser automation, profile isolation, and hardware-assisted typing.

## What This Project Does

- Automates Firefox-based Gmail signup flows.
- Uses Selenium for profile-driven browser control and Playwright for async browser tasks.
- Tracks runtime statistics, errors, and account creation outcomes.
- Integrates with MySQL and an external Arduino typing helper for more human-like input.

## Python Files

- `Gmail_Firefox_Selenium.py` - Main account creation workflow that combines Selenium, Playwright, MySQL logging, process cleanup, profile handling, ADB helpers, and Arduino-based typing.

## Inferred Dependencies

- `selenium`
- `playwright`
- `mysql-connector-python`
- `psutil`
- local helper module `arduino_typing_improved`

## Notes

- The script is monolithic and contains both orchestration logic and helper utilities in one file.
- Runtime output and error logs are written locally during execution.

## Documentation

- [PYTHON_FILES.md](PYTHON_FILES.md) lists the Python files in this project.
- [python-docs/](python-docs/) contains the per-file Python documentation.