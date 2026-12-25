import pytest
from fixtures import write_dxf, write_pdf

@pytest.fixture
def make(tmp_path):
    n = [0]
    def f(**kw):
        n[0] += 1
        p = tmp_path / f"plan{n[0]}.dxf"
        write_dxf(p, **kw)
        return p
    return f

@pytest.fixture
def pdf(tmp_path):
    n = [0]
    def f(**kw):
        n[0] += 1
        p = tmp_path / f"plan{n[0]}.pdf"
        write_pdf(p, **kw)
        return p
    return f
