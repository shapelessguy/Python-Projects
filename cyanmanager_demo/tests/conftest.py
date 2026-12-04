import pytest

from cyanmanager.build import build
from cyanmanager.platform.fake import create


@pytest.fixture
def cm(tmp_path):
    return build(create(tmp_path))
