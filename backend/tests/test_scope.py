import pytest

from app.services.scope import OutOfScope, path_in_scope

TARGET = "juice-shop:3000"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/",
        "//example.com/",
        "http://juice-shop:3000@example.com/",  # looks like the target, but that part is only a username
        "http://juice-shop:3000.example.com/",
        "http://juice-shop:3000%2eexample.com/",
        "http://user:pass@juice-shop:3000/",
        "https://juice-shop:3000/",
        "http://juice-shop/",  # port 80 isn't in scope
        "http://juice-shop:22/",
        "http://backend:8000/api/auth/me",
        "http://169.254.169.254/latest/meta-data/",  # where cloud servers keep their credentials
        "http://127.0.0.1:3000/",
        "http://2130706433:3000/",  # 127.0.0.1 as one number
        "http://0x7f.1:3000/",  # 127.0.0.1 in hex
        "http://[::1]:3000/",
        "http://ｊuice-shop:3000/",  # a lookalike letter
        "file:///etc/passwd",
        "gopher://juice-shop:3000/",
        "http://[broken",
    ],
)
def test_everything_else_is_refused(url):
    with pytest.raises(OutOfScope):
        path_in_scope(url, TARGET)


@pytest.mark.parametrize(
    ("url", "path"),
    [
        ("/", "/"),
        ("rest/products", "/rest/products"),
        ("http://juice-shop:3000/ftp?a=1#part", "/ftp?a=1"),
        ("HTTP://JUICE-SHOP:3000", "/"),
        ("/search?q=')) UNION SELECT <é>--", "/search?q='))%20UNION%20SELECT%20%3C%C3%A9%3E--"),
        ("/%2e%2e/x", "/%2e%2e/x"),
        ("/\\example.com", "/%5Cexample.com"),
        ("/x\r\nHost: example.com", "/xHost:%20example.com"),  # can't smuggle in a second header
    ],
)
def test_target_urls_become_a_safe_path(url, path):
    assert path_in_scope(url, TARGET) == path
