import pytest

from ventnet.io import EXAMPLES, load_network


@pytest.fixture
def mine():
    return load_network(EXAMPLES / "two_face_mine.json")


@pytest.fixture
def book():
    return load_network(EXAMPLES / "mcpherson_7_5.json")
