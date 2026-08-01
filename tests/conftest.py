import os
import sys

BACKEND_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'koyeb'))
if BACKEND_ROOT not in sys.path:
    sys.path.insert(0, BACKEND_ROOT)

loaded_app = sys.modules.get('app')
if loaded_app is not None and not str(getattr(loaded_app, '__file__', '')).startswith(os.path.join(BACKEND_ROOT, 'app')):
    del sys.modules['app']
