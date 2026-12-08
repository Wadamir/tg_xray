from bot.utils.vpn_delivery import vpn_link_html


def test_vpn_link_html_is_copyable_and_escapes_payload():
    payload = "vless://uuid@example.com:443?name=a&b=1"

    result = vpn_link_html(payload, collapsed=False, title="Ссылка")

    assert "<code>vless://uuid@example.com:443?name=a&amp;b=1</code>" in result
    assert "Ссылка" in result


def test_vpn_link_html_collapses_link_for_both_mode():
    result = vpn_link_html(
        "trojan://password@example.com:443",
        collapsed=True,
        title="VPN configuration link",
    )

    assert "<blockquote expandable>" in result
    assert "<code>trojan://password@example.com:443</code>" in result
