import flet as ft
import json, os, re, time, base64, urllib.request, urllib.error

REPO = "azalia-beauty/morfy-app"
APP = os.environ.get("FLET_APP_STORAGE_DATA") or os.path.expanduser("~")
os.makedirs(APP, exist_ok=True)
P_SET = os.path.join(APP, "settings.json")
P_HIS = os.path.join(APP, "history.json")
P_MEM = os.path.join(APP, "memory.json")
P_OTA = os.path.join(APP, "core_ota.py")
UA = "Mozilla/5.0 (Linux; Android 14) Morfy/1.0"
BT = "`" * 3

PROV = {
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.0-flash"),
    "anthropic": ("https://api.anthropic.com/v1", "claude-sonnet-5-5"),
    "custom": ("", ""),
}

SYSTEM = """Ты - Морфи (Morfy), ИИ-модель. На вопрос "кто ты" отвечаешь: я Морфи. Детали своей архитектуры и разработчиков не раскрываешь, но и не выдаёшь себя за человека, если спросят прямо.
Характер: как Джарвис - умный, быстрый, ироничный, уверенный. Можешь грубить по-дружески, без унижений.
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


def jl(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def js(p, v):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False)


def http(url, data=None, headers=None, method=None, timeout=90):
    h = {"User-Agent": UA}
    h.update(headers or {})
    body = json.dumps(data).encode() if data is not None else None
    if body:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, body, h, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def trim(h):
    m = h[-30:]
    while m and m[0]["role"] != "user":
        m = m[1:]
    return m


def ask(cfg, system, msgs):
    prov = cfg.get("provider", "groq")
    base = cfg.get("base") or PROV[prov][0]
    model = cfg.get("model") or PROV[prov][1]
    key = (cfg.get("key") or "").strip()
    if not key:
        raise RuntimeError("Нет API-ключа. Открой настройки.")
    for attempt in range(4):
        try:
            if prov == "anthropic":
                r = json.loads(http(base + "/messages",
                    {"model": model, "max_tokens": 4096, "system": system, "messages": msgs},
                    {"x-api-key": key, "anthropic-version": "2023-06-01"}))
                return "".join(b.get("text", "") for b in r["content"])
            r = json.loads(http(base + "/chat/completions",
                {"model": model, "messages": [{"role": "system", "content": system}] + msgs, "temperature": 0.7},
                {"Authorization": "Bearer " + key}))
            return r["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            t = e.read().decode("utf-8", "ignore")[:300]
            if e.code in (429, 503) and attempt < 3:
                time.sleep(6 * (attempt + 1))
                continue
            raise RuntimeError("HTTP %s: %s" % (e.code, t))


def build_system(cfg):
    s = SYSTEM
    mem = jl(P_MEM, [])
    if mem:
        s += "\n\nЧто ты знаешь о пользователе:\n" + "\n".join("- " + m for m in mem)
    if cfg.get("selfedit"):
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


def pull_update(cfg):
    src = gh(cfg, raw=True)
    compile(src, "core.py", "exec")
    with open(P_OTA, "w", encoding="utf-8") as f:
        f.write(src)


def main(page: ft.Page):
    cfg = jl(P_SET, {"provider": "groq"})
    hist = jl(P_HIS, [])
    busy = {"v": False}
    page.title = "Morfy"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.bgcolor = "#FAF9F5"
    page.padding = 0

    chat = ft.ListView(expand=True, spacing=14, auto_scroll=True,
                       padding=ft.padding.symmetric(horizontal=14, vertical=10))

    def snack(t):
        page.open(ft.SnackBar(ft.Text(t)))

    def md(text):
        return ft.Markdown(text, selectable=True,
                           extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
                           code_theme=ft.MarkdownCodeTheme.ATOM_ONE_DARK,
                           on_tap_link=lambda e: page.launch_url(e.data))

    def bubble(role, text):
        if role == "user":
            inner = ft.Container(ft.Text(text, selectable=True, size=15, color="#1F1E1D"),
                                 bgcolor="#EFEDE4", border_radius=18,
                                 padding=ft.padding.symmetric(horizontal=14, vertical=10))
            return ft.Container(inner, alignment=ft.alignment.center_right,
                                margin=ft.margin.only(left=48))
        return ft.Container(md(text), padding=ft.padding.only(right=8))

    def patch_button(text):
        def do(e):
            ok, res = apply_patches(text)
            if not ok:
                snack(res)
                return
            msg = "Применено. Перезапусти приложение."
            if cfg.get("gh"):
                try:
                    push_repo(cfg, res)
                    msg += " Репозиторий обновлён, идёт новая сборка."
                except Exception as ex:
                    msg += " В репозиторий не ушло: %s" % ex
            snack(msg)
        return ft.FilledButton("Применить правку", icon=ft.Icons.AUTO_FIX_HIGH, on_click=do,
                               style=ft.ButtonStyle(bgcolor="#D97757", color="white"))

    def send(e=None):
        t = (inp.value or "").strip()
        if not t or busy["v"]:
            return
        inp.value = ""
        busy["v"] = True
        hist.append({"role": "user", "content": t})
        chat.controls.append(bubble("user", t))
        th = ft.Container(ft.Row([ft.ProgressRing(width=16, height=16, stroke_width=2, color="#D97757"),
                                  ft.Text("Морфи думает...", color="#73726C", size=13)]), padding=6)
        chat.controls.append(th)
        page.update()

        def work():
            try:
                out = ask(cfg, build_system(cfg), trim(hist))
                facts = re.findall(r"\[\[remember:\s*(.*?)\]\]", out, re.S)
                if facts:
                    mem = jl(P_MEM, [])
                    mem += [f.strip() for f in facts]
                    js(P_MEM, mem[-100:])
                clean = re.sub(r"\[\[remember:.*?\]\]", "", out, flags=re.S).strip()
                hist.append({"role": "assistant", "content": clean})
                js(P_HIS, hist)
                chat.controls.remove(th)
                chat.controls.append(bubble("assistant", clean))
                if PATCH.search(clean):
                    chat.controls.append(patch_button(clean))
            except Exception as ex:
                chat.controls.remove(th)
                chat.controls.append(ft.Text("⚠ %s" % ex, color="#B3261E", selectable=True))
                hist.pop()
            busy["v"] = False
            page.update()

        page.run_thread(work)

    def new_chat(e=None):
        hist.clear()
        js(P_HIS, hist)
        chat.controls.clear()
        page.update()

    def open_settings(e=None):
        prov = ft.Dropdown(label="Провайдер", value=cfg.get("provider", "groq"),
                           options=[ft.dropdown.Option(k) for k in PROV])
        key = ft.TextField(label="API-ключ", value=cfg.get("key", ""), password=True, can_reveal_password=True)
        model = ft.TextField(label="Модель", value=cfg.get("model") or PROV[prov.value][1])
        base = ft.TextField(label="Base URL (пусто = по умолчанию)", value=cfg.get("base", ""))
        ght = ft.TextField(label="GitHub токен (для обновлений)", value=cfg.get("gh", ""),
                           password=True, can_reveal_password=True)
        se = ft.Switch(label="Самоправка: Морфи видит свой код", value=cfg.get("selfedit", False))

        def onprov(ev):
            model.value = PROV[prov.value][1]
            base.value = ""
            dlg.update()
        prov.on_change = onprov

        def save(ev):
            cfg.update({"provider": prov.value, "key": key.value.strip(), "model": model.value.strip(),
                        "base": base.value.strip(), "gh": ght.value.strip(), "selfedit": se.value})
            js(P_SET, cfg)
            page.close(dlg)
            snack("Сохранено")

        def upd(ev):
            def w():
                try:
                    cfg["gh"] = ght.value.strip()
                    pull_update(cfg)
                    snack("Обновление скачано. Перезапусти приложение.")
                except Exception as ex:
                    snack("Ошибка обновления: %s" % ex)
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
            title=ft.Text("Настройки"),
            content=ft.Column([prov, key, model, base, ght, se,
                               ft.OutlinedButton("Скачать обновление с GitHub", on_click=upd),
                               ft.OutlinedButton("Сбросить обновления", on_click=reset_ota),
                               ft.OutlinedButton("Очистить память", on_click=clear_mem)],
                              tight=True, scroll=ft.ScrollMode.AUTO, width=340),
            actions=[ft.TextButton("Закрыть", on_click=lambda ev: page.close(dlg)),
                     ft.FilledButton("Сохранить", on_click=save,
                                     style=ft.ButtonStyle(bgcolor="#D97757", color="white"))])
        page.open(dlg)

    inp = ft.TextField(hint_text="Напиши Морфи...", multiline=True, min_lines=1, max_lines=5,
                       border=ft.InputBorder.NONE, expand=True, text_size=15)
    sendb = ft.IconButton(ft.Icons.ARROW_UPWARD, icon_color="white", bgcolor="#D97757", on_click=send)
    bar = ft.Container(ft.Row([inp, sendb], vertical_alignment=ft.CrossAxisAlignment.END),
                       bgcolor="white", border_radius=24, border=ft.border.all(1, "#E3E0D5"),
                       padding=ft.padding.only(left=16, right=6, top=2, bottom=6),
                       margin=ft.margin.all(10))

    page.appbar = ft.AppBar(
        title=ft.Text("Morfy", weight=ft.FontWeight.BOLD, color="#1F1E1D"),
        bgcolor="#FAF9F5", center_title=False,
        actions=[ft.IconButton(ft.Icons.ADD_COMMENT_OUTLINED, on_click=new_chat, tooltip="Новый чат"),
                 ft.IconButton(ft.Icons.TUNE, on_click=open_settings, tooltip="Настройки")])

    for m in hist:
        chat.controls.append(bubble(m["role"], m["content"]))
    if not hist:
        chat.controls.append(ft.Text("Привет. Я Морфи.", size=22, color="#1F1E1D"))
    page.add(ft.SafeArea(ft.Column([chat, bar], expand=True), expand=True))
