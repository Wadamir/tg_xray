LANGUAGE_CODE = "en"
LANGUAGE_NAME = "English"
LANGUAGE_FLAG = "🇬🇧"

MESSAGES = {
    "remaining_with_hours": "{hours} h {minutes} min",
    "remaining_minutes": "{minutes} min",
    "language_flag": LANGUAGE_FLAG,
    "language_name": LANGUAGE_NAME,
    "language_prompt": "Hello! Choose your language:\n\nПривет! Выберите язык:",
    "language_ru": "Russian",
    "language_en": "English",
    "hello": "👋 Hello, {name}! Selected language: {selected_language}.\nI am your 🏴‍☠️ pirate VPN assistant! For information about using VPN, read the “Help” section: /help",
    "welcome_back": "👋 Welcome back, {name}!\nI am your 🏴‍☠️ pirate VPN assistant! For information about using VPN, read the “Help” section: /help",
    "not_specified": "Not specified",
    "choose_language_first": "Choose a language with /start first.",
    "vpn_register_error": "Could not register VPN. Please try again later.",
    "invalid_command": "I didn't understand. Please send a correct command or press /start.",
    "invalid_language": "Invalid language.",
    "command_help": "📖 Help",
    "command_vpn": "🔐 VPN",
    "command_language": "🌐 Language",
    "command_donate": "⭐ Donate",
    "command_admin_message": "✉️ Message admin",
    "donate_title": "Support the project",
    "donate_description": "Choose a donation amount.",
    "donate_10_stars": "⭐ 10",
    "donate_100_stars": "⭐ 100",
    "donate_500_stars": "⭐ 500",
    "donate_1000_stars": "⭐ 1000",
    "admin_message_prompt": "Send your message for the administrator.",
    "admin_message_cancel_hint": "Send /start to cancel.",
    "admin_message_saved": "Your message has been saved and sent to the administrator.",
    "admin_message_invalid": "Message must contain 1 to 4000 characters.",
    "admin_message_notification": (
        "New support message\n"
        "From: {name} (ID: <code>{telegram_id}</code>)\n"
        "Username: {username}\n"
        "Time: {created_at}\n\n"
        "{message}"
    ),
    "donation_saved": "Thank you for your {stars} Stars donation! We work for you!",
    "vpn_help": (
        "📖 <b>VPN setup help</b>\n\n"
        "For a quick and stable setup, we recommend <b>Streisand</b>, "
        "<b>Hiddify</b>, or <b>Happ</b>. They support modern protocols such as VLESS Reality.\n\n"
        "📲 <b>Step 1. Install an app</b>\n"
        "Choose a client for your operating system:\n\n"
        "🍏 <b>Apple iPhone / iPad (iOS):</b>\n"
        "- <a href=\"https://apps.apple.com/us/app/streisand/id6450534064\">Download Streisand on the App Store</a>\n"
        "- <a href=\"https://apps.apple.com/us/app/hiddify-proxy-vpn/id6596777532?platform=iphone\">Download Hiddify on the App Store</a>\n"
        "- <a href=\"https://apps.apple.com/us/app/happ-proxy-utility/id6504287215\">Download Happ on the App Store</a>\n\n"
        "🤖 <b>Android:</b>\n"
        "- <a href=\"https://play.google.com/store/apps/details?id=app.streisand.vpn\">Download Streisand on Google Play</a>\n"
        "- <a href=\"https://play.google.com/store/apps/details?id=app.hiddify.com\">Download Hiddify on Google Play</a>\n"
        "- <a href=\"https://play.google.com/store/apps/details?id=com.free.happ.proxy.vpn.servers\">Download Happ on Google Play</a>\n\n"
        "💡 If the apps are unavailable in your App Store region, follow "
        "<a href=\"https://telegra.ph/Smena-regiona-v-App-Store-12-04\">“How to change your App Store region”</a>.\n\n"
        "━━━━━━━━━━━━━━━━\n\n"
        "🔑 <b>Step 2. Get your access key</b>\n\n"
        "1. Return to the bot's main menu.\n"
        "2. Press <b>VPN</b>.\n"
        "3. The bot will generate your personal configuration and send it as a <b>QR code</b> "
        "or a text link starting with <code>vless://</code>.\n\n"
        "━━━━━━━━━━━━━━━━\n\n"
        "⚙️ <b>Step 3. Import the configuration</b>\n\n"
        "1. Open <b>Streisand</b>, <b>Hiddify</b>, or <b>Happ</b>.\n"
        "2. Tap <b>+</b> or <b>Add configuration / New profile</b>.\n"
        "3. Choose an import method:\n"
        "   • <b>Scan QR code:</b> allow camera access and scan the QR image in Telegram. "
        "If you use one phone, save the QR image and select <b>Import from photo</b>.\n"
        "   • <b>From clipboard:</b> copy the <code>vless://</code> link and use <b>Import from clipboard</b>.\n"
        "4. Select the newly added profile. You may rename it, for example <i>My VPN</i>.\n\n"
        "━━━━━━━━━━━━━━━━\n\n"
        "🚀 <b>Step 4. Connect</b>\n\n"
        "1. Press <b>Connect</b>, <b>Start</b>, or the round button.\n"
        "2. On first launch, allow the system to add VPN configurations. "
        "Confirm with Face ID, Touch ID, or your passcode.\n"
        "3. Verify that the status changed to <b>Connected</b>, then leave the app in the background.\n\n"
        "━━━━━━━━━━━━━━━━\n\n"
        "🛠️ <b>If the internet does not work</b>\n\n"
        "- Switch between Wi-Fi and mobile data, then reconnect.\n"
        "- Press <b>VPN</b> in the bot to generate a new configuration."
    ),
    "admin_available_commands": (
        "Administrator/moderator commands:\n"
        "/system — server load\n"
        "/users — registered users\n"
        "/stats — bot statistics"
    ),
    "role_user": "👤 User",
    "role_moderator": "🛡 Moderator",
    "role_admin": "👑 Admin",
    "role_changed": "Mode switched to: {role}",
    "role_switch_title": "🔄 Switch mode:",
    "moderator_stats_button": "📊 Statistics",
    "stats_users_button": "👥 Users",
    "stats_donations_button": "⭐ Donations",
    "stats_3xui_button": "🌐 3X-UI",
    "mode_buttons_title": "Available buttons:",
    "command_system": "🖥 /system",
    "command_users": "👥 /users",
    "command_stats": "📊 /stats",
    "vpn_status_none": "You have not issued any VPN configuration yet.",
    "vpn_status_expired": "Your VPN configuration issued at {issued_at} has expired.",
    "vpn_qr_expired": "Sorry, your QR code has expired.",
    "vpn_status": (
        "VPN configuration is active.\n"
        "Expires at: {expires_at}\n"
        "Remaining: {days} days, {hours} hours, {minutes} minutes"
    ),
    "vpn_status_long": (
        "VPN configuration is active.\n"
        "Expiry period: more than one year."
    ),
    "vpn_usage_short": "Open a compatible VPN app (Streisand is recommended), import this QR code or configuration, select the new profile, and press Connect.\n\nFor more information about using VPN, read the “Help” section: /help",
    "vpn_help_link": "For information about using VPN, read the “Help” section: /help",
    "vpn_issued": (
        "VPN configuration issued\n\n"
        "Issued at: {issued_at}\n"
        "Valid for: {duration_days} days\n"
        "Expires at: {expires_at}"
    ),
    "vpn_request_extension": "Request extension",
    "vpn_request_reissue": "Request reissue",
    "vpn_reissue_requested": "Reissue request sent.",
    "vpn_reissue_pending": "A reissue request has already been sent.",
    "vpn_reissue_notification": (
        "QR code reissue request\n"
        "User: {name} (ID: <code>{telegram_id}</code>)\n"
        "Username: {username}\n"
        "Current QR code remaining: {remaining}\n"
        "Request sent: {requested_at}"
    ),
    "vpn_reissue_approved": "Your QR code has been reissued.\nNew expiry time: {expires_at}",
    "vpn_reissue_admin_approved": "QR code reissued for {name} (TG: <code>{telegram_id}</code>).",
    "vpn_reissue_declined": "Your QR code reissue request was declined.",
    "vpn_reissue_admin_reissued_alert": "QR code reissued",
    "vpn_reissue_old_key_disabled": "\n⚠️ The old key ({old_email}) was not deleted but was disabled in the panel. Please verify it.",
    "vpn_reissue_old_key_manual": "\n⚠️ The old key ({old_email}) could neither be deleted nor disabled; remove it from the panel manually.",
    "vpn_reissue_declined_alert": "Reissue declined",
    "vpn_reissue_failed": "Could not recreate the QR code. Please try again later.",
    "vpn_extension_sent": "Extension request was sent: {requested_at}",
    "vpn_extension_requested": "Extension request sent.",
    "vpn_extension_notification": (
        "QR code extension request\n"
        "User: {name} (ID: <code>{telegram_id}</code>)\n"
        "Username: {username}\n"
        "QR code remaining: {remaining}\n"
        "Request sent: {requested_at}"
    ),
    "vpn_extension_extended": "QR code extended by {hours} hours. New expiry: {expires_at}",
    "vpn_extension_approved": "Extension for {hours} hours has been approved.\nNew expiry time: {expires_at}\nRemaining: {remaining}",
    "vpn_extension_admin_approved": "Extension approved for {name} (TG: <code>{telegram_id}</code>)\nDuration: {hours} hours\nNew expiry: {expires_at}",
    "vpn_extension_declined": "Your QR code extension was declined by an administrator.",
    "vpn_extension_declined_alert": "Extension declined",
    "vpn_extension_declined_wait": "You can request another extension in {remaining}.",
    "vpn_extension_failed": "Could not extend the QR code. Please try again later.",
    "vpn_extension_traffic_limit": "The traffic limit is reached; the key cannot be extended.",
    "support_rate_limited": "Messages can be sent no more than once per hour. Try again in {remaining}.",
    "vpn_recreate_prompt": "Your QR code may have been deleted. Would you like to get a new one?",
    "vpn_recreate_yes": "Yes",
    "vpn_recreate_no": "No",
    "vpn_recreate_declined": "You can always try to get a new QR code again.",
    "admin_access_denied": "Administrator access is required.",
    "admin_system": (
        "Server status:\n"
        "CPU: {cpu_percent}% ({cpu_count} cores)\n"
        "{load_indicator} CPU load: 1 min — {cpu_1_min}% | 1 hour — {cpu_1_hour}% | 24 hours — {cpu_24_hours}%\n"
        "Uptime: {uptime}\n"
        "Memory: {memory_used} / {memory_total} MB ({memory_percent}%)\n"
        "Disk: {disk_used} / {disk_total} GB, free {disk_free} GB ({disk_percent}% used)"
    ),
    "admin_system_compact": (
        "⚙️ <b>System Information</b>\n\n"
        "Uptime: {uptime}\n"
        "CPU Usage: {cpu_percent}%\n"
        "Memory Usage: {memory_percent}% (Bot RSS: {bot_rss_mb} MB)\n"
        "Disk Space: {disk_percent}% used ({disk_path})"
    ),
    "admin_users_empty": "No registered users.",
    "admin_users_title": "Registered users: {count}",
    "admin_extension_requests": "Extension / reissue requests",
    "admin_extension_requests_empty": "There are no pending extension or reissue requests.",
    "admin_vpn_expired": "expired",
    "admin_vpn_lookup_failed": "could not retrieve",
    "admin_vpn_remaining": "{days}d {hours}h {minutes}m remaining",
    "admin_user_row": (
        "ID: <code>{telegram_id}</code>\n"
        "Name: {name}\n"
        "Registered: {registered_at}\n"
        "Language: {language}\n"
        "VPN issued: {issued_at}\n"
        "VPN expires: {expires_at}\n"
        "Status: {status}"
    ),
    "admin_stats": (
        "📊 Bot Statistics\n"
        "Users total: {total_users} / today: {registered_today}\n"
        "VPN issued total: {total_registrations} / today: {registrations_today}\n"
        "Active VPN: {active_vpn}"
    ),
    "admin_3xui_stats": (
        "🌐 3X-UI Statistics\n"
        "Inbound: {inbound_total} total, IDs: {inbound_ids}\n"
        "\n"
        "👤 3X-UI Clients\n"
        "{clients}\n"
        "Inactive clients: {inactive_clients}\n"
        "\n"
        "{groups}"
    ),
    "3xui_expired": "expired",
    "3xui_not_tg_client": "Not tg client",
    "3xui_remaining": "{days}d {hours}h remaining",
    "3xui_clients_empty": "No clients.",
    "3xui_active_clients_empty": "No active clients.",
    "3xui_groups_empty": "No groups.",
    "3xui_clients_truncated": "… showing 30 of {total}",
    "admin_3xui_stats_unavailable": "3X-UI statistics are temporarily unavailable.",
    "moderator_stats": (
        "Moderator statistics:\n"
        "Registered users today: {registered_today}\n"
        "Registered users total: {total_users}\n"
        "QR codes issued today: {qr_today}\n"
        "QR codes issued total: {total_qr}\n"
        "Active QR codes: {active_qr}\n"
        "Expired QR codes: {expired_qr}"
    ),
    "stats_users": (
        "👥 <b>Users Statistics</b>\n\n"
        "Total users: <b>{total_users}</b>\n"
        "New users today: <b>{new_users_today}</b>\n"
        "Active users today: <b>{active_users_today}</b>"
    ),
    "stats_users_admin": (
        "👥 User Statistics\n"
        "Total: {total_users} | Today: {new_users_today}\n"
        "Registered today: {today_users}\n"
        "QR requests total: {total_qr} | today: {qr_today}"
    ),
    "stats_users_today_empty": "nobody",
    "stats_donations": (
        "⭐ <b>Donation Statistics</b>\n\n"
        "Total: <b>{total_count}</b> donations, <b>{total_stars}</b> Stars\n"
        "Today: <b>{today_count}</b> donations, <b>{today_stars}</b> Stars\n\n"
        "{donors}"
    ),
    "stats_donors_empty": "No donations yet.",
    "stats_donor_line": "{name}: {count} donation(s), {stars} Stars",
    "stats_donors_all_title": "All donors:",
    "stats_donors_today_title": "Today:",
    "stats_expiring_empty": "No QR codes expire in the next 24 hours.",
    "stats_expiring_line": "• {name}: until {expires_at}",
    "stats_3xui_moderator": (
        "🌐 <b>3X-UI Statistics</b>\n\n"
        "QR codes issued total: <b>{total_qr}</b>\n"
        "QR codes issued today: <b>{qr_today}</b>\n"
        "Expiring in the next 24 hours: <b>{expiring_count}</b>\n"
        "{expiring}"
    ),
}