LANGUAGE_CODE = "ba"
LANGUAGE_NAME = "Башҡортса"
LANGUAGE_FLAG = "🏴‍☠️"

MESSAGES = {
    "remaining_with_hours": "{hours} сәғ {minutes} мин",
    "remaining_minutes": "{minutes} мин",
    "language_flag": LANGUAGE_FLAG,
    "language_name": LANGUAGE_NAME,
    "language_prompt": "Сәлам! Телде һайлағыҙ:\n\nHello! Choose your language:\n\nПривет! Выберите язык:",
    "language_ru": "Русский",
    "language_en": "English",
    "language_ba": "Башҡортса",
    "hello": "👋 Сәлам, {name}! Һайланған тел: {selected_language}.\nМин һеҙҙең 🏴‍☠️ пират VPN-йәрдәмсеһегеҙ! VPN-ды нисек ҡулланыу тураһында «Ярҙам» бүлегендә уҡығыҙ: /help",
    "welcome_back": "👋 Ҡайтып килгәнегеҙ менән, {name}!\nМин һеҙҙең 🏴‍☠️ пират VPN-йәрдәмсеһегеҙ! VPN-ды нисек ҡулланыу тураһында «Ярҙам» бүлегендә уҡығыҙ: /help",
    "not_specified": "Күрсәтелмәгән",
    "choose_language_first": "/start командаһы менән телде һайлағыҙ.",
    "vpn_register_error": "VPN-ды теркәп булманы. Һуңынан тағы ҡабатлап ҡарағыҙ.",
    "invalid_command": "Аңланманы. Дөрөҫ команданы ебәрегеҙ йәки /start-ты баҫығыҙ.",
    "invalid_language": "Көҙләнгән тел.",
    "command_help": "📖 Ярҙам",
    "command_vpn": "🔐 VPN",
    "command_language": "🌐 Тел",
    "command_donate": "⭐ Ярҙам итеү",
    "command_admin_message": "✉️ Админға яҙырға",
    "donate_title": "Проектты ярҙамлау",
    "donate_description": "Ярҙам сумманы һайлағыҙ.",
    "donate_10_stars": "⭐ 10",
    "donate_100_stars": "⭐ 100",
    "donate_500_stars": "⭐ 500",
    "donate_1000_stars": "⭐ 1000",
    "admin_message_prompt": "Администраторға йүнәлтелгән хәбәрегеҙҙе ебәрегеҙ.",
    "admin_message_cancel_hint": "Дауам итеү өсөн /start ебәрегеҙ.",
    "admin_message_saved": "Хәбәрегеҙ һаҡланды һәм администраторға ебәрелде.",
    "admin_message_invalid": "Хәбәр 1-ҙән 4000 символға тиклем булырға тейеш.",
    "admin_message_notification": (
        "Яңы ярҙам хәбәре\n"
        "Кемдән: {name} (ID: <code>{telegram_id}</code>)\n"
        "Username: {username}\n"
        "Ваҡыт: {created_at}\n\n"
        "{message}"
    ),
    "donation_saved": "{stars} Stars ярҙамы өсөн рәхмәт! Беҙ һеҙҙең өсөн эшләйбеҙ!",
    "vpn_help": (
        "📖 <b>VPN-ды тоташтырыу буйынса ярҙам</b>\n\n"
        "Тиҙ һәм тотороҡлы көйләү өсөн <b>Streisand</b>, <b>Hiddify</b> һәм <b>Happ</b> "
        "ҡушымталарын тәҡдим итәбеҙ. Улар VLESS Reality кеүек заманса протоколдарҙы ҡуллана.\n\n"
        "📲 <b>1-се аҙым. Ҡушымтаны ҡуйығыҙ</b>\n\n"
        "🍏 <b>Apple iPhone / iPad (iOS):</b>\n"
        "- <a href=\"https://apps.apple.com/us/app/streisand/id6450534064\">Streisand App Store-ҙан тейәү</a>\n"
        "- <a href=\"https://apps.apple.com/us/app/hiddify-proxy-vpn/id6596777532?platform=iphone\">Hiddify App Store-ҙан тейәү</a>\n"
        "- <a href=\"https://apps.apple.com/us/app/happ-proxy-utility/id6504287215\">Happ App Store-ҙан тейәү</a>\n\n"
        "🤖 <b>Android:</b>\n"
        "- <a href=\"https://play.google.com/store/apps/details?id=app.streisand.vpn\">Streisand Google Play-ҙан тейәү</a>\n"
        "- <a href=\"https://play.google.com/store/apps/details?id=app.hiddify.com\">Hiddify Google Play-ҙан тейәү</a>\n"
        "- <a href=\"https://play.google.com/store/apps/details?id=com.free.happ.proxy.vpn.servers\">Happ Google Play-ҙан тейәү</a>\n\n"
        "💡 Ҡушымталар һеҙҙең App Store төбәгендә булмаһа, "
        "<a href=\"https://telegra.ph/Smena-regiona-v-App-Store-12-04\">«App Store төбәген үҙгәртергә инструкцияны»</a> ҡулланығыҙ.\n\n"
        "━━━━━━━━━━━━━━━━\n\n"
        "🔑 <b>2-се аҙым. Килтерҙе алығыҙ</b>\n\n"
        "1. Боттың төп менюһына кире ҡайтығыҙ.\n"
        "2. <b>«VPN»</b> төймәһенә баҫығыҙ.\n"
        "3. Бот шәхси конфигурацияны булдырҙы һәм уны <b>QR-код</b> йәки <code>vless://</code> ссылкаһы тип ебәрәсәк.\n\n"
        "━━━━━━━━━━━━━━━━\n\n"
        "⚙️ <b>3-се аҙым. Конфигурацияны импортылағыҙ</b>\n\n"
        "1. <b>Streisand</b>, <b>Hiddify</b> йәки <b>Happ</b> ҡушымтанан асығыҙ.\n"
        "2. <b>«+»</b> йәки <b>«Конфигурация өҫтәргә» / «Яңы профиль»</b> төймәһенә баҫығыҙ.\n"
        "3. Импорт ысулын һайлағыҙ:\n"
        "   • <b>QR-кодты сканлау:</b> камераға рөхсәт бирегеҙ һәм Telegram-тағы QR-кодҡа камераны күрһәтегеҙ.\n"
        "   • <b>Буферҙан:</b> <code>vless://</code> ссылкаһын күсереп, ҡушымтаға импортылағыҙ.\n"
        "4. Яңы профилде һайлағыҙ һәм теләк булһа исемен үҙгәртә алаһығыҙ.\n\n"
        "━━━━━━━━━━━━━━━━\n\n"
        "🚀 <b>4-се аҙым. Тоташтырыуҙы һүндерегеҙ</b>\n\n"
        "1. <b>«Тоташтырыу»</b> / <b>«Башлау»</b> төймәһенә баҫығыҙ.\n"
        "2. Беренсе запускта VPN-конфигурацияһын өҫтәүгә рөхсәт бирегеҙ.\n"
        "3. Статус «Тоташҡан» булыуын тикшерегеҙ.\n\n"
        "━━━━━━━━━━━━━━━━\n\n"
        "🛠️ <b>Интернет эшләмәһә нимә эшләргә?</b>\n\n"
        "- Wi-Fi һәм мобиль интернет араһында күсерегеҙ һәм ҡабатлап тоташығыҙ.\n"
        "- Яңы конфигурация өсөн ботта <b>«VPN»</b> төймәһенә баҫығыҙ."
    ),
    "admin_available_commands": (
        "Администратор/модератор командалары:\n"
        "/system — сервер йөклөгө\n"
        "/users — теркәлгән ҡулланыусылар\n"
        "/stats — бот статистикаһы"
    ),
    "role_user": "👤 Ҡулланыусы",
    "role_moderator": "🛡 Модератор",
    "role_admin": "👑 Администратор",
    "role_changed": "Режим үҙгәрҙе: {role}",
    "role_switch_title": "🔄 Режимды үҙгәртеү:",
    "moderator_stats_button": "📊 Статистика",
    "stats_users_button": "👥 Ҡулланыусылар",
    "stats_donations_button": "⭐ Донаттар",
    "stats_3xui_button": "🌐 3X-UI",
    "mode_buttons_title": "Һайланды төймәләр:",
    "command_system": "🖥 /system",
    "command_users": "👥 /users",
    "command_stats": "📊 /stats",
    "vpn_status_none": "Һеҙ әлегә VPN конфигурацияһын алмайһығыҙ.",
    "vpn_status_expired": "{issued_at} сығымында бирелгән VPN конфигурацияһы иҫке төшкән.",
    "vpn_qr_expired": "Ғәфү итегеҙ, QR-кодығыҙҙың ваҡыты үткән.",
    "vpn_status": (
        "VPN конфигурацияһы әүҙем.\n"
        "Вақыты бөтөү: {expires_at}\n"
        "Ҡалған: {days} көн, {hours} сәғәт, {minutes} минут"
    ),
    "vpn_status_long": (
        "VPN конфигурацияһы әүҙем.\n"
        "Батырға срок — бер йылдан ашыу."
    ),
    "vpn_usage_short": "Ярашлы VPN ҡушымтаһын асығыҙ (Streisand-ты ҡулланыу тәҡдим ителә), был QR-кодты йәки конфигурацияны импортылағыҙ, яңы профилде һайлағыҙ һәм «Тоташтырыу» төймәһенә баҫығыҙ.\n\nVPN-ды нисек ҡулланыу тураһында ентеклерәк «Ярҙам» бүлегендә уҡып була: /help",
    "vpn_help_link": "VPN-ды нисек ҡулланыу хаҡында «Ярҙам» бүлегендә уҡығыҙ: /help",
    "vpn_issued": (
        "VPN конфигурацияһы бирелде\n\n"
        "Бирелгәс: {issued_at}\n"
        "Ваҡыты: {duration_days} көн\n"
        "Ваҡыты бөтөү: {expires_at}"
    ),
    "vpn_request_extension": "Оҙайтма һорарға",
    "vpn_request_reissue": "Яңынан сығарыуҙы һорарға",
    "vpn_reissue_requested": "Яңынан сығарыу һоратыуы ебәрелде.",
    "vpn_reissue_pending": "Яңынан сығарыу һоратыуы ебәрелгән.",
    "vpn_reissue_notification": (
        "QR-кодты яңынан сығарыу һоратыуы\n"
        "Ҡулланыусы: {name} (ID: <code>{telegram_id}</code>)\n"
        "Username: {username}\n"
        "Хәҙерге QR-кодҡа ҡалған: {remaining}\n"
        "Һоратыу ебәрелде: {requested_at}"
    ),
    "vpn_reissue_approved": "QR-код яңынан сығарылды.\nЯңы тамамланыу ваҡыты: {expires_at}",
    "vpn_reissue_admin_approved": "QR-код {name} өсөн яңынан сығарылды (TG: <code>{telegram_id}</code>).",
    "vpn_reissue_declined": "QR-кодты яңынан сығарыу һоратыуы кире ҡағылды.",
    "vpn_reissue_admin_reissued_alert": "QR-код яңынан сығарылды",
    "vpn_reissue_old_key_disabled": "\n⚠️ Иҫке ключ ({old_email}) юйылманы, әммә панелде һүндерелде. Панелде тикшерегеҙ.",
    "vpn_reissue_old_key_manual": "\n⚠️ Иҫке ключты ({old_email}) юйып та, һүндереп тә алмаҫбыҙ — уны панелде ҡулдан юйығыҙ.",
    "vpn_reissue_declined_alert": "Яңынан сығарыу кире ҡағылды",
    "vpn_reissue_failed": "QR-кодты яңынан сығарып булманы, һуңыраҡ тағы ҡабатлап ҡарағыҙ.",
    "vpn_extension_sent": "Оҙайтыуға һоратыу ебәрелде: {requested_at}",
    "vpn_extension_requested": "Оҙайтыуға һоратыу ебәрелде.",
    "vpn_extension_notification": (
        "QR-кодты оҙайтыу һоратыуы\n"
        "Ҡулланыусы: {name} (ID: <code>{telegram_id}</code>)\n"
        "Username: {username}\n"
        "QR-код тамамланырға ҡалған: {remaining}\n"
        "Һоратыу ебәрелде: {requested_at}"
    ),
    "vpn_extension_extended": "QR-код {hours} сәғәткә оҙайтылды. Яңы ваҡыты: {expires_at}",
    "vpn_extension_approved": "{hours} сәғәт оҙайтыу раҫланды.\nЯңы тамамланыу ваҡыты: {expires_at}\nҠалған: {remaining}",
    "vpn_extension_admin_approved": "Оҙайтыу раҫланды: {name} (TG: <code>{telegram_id}</code>)\nВаҡыт: {hours} сәғәт\nЯңы ваҡыты: {expires_at}",
    "vpn_extension_declined": "QR-кодты оҙайтыу администратор тарафынан кире ҡағылды.",
    "vpn_extension_declined_alert": "Оҙайтыу кире ҡағылды",
    "vpn_extension_declined_wait": "Яңы оҙайтыу һоратыуын {remaining} һуң ебәреп була.",
    "vpn_extension_failed": "QR-кодты оҙайтып булманы. Һуңынан тағы ҡарағыҙ.",
    "vpn_extension_traffic_limit": "Трафик лимиты тулды — ключты оҙайтып булмай.",
    "support_rate_limited": "Хәбәрҙәр 1 сәғәттә бер тапҡырҙан күберәк ебәрелмәй. {remaining} һуң ҡабатлап була.",
    "vpn_recreate_prompt": "QR-код юйылған булыуы мөмкин. Яңы QR-код алғығыҙ киләме?",
    "vpn_recreate_yes": "Эйе",
    "vpn_recreate_no": "Юҡ",
    "vpn_recreate_declined": "Яңы QR-код алырға һәр ваҡыт тағы ҡабатлап ҡарай алаһығыҙ.",
    "admin_access_denied": "Бөҙәре команда өсөн администратор хоҡуғы кәрәк.",
    "admin_system": (
        "Сервер торошо:\n"
        "CPU: {cpu_percent}% ({cpu_count} ядро)\n"
        "{load_indicator} Йөк: 1 минут — {cpu_1_min}% | 1 сәғәт — {cpu_1_hour}% | 24 сәғәт — {cpu_24_hours}%\n"
        "Эшләү ваҡыты: {uptime}\n"
        "Хәтер: {memory_used} / {memory_total} МБ ({memory_percent}%)\n"
        "Диск: {disk_used} / {disk_total} ГБ, буш {disk_free} ГБ ({disk_percent}% тулған)"
    ),
    "admin_system_compact": (
        "⚙️ <b>Система мәғлүмәте</b>\n\n"
        "Эшләү ваҡыты: {uptime}\n"
        "CPU ҡулланыу: {cpu_percent}%\n"
        "Хәтер ҡулланыу: {memory_percent}% (Bot RSS: {bot_rss_mb} МБ)\n"
        "Диск: {disk_percent}% тулған ({disk_path})"
    ),
    "admin_users_empty": "Теркәлгән ҡулланыусылар юҡ.",
    "admin_users_title": "Теркәлгән ҡулланыусылар: {count}",
    "admin_extension_requests": "Оҙайтыу / яңынан сығарыу һоратыуҙары",
    "admin_extension_requests_empty": "Сиҙелмәгән оҙайтыу һәм яңынан сығарыу һоратыуҙары юҡ.",
    "admin_vpn_expired": "ваҡыты бөткән",
    "admin_vpn_lookup_failed": "алыу мөмкин түгел",
    "admin_vpn_remaining": "тағы {days} көн {hours} сәғәт {minutes} минут",
    "admin_user_row": (
        "ID: <code>{telegram_id}</code>\n"
        "Исем: {name}\n"
        "Теркәлгән: {registered_at}\n"
        "Тел: {language}\n"
        "VPN бирелгән: {issued_at}\n"
        "VPN ваҡыты бөтә: {expires_at}\n"
        "Торошо: {status}"
    ),
    "admin_stats": (
        "📊 Бот статистикаһы\n"
        "Ҡулланыусылар барыһы: {total_users} / бөгөн: {registered_today}\n"
        "VPN барыһы бирелгән: {total_registrations} / бөгөн: {registrations_today}\n"
        "Әүҙем VPN: {active_vpn}"
    ),
    "admin_3xui_stats": (
        "🌐 3X-UI статистикаһы\n"
        "Inbound: барлығы {inbound_total}, ID: {inbound_ids}\n"
        "\n"
        "👤 3X-UI клиенттары\n"
        "{clients}\n"
        "Әүҙем булмаған клиенттар: {inactive_clients}\n"
        "\n"
        "{groups}"
    ),
    "3xui_expired": "ваҡыты үткән",
    "3xui_not_tg_client": "Not tg client",
    "3xui_remaining": "тағы {days} көн {hours} сәғәт",
    "3xui_clients_empty": "Клиенттар юҡ.",
    "3xui_active_clients_empty": "Әүҙем клиенттар юҡ.",
    "3xui_groups_empty": "Төркөмдәр юҡ.",
    "3xui_clients_truncated": "… 30 из {total} күрһәтелгән",
    "admin_3xui_stats_unavailable": "3X-UI статистикаһы ваҡытлыса асылмай.",
    "moderator_stats": (
        "Модератор статистикаһы:\n"
        "Бөгөн теркәлгән ҡулланыусылар: {registered_today}\n"
        "Барыһы теркәлгән ҡулланыусылар: {total_users}\n"
        "Бөгөн бирелгән QR-кодтар: {qr_today}\n"
        "Барыһы бирелгән QR-кодтар: {total_qr}\n"
        "Әүҙем QR-кодтар: {active_qr}\n"
        "Ваҡыты үткән QR-кодтар: {expired_qr}"
    ),
    "stats_users": (
        "👥 <b>Ҡулланыусылар статистикаһы</b>\n\n"
        "Барыһы ҡулланыусылар: <b>{total_users}</b>\n"
        "Бөгөн яңы ҡулланыусылар: <b>{new_users_today}</b>\n"
        "Бөгөн әүҙем ҡулланыусылар: <b>{active_users_today}</b>"
    ),
    "stats_users_admin": (
        "👥 Ҡулланыусылар статистикаһы\n"
        "Барыһы: {total_users} | Бөгөн: {new_users_today}\n"
        "Бөгөн теркәлгәндәр: {today_users}\n"
        "QR һорағандар барыһы: {total_qr} | бөгөн: {qr_today}"
    ),
    "stats_users_today_empty": "бер кем ҙә",
    "stats_donations": (
        "⭐ <b>Донат статистикаһы</b>\n\n"
        "Барыһы: <b>{total_count}</b> донат, <b>{total_stars}</b> Stars\n"
        "Бөгөн: <b>{today_count}</b> донат, <b>{today_stars}</b> Stars\n\n"
        "{donors}"
    ),
    "stats_donors_empty": "Әлегә донаттар юҡ.",
    "stats_donor_line": "{name}: {count} донат, {stars} Stars",
    "stats_donors_all_title": "Барлыҡ донаторҙар:",
    "stats_donors_today_title": "Бөгөн:",
    "stats_expiring_empty": "Яраҡлығы киләһе 24 сәғәттә бөтөүсе QR-код юҡ.",
    "stats_expiring_line": "• {name}: {expires_at} тиклем",
    "stats_3xui_moderator": (
        "🌐 <b>3X-UI статистикаһы</b>\n\n"
        "Барлығы бирелгән QR-кодтар: <b>{total_qr}</b>\n"
        "Бөгөн бирелгән QR-кодтар: <b>{qr_today}</b>\n"
        "Яраҡлығы киләһе 24 сәғәттә бөтөү: <b>{expiring_count}</b>\n"
        "{expiring}"
    ),
}
