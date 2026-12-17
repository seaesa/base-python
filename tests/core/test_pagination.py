"""Page windows never overlap or skip a row, whatever page size a client asks for."""

from hypothesis import given
from hypothesis import strategies as st

from app.shared.pagination import PageParams

page_sizes = st.integers(min_value=1, max_value=100)
pages = st.integers(min_value=1, max_value=10_000)


@given(page=pages, page_size=page_sizes)
def test_consecutive_pages_tile_the_rows(page: int, page_size: int) -> None:
    current = PageParams(page=page, page_size=page_size)
    following = PageParams(page=page + 1, page_size=page_size) if page < 10_000 else None
    assert current.offset == (page - 1) * page_size
    if following is not None:
        assert following.offset == current.offset + page_size
