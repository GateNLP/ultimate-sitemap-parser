import datetime
import logging

import pytest

from tests.helpers import gzip
from usp.exceptions import (
    GunzipException,
    SitemapException,
    StripURLToHomepageException,
)
from usp.helpers import (
    get_url_retry_on_client_errors,
    gunzip,
    html_unescape_strip,
    is_http_url,
    parse_iso8601_date,
    parse_rfc2822_date,
    strip_url_to_homepage,
)
from usp.web_client.abstract_client import (
    AbstractWebClient,
    AbstractWebClientResponse,
    WebClientErrorResponse,
)


def test_html_unescape_strip():
    assert html_unescape_strip("  tests &amp; tests  ") == "tests & tests"
    assert html_unescape_strip(None) is None


def test_parse_iso8601_date():
    with pytest.raises(SitemapException):
        # noinspection PyTypeChecker
        parse_iso8601_date(None)

    with pytest.raises(SitemapException):
        parse_iso8601_date("")

    assert parse_iso8601_date("1997-07-16") == datetime.datetime(
        year=1997, month=7, day=16
    )
    assert parse_iso8601_date("1997-07-16T19:20+01:00") == datetime.datetime(
        year=1997,
        month=7,
        day=16,
        hour=19,
        minute=20,
        tzinfo=datetime.timezone(datetime.timedelta(seconds=3600)),
    )
    assert parse_iso8601_date("1997-07-16T19:20:30+01:00") == datetime.datetime(
        year=1997,
        month=7,
        day=16,
        hour=19,
        minute=20,
        second=30,
        tzinfo=datetime.timezone(datetime.timedelta(seconds=3600)),
    )
    assert parse_iso8601_date("1997-07-16T19:20:30.45+01:00") == datetime.datetime(
        year=1997,
        month=7,
        day=16,
        hour=19,
        minute=20,
        second=30,
        microsecond=450000,
        tzinfo=datetime.timezone(datetime.timedelta(seconds=3600)),
    )

    # "Z" timezone instead of "+\d\d:\d\d"
    assert parse_iso8601_date("2018-01-12T21:57:27Z") == datetime.datetime(
        year=2018,
        month=1,
        day=12,
        hour=21,
        minute=57,
        second=27,
        tzinfo=datetime.timezone.utc,
    )


def test_parse_iso8601_invalid_date():
    # GH#31
    assert parse_iso8601_date("2021-06-18T112:13:04+00:00") is None
    assert parse_iso8601_date("not a date") is None


def test_parse_rfc2822_date():
    assert parse_rfc2822_date("Tue, 10 Aug 2010 20:43:53 -0000") == datetime.datetime(
        year=2010,
        month=8,
        day=10,
        hour=20,
        minute=43,
        second=53,
        microsecond=0,
        tzinfo=datetime.timezone(datetime.timedelta(seconds=0)),
    )

    assert parse_rfc2822_date("Thu, 17 Dec 2009 12:04:56 +0200") == datetime.datetime(
        year=2009,
        month=12,
        day=17,
        hour=12,
        minute=4,
        second=56,
        microsecond=0,
        tzinfo=datetime.timezone(datetime.timedelta(seconds=7200)),
    )


def test_parse_rfc2822_date_invalid_date():
    # GH#31
    assert parse_rfc2822_date("Fri, 18 Jun 2021 112:13:04 UTC") is None
    assert parse_rfc2822_date("not a date") is None


def test_parse_date_too_long_number():
    # A millisecond timestamp overflows dateutil's parser
    assert parse_iso8601_date("1712345678901") is None
    assert parse_rfc2822_date("1712345678901") is None


# noinspection SpellCheckingInspection
def test_is_http_url():
    # noinspection PyTypeChecker
    assert not is_http_url(None)
    assert not is_http_url("")

    assert not is_http_url("abc")
    assert not is_http_url("/abc")
    assert not is_http_url("//abc")
    assert not is_http_url("///abc")

    assert not is_http_url("gopher://gopher.floodgap.com/0/v2/vstat")
    assert not is_http_url("ftp://ftp.freebsd.org/pub/FreeBSD/")

    assert is_http_url("http://cyber.law.harvard.edu/about")
    assert is_http_url("https://github.com/mediacloud/backend")

    # URLs with port, HTTP auth, localhost
    assert is_http_url(
        "https://username:password@domain.com:12345/path?query=string#fragment"
    )
    assert is_http_url("http://localhost:9998/feed")
    assert is_http_url("http://127.0.0.1:12345/456789")
    assert is_http_url("http://127.0.00000000.1:8899/tweet_url?id=47")

    # Travis URL
    assert is_http_url(
        "http://testing-gce-286b4005-b1ae-4b1a-a0d8-faf85e39ca92:37873/gv/tests.rss"
    )

    # URLs with mistakes fixable by fix_common_url_mistakes()
    assert not is_http_url(
        "http:/www.theinquirer.net/inquirer/news/2322928/net-neutrality-rules-lie-in-tatters-as-fcc-overruled"
    )

    # UTF-8 in paths
    assert is_http_url("http://www.example.com/šiaurė.html")

    # IDN
    assert is_http_url("http://www.šiaurė.lt/šiaurė.html")
    assert is_http_url("http://www.xn--iaur-yva35b.lt/šiaurė.html")
    assert is_http_url("http://.xn--iaur-yva35b.lt") is False  # Invalid Punycode


def test_strip_url_to_homepage():
    assert (
        strip_url_to_homepage("http://www.cwi.nl:80/%7Eguido/Python.html")
        == "http://www.cwi.nl:80/"
    )

    # HTTP auth
    assert (
        strip_url_to_homepage("http://username:password@www.cwi.nl/page.html")
        == "http://username:password@www.cwi.nl/"
    )

    # UTF-8 in paths
    assert (
        strip_url_to_homepage("http://www.example.com/šiaurė.html")
        == "http://www.example.com/"
    )

    # IDN
    assert (
        strip_url_to_homepage("https://www.šiaurė.lt/šiaurė.html")
        == "https://www.šiaurė.lt/"
    )
    assert (
        strip_url_to_homepage("http://www.xn--iaur-yva35b.lt/šiaurė.html")
        == "http://www.xn--iaur-yva35b.lt/"
    )

    with pytest.raises(StripURLToHomepageException):
        # noinspection PyTypeChecker
        strip_url_to_homepage(None)

    with pytest.raises(StripURLToHomepageException):
        strip_url_to_homepage("")

    with pytest.raises(StripURLToHomepageException):
        strip_url_to_homepage("not an URL")


def test_gunzip():
    with pytest.raises(GunzipException):
        # noinspection PyTypeChecker
        gunzip(None)
    with pytest.raises(GunzipException):
        # noinspection PyTypeChecker
        gunzip("")
    with pytest.raises(GunzipException):
        # noinspection PyTypeChecker
        gunzip(b"")
    with pytest.raises(GunzipException):
        # noinspection PyTypeChecker
        gunzip("foo")
    with pytest.raises(GunzipException):
        # noinspection PyTypeChecker
        gunzip(b"foo")

    assert gunzip(gzip("foo"), max_output_bytes=512 * 1024) == b"foo"


def test_gunzip_above_max_output_bytes():
    # Create a gzip-compressed byte string that exceeds the max_output_bytes limit
    original_data = b"A" * 1024 * 1024  # 1 MB of data
    compressed_data = gzip(original_data)

    with pytest.raises(GunzipException) as exc_info:
        gunzip(compressed_data, max_output_bytes=512 * 1024)  # Limit to 512 KB

    assert "Gunzipped data exceeds maximum output size" in str(exc_info.value)


class MockWebClientErrorResponse(WebClientErrorResponse):
    pass


@pytest.mark.parametrize(
    ("quiet_404_value", "expected_log_level"),
    [(True, logging.INFO), (False, logging.WARNING)],
)
def test_url_retry_on_client_errors_quiet_404(
    caplog, quiet_404_value, expected_log_level
):
    class MockWebClient404s(AbstractWebClient):
        def set_max_response_data_length(
            self, max_response_data_length: int | None
        ) -> None:
            pass

        def get(self, url: str) -> AbstractWebClientResponse:
            return MockWebClientErrorResponse("404 Not Found", False)

    caplog.set_level(expected_log_level)
    get_url_retry_on_client_errors(
        url="http://example.com",
        web_client=MockWebClient404s(),
        quiet_404=quiet_404_value,
    )

    assert (
        "usp.helpers",
        expected_log_level,
        "Request for URL http://example.com failed: 404 Not Found",
    ) in caplog.record_tuples
