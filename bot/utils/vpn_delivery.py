from html import escape


def vpn_link_html(
    payload: str,
    *,
    title: str,
) -> str:
    escaped_payload = escape(payload, quote=False)
    return (
        f"<b>🔗 {escape(title, quote=False)}</b>\n"
        "<blockquote expandable>"
        f"<code>{escaped_payload}</code>"
        "</blockquote>"
    )
