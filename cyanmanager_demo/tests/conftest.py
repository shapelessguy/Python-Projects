import pytest

from cyanmanager.core.manager import CyanManager
from cyanmanager.platform.fake import create


@pytest.fixture
def cm(tmp_path):
    return CyanManager(create(tmp_path))
