import os, importlib.util
import flet as ft
import core


def run(page: ft.Page):
    p = os.path.join(os.environ.get("FLET_APP_STORAGE_DATA") or ".", "core_ota.py")
    if os.path.exists(p):
        try:
            spec = importlib.util.spec_from_file_location("core_ota", p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            m.main(page)
            return
        except Exception:
            try:
                os.remove(p)
            except Exception:
                pass
            page.controls.clear()
    core.main(page)


ft.app(target=run)
