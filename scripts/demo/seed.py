"""The demo's seed moved into the package (jobwatch/demo/seed.py), so demo mode ships on PyPI. This file stays so the
scripts, the videos and the tests that load scripts/demo/seed.py by path keep working: it is that module, name for name.

    python scripts/demo/seed.py -o scripts/demo/out/demo            (see jobwatch/demo/seed.py for the options)
"""

from jobwatch.demo.seed import *  # noqa: F403  (every public name: BOARDS, FIT, seed, job, extras, MARK ...)
from jobwatch.demo.seed import main

if __name__ == "__main__":
    main()
