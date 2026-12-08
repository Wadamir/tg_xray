from html import escape


def vpn_link_html(
    payload: str,
    *,
    collapsed: bool,
    title: str = "VPN configuration link",
) -> str:
    escaped_payload = escape(payload, quote=False)
    if collapsed:
        return (
            f"<b>🔗 {escape(title, quote=False)}</b>\n"
            "<blockquote expandable>"
            f"<code>{escaped_payload}</code>"
            "</blockquote>"
        )
    return (
        f"<b>🔗 {escape(title, quote=False)}</b>\n"
        f"<code>{escaped_payload}</code>"
    )
