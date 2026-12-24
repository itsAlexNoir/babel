import os
import tempfile

# The app reads these when it is imported, so set them before any test imports it.
_tmp = tempfile.mkdtemp(prefix="babel-tests-")
os.environ["BABEL_DATA_DIR"] = os.path.join(_tmp, "db")
os.environ["BABEL_UPLOAD_DIR"] = os.path.join(_tmp, "uploads")
