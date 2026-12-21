# Import all models so Alembic can discover them via Base.metadata
from app.models.ai import *  # noqa: F401, F403
from app.models.audit import *  # noqa: F401, F403
from app.models.credit import *  # noqa: F401, F403
from app.models.enums import *  # noqa: F401, F403
from app.models.evaluation import *  # noqa: F401, F403
from app.models.file import *  # noqa: F401, F403
from app.models.identity import *  # noqa: F401, F403
from app.models.institution import *  # noqa: F401, F403
from app.models.interview import *  # noqa: F401, F403
from app.models.interview_config import *  # noqa: F401, F403
from app.models.memory import *  # noqa: F401, F403
from app.models.recommendation import *  # noqa: F401, F403
from app.models.report import *  # noqa: F401, F403
from app.models.session import *  # noqa: F401, F403
