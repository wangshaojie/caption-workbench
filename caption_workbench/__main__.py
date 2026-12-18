import os
from pathlib import Path

if os.environ.get("CAPTION_COMPONENT_HOME") and Path(os.environ["CAPTION_COMPONENT_HOME"]).is_dir():
    from .components import activate
    activate(Path(os.environ["CAPTION_COMPONENT_HOME"]))

from .cli import main

raise SystemExit(main())
