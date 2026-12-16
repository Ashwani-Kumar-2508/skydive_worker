"""Choose the initial workbench language. Do not overwrite user documents."""
import os
from pathlib import Path
import re
import subprocess
import sys


def desk_language(previous):
    """Choose the UI language on first install. Preserve pre-localization installs."""
    override = os.getenv('SKYDIVE_WORKER_LANG')
    if override and override not in ('zh', 'en'):
        raise ValueError('SKYDIVE_WORKER_LANG must be zh or en')
    if override:
        return override
    if previous is not None:
        return 'en' if previous == 'en' else 'zh'
    try:
        result = subprocess.run(['/usr/bin/defaults', 'read', '-g', 'AppleLanguages'],
                                capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return 'zh'
    language = re.search(r'[a-zA-Z]+', result.stdout)
    return 'zh' if not language or language[0].lower() == 'zh' else 'en'


if __name__ == '__main__':
    state = Path(sys.argv[1])
    choice = state / 'ui-language'
    previous = choice.read_text().strip() if choice.exists() else None
    if previous is None and (state / 'config.json').exists():
        previous = 'zh'
    print(desk_language(previous))
