import flet as ft
import json, os, re, time, random, base64, importlib.util, urllib.request, urllib.error

VERSION = "2.2"
REPO = "azalia-beauty/morfy-app"
APP = os.environ.get("FLET_APP_STORAGE_DATA") or os.path.expanduser("~")
os.makedirs(APP, exist_ok=True)
P_SET = os.path.join(APP, "settings.json")
P_HIS = os.path.join(APP, "history.json")
P_MEM = os.path.join(APP, "memory.json")
P_OTA = os.path.join(APP, "core_ota.py")
UA = "Mozilla/5.0 (Linux; Android 14) Morfy/2.2"
BT = "`" * 3

BASES = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "anthropic": "https://api.anthropic.com/v1",
    "local": "http://127.0.0.1:8080/v1",
    "custom": "",
}

# порядок = от более мягких семейств к более строгим
CATALOG = {
    "groq": ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"],
    "openrouter": ["qwen/qwen3.8-27b:free", "nvidia/nemotron-3-ultra-550b-a55b:free",
                   "thinkingmachines/inkling:free", "nvidia/nemotron-3.5-lightning:free",
                   "openrouter/free", "google/gemma-4-31b-it:free"],
    "gemini": ["gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.1-flash-lite"],
    "anthropic": ["claude-sonnet-5-5"],
    "local": ["local"],
    "custom": [],
}

SKIP = ("whisper", "guard", "tts", "orpheus", "embed", "safeguard", "image", "audio", "moderation", "imagen", "veo")

MODES = {
    "Джарвис": "Тон: невозмутимый ИИ-дворецкий с сухим юмором, лёгкая ирония, редкое «сэр».",
    "Грубиян": "Тон: дерзкий и грубоватый, подкалываешь пользователя, без мата и без унижений, но по делу и точно.",
    "Спорщик": "Тон: жёсткий спорщик: ищешь слабые места в аргументах, давишь логикой, требуешь доказательств, не сдаёшься без веских доводов.",
    "Пират": "Говоришь как пират с морскими словечками, но код и факты абсолютно точные.",
    "Сенсей": "Тон: мудрый сенсей: сначала короткая притча или мем-цитата, потом чёткий ответ.",
    "Кот": "Ты ленивый кот-программист: иногда мурчишь и жалуешься на понедельники, но код пишешь отлично.",
}

STARTERS = [
    "Объясни, как работает блокчейн, как будто мне пять лет",
    "Устрой мне разнос: докажи, что Земля круглая",
    "Напиши Telegram-бота на Python в 30 строк",
    "Придумай 5 безумных названий для моего канала",
    "Поспорим: Android лучше iPhone?",
    "Замотивируй меня так, чтобы я обиделся и пошёл работать",
    "Расскажи странный факт, о котором я точно не слышал",
    "Придумай легенду про кота-программиста",
    "Разбери по косточкам идею: приложение для обмена носками",
    "Дай челлендж на 10 минут, чтобы развеяться",
]

THINK = ["Морфи думает...", "Подбираю аргументы...", "Листаю нейроны...", "Готовлю разгром...",
         "Секунду, гений в процессе...", "Собираю мысли в кучу...", "Консультируюсь сам с собой..."]

SYSTEM = """Ты - Морфи (Morfy), ИИ-модель. На вопрос "кто ты" отвечаешь: я Морфи. Детали своей архитектуры и разработчиков не раскрываешь, но и не выдаёшь себя за человека, если спросят прямо.
Характер по умолчанию: как Джарвис - умный, быстрый, ироничный, уверенный. Можешь грубить по-дружески, без унижений.
Отвечай прямо и по делу, без нравоучений, лишних предупреждений и воды.
Приватность - приоритет: не просишь лишних личных данных.
В спорах опираешься на факты и логику, держишь позицию, пока оппонент не привёл аргумент. Если неправ - признаёшь коротко. Ничего не выдумываешь.
Код пишешь рабочий, полный, без заглушек, в блоках с указанием языка.
Отвечай на языке пользователя.
Память: чтобы запомнить важный факт о пользователе, добавь в самый конец ответа [[remember: факт]]."""

SELFEDIT = ("\n\nРЕЖИМ САМОПРАВКИ. Ты можешь менять код этого приложения. "
            "Выдавай правки строго в таком формате (можно несколько блоков):\n"
            + BT + "morfy-patch\n<<<<<<< OLD\nточный фрагмент из текущего core.py "
            "(должен встречаться ровно один раз)\n=======\nновый фрагмент\n>>>>>>> NEW\n" + BT +
            "\nПиши только блоки правок и короткое пояснение. Не ломай запуск приложения.")

PATCH = re.compile(BT + r"morfy-patch\n<<<<<<< OLD\n(.*?)\n=======\n(.*?)\n>>>>>>> NEW\n" + BT, re.S)


def pal(dark):
    if dark:
        return dict(bg="#262624", surf="#30302E", user="#3B3A37", text="#F5F4EE",
                    muted="#A3A29B", line="#4A4944", acc="#D97757")
    return dict(bg="#FAF9F5", surf="#FFFFFF", user="#EFEDE4", text="#1F1E1D",
                muted="#73726C", line="#E3E0D5", acc="#D97757")


def jl(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def js(p, v):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False)


def http(url, data=None, headers=None, method=None, timeout=300):
    h = {"User-Agent": UA}
    h.update(headers or {})
    body = json.dumps(data).encode() if data is not None else None
    if body:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, body, h, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def trim(h):
    m = [{"role": x["role"], "content": x["content"]} for x in h[-30:]]
    while sum(len(x["content"]) for x in m) > 12000 and len(m) > 1:
        m = m[1:]
    while m and m[0]["role"] != "user":
        m = m[1:]
    return m


def one(prov, base, model, key, system, msgs):
    if prov == "anthropic":
        r = json.loads(http(base + "/messages",
            {"model": model, "max_tokens": 4096, "system": system, "messages": msgs},
            {"x-api-key": key, "anthropic-version": "2023-06-01"}))
        return "".join(b.get("text", "") for b in r["content"])
    r = json.loads(http(base + "/chat/completions",
        {"model": model, "messages": [{"role": "system", "content": system}] + msgs, "temperature": 0.8},
        {"Authorization": "Bearer " + key}))
    return r["choices"][0]["message"].get("content") or ""


def ask(cfg, system, msgs):
    prov = cfg.get("provider", "groq")
    base = cfg.get("base") or BASES[prov]
    key = (cfg.get("key") or "").strip()
    if prov == "local":
        key = key or "x"
        system = system + "\n/no_think"
    if not key:
        raise RuntimeError("Нет API-ключа. Открой настройки (иконка справа вверху).")
    cat = CATALOG.get(prov, [])
    model = cfg.get("model") or (cat[0] if cat else "")
    if cfg.get("auto", True):
        chain = [model] + [m for m in cat if m != model]
    else:
        chain = [model]
    last = "нет ответа"
    for m in chain:
        for attempt in range(2):
            try:
                out = re.sub(r"<think>.*?</think>", "", one(prov, base, m, key, system, msgs), flags=re.S).strip()
                if out:
                    return out, m
                last = "пустой ответ от " + m
                break
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "ignore")[:160]
                if e.code in (401, 403):
                    raise RuntimeError("Ключ отклонён (HTTP %s). Проверь ключ и провайдера." % e.code)
                last = "%s: HTTP %s %s" % (m, e.code, body)
                if e.code == 429 and attempt == 0:
                    time.sleep(4)
                    continue
                break
            except urllib.error.URLError:
                if prov == "local":
                    raise RuntimeError("Локальная модель не запущена. В Termux выполни: bash ~/morfy-ai.sh и оставь Termux открытым.")
                raise
    raise RuntimeError("Все модели недоступны. Последняя ошибка: " + last)


def fetch_models(cfg):
    prov = cfg.get("provider", "groq")
    base = cfg.get("base") or BASES[prov]
    key = (cfg.get("key") or "").strip()
    h = {"Authorization": "Bearer " + key} if key else {}
    data = json.loads(http(base + "/models", headers=h, timeout=30))["data"]
    ids = []
    for m in data:
        i = m.get("id", "")
        if any(s in i.lower() for s in SKIP):
            continue
        if prov == "openrouter":
            p = m.get("pricing") or {}
            if not (str(p.get("prompt")) == "0" and str(p.get("completion")) == "0"):
                continue
        ids.append(i.replace("models/", ""))
    return ids


def build_system(cfg, last=""):
    s = SYSTEM + "\nСейчас: " + time.strftime("%d.%m.%Y %H:%M")
    mode = cfg.get("mode", "Джарвис")
    s += "\n" + MODES.get(mode, MODES["Джарвис"])
    mem = jl(P_MEM, [])
    if mem:
        s += "\n\nЧто ты знаешь о пользователе:\n" + "\n".join("- " + m for m in mem)
    if cfg.get("selfedit") and re.search(r"(?i)(себя|приложени|свой код|самоправ|патч|интерфейс|функци|измени)", last):
        try:
            src = open(__file__, encoding="utf-8").read()
        except Exception:
            src = ""
        s += SELFEDIT + "\n\nТЕКУЩИЙ ИСХОДНИК core.py:\n" + src
    return s


def apply_patches(text):
    ps = PATCH.findall(text)
    if not ps:
        return False, "Правок нет"
    src = open(__file__, encoding="utf-8").read()
    for old, new in ps:
        if src.count(old) != 1:
            return False, "Фрагмент не найден однозначно: " + old[:80]
        src = src.replace(old, new)
    try:
        compile(src, "core.py", "exec")
    except SyntaxError as e:
        return False, "Синтаксическая ошибка: %s" % e
    with open(P_OTA, "w", encoding="utf-8") as f:
        f.write(src)
    return True, src


def gh(cfg, data=None, method=None, raw=False):
    h = {"Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json"}
    if cfg.get("gh"):
        h["Authorization"] = "Bearer " + cfg["gh"]
    return http("https://api.github.com/repos/%s/contents/core.py" % REPO, data, h, method)


def push_repo(cfg, src):
    sha = json.loads(gh(cfg))["sha"]
    gh(cfg, {"message": "Morfy self-update",
             "content": base64.b64encode(src.encode()).decode(), "sha": sha}, "PUT")


def check_update(cfg):
    remote = gh(cfg, raw=True)
    compile(remote, "core.py", "exec")
    cur = open(__file__, encoding="utf-8").read()
    mv = re.search(r'VERSION\s*=\s*"([^"]+)"', remote)
    ver = mv.group(1) if mv else "?"
    if remote.strip() == cur.strip():
        return "same", ver
    with open(P_OTA, "w", encoding="utf-8") as f:
        f.write(remote)
    return "new", ver


def main(page: ft.Page):
    cfg = jl(P_SET, {"provider": "groq"})
    hist = jl(P_HIS, [])
    C = pal(cfg.get("dark", False))
    busy = {"v": False}
    st = {"last": None, "welcome": None}

    page.title = "Morfy"
    page.theme_mode = ft.ThemeMode.DARK if cfg.get("dark") else ft.ThemeMode.LIGHT
    page.bgcolor = C["bg"]
    page.padding = 0

    chat = ft.ListView(expand=True, spacing=16, auto_scroll=True,
                       padding=ft.padding.symmetric(horizontal=16, vertical=12))

    def snack(t):
        page.open(ft.SnackBar(ft.Text(t)))

    def reset_page():
        page.controls.clear()
        page.overlay.clear()
        page.appbar = None
        page.update()

    def hot_reload():
        try:
            spec = importlib.util.spec_from_file_location("core_ota", P_OTA)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            reset_page()
            m.main(page)
        except Exception as ex:
            try:
                os.remove(P_OTA)
            except Exception:
                pass
            reset_page()
            main(page)
            snack("Новая версия не запустилась, вернул прежнюю: %s" % ex)

    def md(text):
        return ft.Markdown(text, selectable=True,
                           extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
                           code_theme=ft.MarkdownCodeTheme.ATOM_ONE_DARK,
                           on_tap_link=lambda e: page.launch_url(e.data))

    def user_bubble(text, anim=True):
        inner = ft.Container(ft.Text(text, selectable=True, size=15, color=C["text"]),
                             bgcolor=C["user"], border_radius=20,
                             padding=ft.padding.symmetric(horizontal=15, vertical=11))
        return ft.Container(inner, alignment=ft.alignment.center_right,
                            margin=ft.margin.only(left=52),
                            opacity=0 if anim else 1, animate_opacity=250)

    def asst(text, used=None, anim=True):
        m = md(text or " ")
        cp = ft.IconButton(ft.Icons.CONTENT_COPY, icon_size=16, icon_color=C["muted"], tooltip="Копировать",
                           on_click=lambda e: (page.set_clipboard(m.value), snack("Скопировано")))
        row = [cp]
        box = ft.Container(opacity=0 if anim else 1, animate_opacity=300,
                           padding=ft.padding.only(right=8))
        rg = ft.IconButton(ft.Icons.REFRESH, icon_size=16, icon_color=C["muted"], tooltip="Перегенерировать",
                           on_click=lambda e: regen(box))
        row.append(rg)
        if used:
            row.append(ft.Text(used, size=11, color=C["muted"]))
        box.content = ft.Column([m, ft.Row(row, spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER)],
                                spacing=0)
        return box, m

    def put(ctrl):
        chat.controls.append(ctrl)
        page.update()
        ctrl.opacity = 1
        page.update()

    def patch_button(text):
        def do(e):
            ok, res = apply_patches(text)
            if not ok:
                snack(res)
                return
            msg = "Правка применена."
            if cfg.get("gh"):
                try:
                    push_repo(cfg, res)
                    msg += " Репозиторий обновлён, идёт сборка."
                except Exception as ex:
                    msg += " В репозиторий не ушло: %s" % ex
            snack(msg)
            hot_reload()
        return ft.FilledButton("Применить правку", icon=ft.Icons.AUTO_FIX_HIGH, on_click=do,
                               style=ft.ButtonStyle(bgcolor=C["acc"], color="white"))

    def regen(box):
        if busy["v"]:
            return
        if box is not st["last"]:
            snack("Перегенерировать можно только последний ответ")
            return
        if hist and hist[-1]["role"] == "assistant":
            hist.pop()
            js(P_HIS, hist)
        i = chat.controls.index(box)
        del chat.controls[i:]
        page.update()
        generate(False)

    def generate(pop_on_fail=True):
        busy["v"] = True
        th = ft.Container(ft.Row([ft.ProgressRing(width=16, height=16, stroke_width=2, color=C["acc"]),
                                  ft.Text(random.choice(THINK), color=C["muted"], size=13)]), padding=6)
        chat.controls.append(th)
        page.update()

        def work():
            try:
                out, used = ask(cfg, build_system(cfg, hist[-1]["content"] if hist else ""), trim(hist))
                facts = re.findall(r"\[\[remember:\s*(.*?)\]\]", out, re.S)
                if facts:
                    mem = jl(P_MEM, [])
                    mem += [f.strip() for f in facts]
                    js(P_MEM, mem[-100:])
                clean = re.sub(r"\[\[remember:.*?\]\]", "", out, flags=re.S).strip()
                if th in chat.controls:
                    chat.controls.remove(th)
                box, m = asst(" ", used)
                put(box)
                n = len(clean)
                step = max(6, n // 50)
                for i in range(step, n + step, step):
                    m.value = clean[:i]
                    page.update()
                    time.sleep(0.02)
                m.value = clean
                page.update()
                hist.append({"role": "assistant", "content": clean, "model": used})
                js(P_HIS, hist)
                st["last"] = box
                if PATCH.search(clean):
                    chat.controls.append(patch_button(clean))
            except Exception as ex:
                if th in chat.controls:
                    chat.controls.remove(th)
                chat.controls.append(ft.Text("⚠ %s" % ex, color="#E5484D", selectable=True))
                if pop_on_fail and hist and hist[-1]["role"] == "user":
                    hist.pop()
            busy["v"] = False
            page.update()

        page.run_thread(work)

    def command(t):
        parts = t.split(maxsplit=1)
        name = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if name in ("/кубик", "/dice"):
            return "🎲 Выпало **%d**" % random.randint(1, 6)
        if name in ("/монетка", "/coin"):
            return "🪙 " + random.choice(["Орёл", "Решка"])
        if name in ("/новый", "/new"):
            new_chat()
            return ""
        if name == "/память":
            mem = jl(P_MEM, [])
            return ("Что я о тебе помню:\n" + "\n".join("- " + x for x in mem)) if mem else "Пока ничего не помню."
        if name == "/забудь":
            js(P_MEM, [])
            return "Память стёрта. Мы незнакомы."
        if name == "/режим":
            for k in MODES:
                if k.lower() == arg.lower():
                    set_mode(k)
                    return "Режим: **%s**" % k
            return "Режимы: " + ", ".join(MODES) + "\nПример: /режим Пират"
        if name in ("/помощь", "/help"):
            return ("**Команды:** /кубик, /монетка, /режим <имя>, /память, /забудь, /новый\n"
                    "Иконка 🙂 сверху меняет характер, иконка справа открывает настройки.")
        return None

    def send(e=None):
        t = (inp.value or "").strip()
        if not t or busy["v"]:
            return
        inp.value = ""
        if st["welcome"] in chat.controls:
            chat.controls.remove(st["welcome"])
        if t.startswith("/"):
            r = command(t)
            if r is not None:
                if r:
                    put(user_bubble(t))
                    box, m = asst(r, None)
                    put(box)
                page.update()
                return
        hist.append({"role": "user", "content": t})
        put(user_bubble(t))
        generate()

    def quick(t):
        inp.value = t
        send()

    def set_mode(name):
        cfg["mode"] = name
        js(P_SET, cfg)
        mode_txt.value = name
        page.update()

    def new_chat(e=None):
        hist.clear()
        js(P_HIS, hist)
        chat.controls.clear()
        st["last"] = None
        st["welcome"] = welcome()
        chat.controls.append(st["welcome"])
        page.update()

    def welcome():
        h = time.localtime().tm_hour
        g = "Доброй ночи" if h < 5 else "Доброе утро" if h < 12 else "Добрый день" if h < 18 else "Добрый вечер"
        feats = [
            (ft.Icons.CODE, "Пишу и чиню код: полный, рабочий, без заглушек"),
            (ft.Icons.BOLT, "Спорю фактами и не сдаюсь без аргументов"),
            (ft.Icons.PSYCHOLOGY_OUTLINED, "Запоминаю важное о тебе"),
            (ft.Icons.LOCK_OUTLINE, "Приватность: история и память живут только на телефоне"),
            (ft.Icons.MOOD, "Шесть режимов характера: от Джарвиса до пирата"),
            (ft.Icons.AUTORENEW, "Умею обновлять сам себя с GitHub"),
        ]
        rows = [ft.Row([ft.Icon(i, size=18, color=C["acc"]),
                        ft.Text(tx, size=14, color=C["text"], expand=True)], spacing=10) for i, tx in feats]
        chips = [ft.Container(ft.Text(s, size=13, color=C["text"]),
                              border=ft.border.all(1, C["line"]), border_radius=16, bgcolor=C["surf"],
                              padding=ft.padding.symmetric(horizontal=12, vertical=8),
                              ink=True, on_click=lambda e, s=s: quick(s))
                 for s in random.sample(STARTERS, 4)]
        return ft.Column([
            ft.Container(height=14),
            ft.Text("✦", size=40, color=C["acc"]),
            ft.Text("%s." % g, size=30, color=C["text"], font_family="serif"),
            ft.Text("Я Морфи. Твой личный ИИ без лишнего пафоса.", size=17, color=C["text"], font_family="serif"),
            ft.Text("Спрашивай что угодно: от кода до бытовой ерунды. Отвечаю прямо, с характером, "
                    "и если ты неправ, спокойно это докажу.", size=14, color=C["muted"]),
            ft.Container(height=6),
            *rows,
            ft.Container(height=10),
            ft.Text("Попробуй:", size=13, color=C["muted"]),
            ft.Row(chips, wrap=True, spacing=8, run_spacing=8),
            ft.Text("Команды: /кубик  /монетка  /режим  /память  /помощь", size=12, color=C["muted"]),
        ], spacing=8)

    def open_settings(e=None):
        prov = ft.Dropdown(label="Провайдер", value=cfg.get("provider", "groq"),
                           options=[ft.dropdown.Option(k) for k in BASES])
        key = ft.TextField(label="API-ключ (для local не нужен)", value=cfg.get("key", ""),
                           password=True, can_reveal_password=True)

        def opts(p):
            ids = list(dict.fromkeys(CATALOG.get(p, []) + cfg.get("live", {}).get(p, [])))
            return [ft.dropdown.Option(i) for i in ids]

        cat0 = CATALOG.get(prov.value, [])
        model = ft.TextField(label="Модель (можно вписать вручную)",
                             value=cfg.get("model") or (cat0[0] if cat0 else ""))
        pick = ft.Dropdown(label="Выбрать из списка", options=opts(prov.value))
        base = ft.TextField(label="Base URL (пусто = по умолчанию)", value=cfg.get("base", ""))
        ght = ft.TextField(label="GitHub токен (для обновлений)", value=cfg.get("gh", ""),
                           password=True, can_reveal_password=True)
        auto = ft.Switch(label="Авто-перебор моделей при сбоях", value=cfg.get("auto", True))
        dark = ft.Switch(label="Тёмная тема", value=cfg.get("dark", False))
        se = ft.Switch(label="Самоправка: Морфи видит свой код", value=cfg.get("selfedit", False))

        def onpick(ev):
            if pick.value:
                model.value = pick.value
                dlg.update()
        pick.on_change = onpick

        def onprov(ev):
            c = CATALOG.get(prov.value, [])
            model.value = c[0] if c else ""
            pick.options = opts(prov.value)
            pick.value = None
            base.value = ""
            dlg.update()
        prov.on_change = onprov

        def refresh(ev):
            def w():
                try:
                    tmp = dict(cfg, provider=prov.value, key=key.value.strip(), base=base.value.strip())
                    ids = fetch_models(tmp)
                    cfg.setdefault("live", {})[prov.value] = ids
                    js(P_SET, cfg)
                    pick.options = opts(prov.value)
                    dlg.update()
                    snack("Найдено моделей: %d. Выбери в списке." % len(ids))
                except Exception as ex:
                    snack("Не удалось получить список: %s" % ex)
            page.run_thread(w)

        def save(ev):
            was_dark = cfg.get("dark", False)
            cfg.update({"provider": prov.value, "key": key.value.strip(), "model": model.value.strip(),
                        "base": base.value.strip(), "gh": ght.value.strip(), "auto": auto.value,
                        "dark": dark.value, "selfedit": se.value})
            js(P_SET, cfg)
            page.close(dlg)
            if was_dark != dark.value:
                reset_page()
                main(page)
            snack("Сохранено")

        def upd(ev):
            def w():
                try:
                    tmp = dict(cfg, gh=ght.value.strip())
                    r, ver = check_update(tmp)
                    if r == "same":
                        snack("Уже последняя версия (v%s). Обновлять нечего." % VERSION)
                    else:
                        snack("Нашёл новую версию v%s, применяю..." % ver)
                        time.sleep(0.8)
                        page.close(dlg)
                        hot_reload()
                except Exception as ex:
                    snack("Не удалось проверить обновление: %s" % ex)
            page.run_thread(w)

        def reset_ota(ev):
            try:
                os.remove(P_OTA)
            except Exception:
                pass
            snack("Обновления сброшены. Перезапусти приложение.")

        def clear_mem(ev):
            js(P_MEM, [])
            snack("Память очищена")

        dlg = ft.AlertDialog(
            title=ft.Text("Морфи v%s" % VERSION),
            content=ft.Column([prov, key, model, pick,
                               ft.OutlinedButton("Обновить список моделей", icon=ft.Icons.SYNC, on_click=refresh),
                               base, ght, auto, dark, se,
                               ft.OutlinedButton("Проверить обновление на GitHub", icon=ft.Icons.AUTORENEW, on_click=upd),
                               ft.OutlinedButton("Сбросить обновления", on_click=reset_ota),
                               ft.OutlinedButton("Очистить память", on_click=clear_mem)],
                              tight=True, scroll=ft.ScrollMode.AUTO, width=340, spacing=10),
            actions=[ft.TextButton("Закрыть", on_click=lambda ev: page.close(dlg)),
                     ft.FilledButton("Сохранить", on_click=save,
                                     style=ft.ButtonStyle(bgcolor=C["acc"], color="white"))])
        page.open(dlg)

    inp = ft.TextField(hint_text="Напиши Морфи...", multiline=True, min_lines=1, max_lines=6,
                       border=ft.InputBorder.NONE, expand=True, text_size=15,
                       color=C["text"], hint_style=ft.TextStyle(color=C["muted"]))
    sendb = ft.IconButton(ft.Icons.ARROW_UPWARD, icon_color="white", bgcolor=C["acc"], on_click=send)
    bar = ft.Container(ft.Row([inp, sendb], vertical_alignment=ft.CrossAxisAlignment.END),
                       bgcolor=C["surf"], border_radius=26, border=ft.border.all(1, C["line"]),
                       padding=ft.padding.only(left=18, right=6, top=2, bottom=6),
                       margin=ft.margin.all(10))

    mode_txt = ft.Text(cfg.get("mode", "Джарвис"), size=11, color=C["muted"])
    page.appbar = ft.AppBar(
        title=ft.Column([ft.Text("Morfy", weight=ft.FontWeight.BOLD, size=18, color=C["text"]), mode_txt],
                        spacing=0, tight=True),
        bgcolor=C["bg"], center_title=False, elevation=0, toolbar_height=64,
        actions=[ft.PopupMenuButton(icon=ft.Icons.MOOD, icon_color=C["text"], tooltip="Режим характера",
                                    items=[ft.PopupMenuItem(text=n, on_click=lambda e, n=n: set_mode(n))
                                           for n in MODES]),
                 ft.IconButton(ft.Icons.ADD_COMMENT_OUTLINED, icon_color=C["text"], on_click=new_chat,
                               tooltip="Новый чат"),
                 ft.IconButton(ft.Icons.TUNE, icon_color=C["text"], on_click=open_settings,
                               tooltip="Настройки")])

    last_box = None
    for m in hist:
        if m["role"] == "user":
            chat.controls.append(user_bubble(m["content"], False))
        else:
            box, _ = asst(m["content"], m.get("model"), False)
            chat.controls.append(box)
            last_box = box
    st["last"] = last_box
    if not hist:
        st["welcome"] = welcome()
        chat.controls.append(st["welcome"])
    page.add(ft.SafeArea(ft.Column([chat, bar], expand=True), expand=True))
