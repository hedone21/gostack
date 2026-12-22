import sys
import uuid

sys.exit(f"upload failed: the destination rejected {sys.argv[1]}, ticket {uuid.uuid4().hex[:8]}")
