"""NormaCheck KZ — веб-приложение (Streamlit).

Запуск:  streamlit run app.py
"""
from __future__ import annotations

from datetime import timedelta, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

import altair as alt

from normacheck.assistant import answer_question, explain_findings, suggest_missing_checks
from normacheck.extractor import extract_from_drawing, extract_params, extract_regex, merge_params, prepare_drawing, read_file
from normacheck.db import Database, compliance_score
from normacheck.kb import DEFAULT_KB_PATH, KnowledgeBase
from normacheck.llm import LLM, LLMConfig
from normacheck.report import build_docx, build_markdown
from normacheck.retriever import NormRetriever
from normacheck import i18n, ui, whatif
from normacheck.visual import ICON, building_svg, gauge_svg, group_by_zone
from normacheck.rules import (OK, ROOM_TYPES, SUBREGIONS, VIOLATION, ProjectParams, Room, check_project,
                              summarize)

ROOT = Path(__file__).parent
EXAMPLE = ROOT / "data" / "examples" / "poyasnitelnaya_zapiska.txt"
EXAMPLES_DIR = ROOT / "data" / "examples"


def plan_example() -> Path | None:
    """Учебный чертёж: plan_example.png или любая картинка в data/examples (имя файла могло измениться при загрузке)."""
    main = EXAMPLES_DIR / "plan_example.png"
    if main.exists():
        return main
    pics = sorted(f for f in EXAMPLES_DIR.glob("*") if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".pdf"})
    return pics[0] if pics else None

DEMO_USER, DEMO_PASSWORD = "demo", "demo2026"
KZ_TZ = timezone(timedelta(hours=5))  # единое время Казахстана, UTC+5


def kz_time(series: pd.Series) -> pd.Series:
    """Время из базы хранится в UTC — показываем по Казахстану."""
    return pd.to_datetime(series, utc=True).dt.tz_convert(KZ_TZ)


st.set_page_config(page_title="NormaCheck KZ", page_icon="🏛️", layout="wide")


def L() -> str:
    """Текущий язык интерфейса: kk / ru / en."""
    return st.session_state.get("lang") or i18n.DEFAULT


def _(text: str, **kw) -> str:
    return i18n.t(text, L(), **kw)


def _set_lang() -> None:
    # язык хранится отдельно от переключателя: так он не сбрасывается при переходе между разделами;
    # если кнопку «отжали» повторным нажатием — оставляем прежний язык
    picked = st.session_state.get("lang_switch")
    if picked:
        st.session_state["lang"] = picked
    else:
        st.session_state["lang_switch"] = L()


def _secrets() -> dict:
    try:
        return dict(st.secrets)
    except Exception:
        return {}


@st.cache_resource
def _connect_db() -> Database:
    db = Database.from_env(_secrets())
    db.seed_norms(DEFAULT_KB_PATH)
    db.sync_norms(DEFAULT_KB_PATH)  # исправления в data/norms.json попадают в базу при следующем запуске
    db.ensure_user(DEMO_USER, DEMO_PASSWORD, "Демо")  # готовый аккаунт для проверяющих
    _seed_demo(db)
    return db


def _seed_demo(db: Database) -> None:
    """В пустой демо-кабинет кладём учебный проект в двух версиях, чтобы сразу был виден прогресс."""
    try:
        demo = db.login(DEMO_USER, DEMO_PASSWORD)
        if not demo or db.user_stats(demo["id"])["checks"]:
            return
        v1 = extract_regex(EXAMPLE.read_text(encoding="utf-8"))
        v2 = whatif.apply(v1, {"ramp_slope_percent": 5.0, "ramp_width_m": 1.2, "corridor_width_m": 1.6,
                               "entrance_door_width_m": 1.2, "threshold_height_m": 0.014})
        for params in (v1, v2):
            db.save_check(params, check_project(params), user_id=demo["id"])
    except Exception:
        pass


def get_db() -> Database | None:
    """Подключение кэшируется только при успехе: после ошибки следующая загрузка страницы пробует снова."""
    try:
        return _connect_db()
    except Exception as e:  # база недоступна — приложение продолжает работать на norms.json
        st.session_state["db_error"] = str(e).split("\n")[0][:300]
        return None


@st.cache_resource
def load_kb() -> tuple[KnowledgeBase, NormRetriever]:
    db = get_db()
    kb = KnowledgeBase(raw=db.load_kb_raw()) if db else KnowledgeBase()
    return kb, NormRetriever(kb)


def get_llm() -> LLM:
    cfg = LLMConfig.from_env(_secrets())
    # ключ из поля хранится в обычной переменной сессии: состояние самого поля Streamlit
    # стирает, как только поле перестаёт показываться (а после ввода ключа оно скрыто)
    if st.session_state.get("api_key"):
        cfg.api_key = st.session_state["api_key"]
    return LLM(cfg)


def save_key() -> None:
    st.session_state["api_key"] = (st.session_state.get("user_key_input") or "").strip()


def log_feedback(kind: str, query: str, answer: str, mark: str) -> None:
    if db:
        try:
            db.log_feedback(kind, query, answer, mark)
        except Exception:
            pass


def restore_check(check_id: int) -> bool:
    """Открыть сохранённую проверку: параметры, замечания и заключение возвращаются в форму."""
    loaded = db.load_check(check_id) if db else None
    if not loaded:
        return False
    ss["params"], ss["findings"], ss["conclusion"] = loaded
    ss["conclusion_note"] = ""
    ss["check_id"] = check_id
    ss["form_version"] = ss.get("form_version", 0) + 1
    return True


def show_sources(kb: KnowledgeBase, norms) -> None:
    if not norms:
        return
    with st.expander(_("Источники: {n} пункт(ов) норм", n=len(norms)), expanded=False):
        for n in norms:
            badge = _("✅ сверено") if n.verified else _("⚠️ требует сверки")
            url = kb.doc_url(n.doc)
            title = f"**{n.ref}** · `{n.id}` · {badge}"
            st.markdown(title + (f" · [{_('документ')}]({url})" if url else ""))
            st.caption(n.text)


db = get_db()
kb, retriever = load_kb()
ss = st.session_state
ss.setdefault("params", ProjectParams())
ss.setdefault("findings", None)
ss.setdefault("conclusion", "")
ss.setdefault("chat", [])
ss.setdefault("lang", i18n.DEFAULT)
ss.setdefault("user", None)


def UID() -> int | None:
    """id вошедшего пользователя; None — гость."""
    return ss["user"]["id"] if ss.get("user") else None

# ---------------------------------------------------------------- боковая панель
st.markdown(ui.CSS, unsafe_allow_html=True)

with st.sidebar:
    st.markdown(ui.brand(L()), unsafe_allow_html=True)
    if ss.get("lang_switch") != L():
        ss["lang_switch"] = L()
    st.segmented_control("Language", list(i18n.LANGS), format_func=lambda k: i18n.LANGS[k], key="lang_switch",
                         on_change=_set_lang, width="stretch", label_visibility="collapsed")
    if ss.get("user"):
        if st.button("👤 " + ss["user"]["display_name"], key="side_account", width="stretch"):
            ss["go_account"] = True
    elif st.button(_("Вход") + " / " + _("Регистрация"), key="side_login", icon=":material/login:",
                   type="primary", width="stretch"):
        ss["go_account"] = True
    llm = get_llm()
    n_ver = sum(1 for n in kb.norms if n.verified)
    st.markdown(ui.status_line(llm.available, _("Модель ИИ: {m}", m=llm.label) if llm.available
                               else _("Модель ИИ не подключена (офлайн-режим)")), unsafe_allow_html=True)
    if db:
        db_slot = st.empty()  # заполняется в конце скрипта, чтобы учесть только что сохранённую проверку
    else:
        st.markdown(ui.status_line(False, _("База данных недоступна")), unsafe_allow_html=True)
        if ss.get("db_error"):
            st.caption(_("Причина: {e}", e=ss['db_error']))
    st.markdown(ui.status_line(True, _("Норм в базе: {n} (сверено {v})", n=len(kb), v=n_ver)), unsafe_allow_html=True)
    if db:
        if ss.get("user"):
            st.markdown(ui.status_line(True, "👤 " + ss["user"]["display_name"]), unsafe_allow_html=True)
        else:
            st.markdown(ui.status_line(False, _("👤 Гость — вход необязателен")), unsafe_allow_html=True)
    if llm.available:
        if st.session_state.get("api_key") and st.button(_("Сменить ключ")):
            st.session_state["api_key"] = ""
            st.rerun()
    else:
        with st.expander(_("🔑 Подключить свой ключ ИИ")):
            st.text_input(_("API-ключ (Gemini / Groq / OpenAI)"), type="password", key="user_key_input",
                          on_change=save_key,
                          help=_("Ключ хранится до закрытия вкладки. Без ключа работают поиск, проверка и отчёт."))
    st.divider()
    st.markdown(f'<div class="nc-note">{_("DISCLAIMER")}</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------- 1. Разбор записки
def page_doc():
    st.subheader(_("Разбор пояснительной записки"))
    st.write(_("DOC_INTRO"))
    t_note, t_draw = st.tabs([_("📄 Пояснительная записка"), _("📐 Чертёж (фото / PDF)")])
    with t_note:
        c1, c2 = st.columns([2, 1])
        with c1:
            up = st.file_uploader(_("Файл записки"), type=["pdf", "docx", "txt"])
            st.caption(_("FILE_NOTE"))
        with c2:
            st.write("")
            st.write("")
            if st.button(_("Подставить учебный пример"), width="stretch"):
                ss["doc_text"] = EXAMPLE.read_text(encoding="utf-8")
        if up is not None and ss.get("uploaded_name") != up.name:
            try:
                ss["doc_text"] = read_file(up.name, up.getvalue())
                ss["uploaded_name"] = up.name
            except Exception as e:
                st.error(_("Не удалось прочитать файл: {e}", e=e))
        if "doc_text" not in ss and ss.get("doc_text_keep"):  # текст сохраняется при переходе между разделами
            ss["doc_text"] = ss["doc_text_keep"]
        text = st.text_area(_("Текст записки"), key="doc_text", height=260,
                            placeholder=_("Например: «Ширина внеквартирного коридора — 1,3 м, уклон пандуса — 10 %…»"))
        ss["doc_text_keep"] = text
        if st.button(_("🔍 Извлечь параметры"), type="primary", disabled=not (text or "").strip()):
            with st.spinner(_("Читаю записку…")):
                params, how = extract_params(text, llm)
            ss["params"] = params
            ss["findings"] = None
            ss["conclusion"] = ""
            ss["form_version"] = ss.get("form_version", 0) + 1
            st.success((f"{how}. " if L() == "ru" else "") + _("Найдено показателей: {n}.", n=params.filled_count()))
            st.page_link(PAGES["page_check"], label=_("Перейти к проверке проекта →"), icon="📐")
        if ss["params"].filled_count() and text:
            d = {k: v for k, v in ss["params"].to_dict().items() if v not in (None, [], "") and k != "rooms"}
            with st.expander(_("Что извлечено"), expanded=True):
                st.json(d)
                if ss["params"].rooms:
                    st.dataframe(pd.DataFrame([r.__dict__ for r in ss["params"].rooms]), hide_index=True)
            if st.button(_("💡 Что ещё стоит проверить (ИИ)")):
                with st.spinner(_("Сопоставляю описание с базой норм…")):
                    ans = suggest_missing_checks(text, retriever, llm, lang=L())
                st.markdown(ans.text)
                if ans.note:
                    st.info(ans.note)
                show_sources(kb, ans.sources)
    with t_draw:
        render_drawing()

def render_drawing() -> None:
    """Чертёж → ИИ-зрение → параметры проекта."""
    st.caption(_("DRAW_INTRO"))
    c1, c2 = st.columns([2, 1])
    with c1:
        up = st.file_uploader(_("Фото, скан или PDF чертежа"), type=["png", "jpg", "jpeg", "webp", "pdf"],
                              key="drawing_up")
    with c2:
        st.write("")
        st.write("")
        if st.button(_("Загрузить пример чертежа"), width="stretch"):
            ex = plan_example()
            if ex is None:
                st.warning(_("Файл примера чертежа не найден в data/examples."))
            else:
                ss["drawing"] = (ex.name, ex.read_bytes())
                ss.pop("drawing_result", None)
    if up is not None and (ss.get("drawing") or ("",))[0] != up.name:
        ss["drawing"] = (up.name, up.getvalue())
        ss.pop("drawing_result", None)
    if not ss.get("drawing"):
        return
    name, data = ss["drawing"]
    try:
        image, mime = prepare_drawing(name, data)
    except Exception as e:
        st.error(_("Не удалось прочитать файл: {e}", e=e))
        return
    left, right = st.columns([1.4, 1], gap="large")
    left.image(image, caption=name, width="stretch")
    with right:
        if not llm.available:
            st.warning(_("Для чтения чертежей нужна модель ИИ с поддержкой изображений (например, Gemini)."))
        elif st.button(_("🤖 Распознать чертёж"), type="primary", width="stretch"):
            with st.spinner(_("ИИ рассматривает чертёж…")):
                try:
                    params, seen = extract_from_drawing(image, mime, llm, lang=L())
                except Exception as e:
                    st.error(_("Не получилось распознать чертёж: {e}", e=e))
                    params = None
            if params is not None:
                base = ss["params"]
                merged, added = (params, params.filled_count()) if not base.filled_count() else merge_params(base, params)
                ss["params"], ss["findings"], ss["conclusion"] = merged, None, ""
                ss["form_version"] = ss.get("form_version", 0) + 1
                ss["drawing_result"] = {"seen": seen, "found": params.filled_count(), "added": added,
                                        "data": {k: v for k, v in params.to_dict().items()
                                                 if v not in (None, [], "") and k not in ("rooms", "building_type")},
                                        "rooms": [r.__dict__ for r in params.rooms]}
        res = ss.get("drawing_result")
        if res:
            if res["seen"]:
                st.info("🤖 " + res["seen"])
            st.success(_("С чертежа прочитано показателей: {n}. Добавлено в проект: {a}.",
                         n=res["found"], a=res["added"]))
            st.page_link(PAGES["page_check"], label=_("Перейти к проверке проекта →"), icon="📐")
            with st.expander(_("Что ИИ увидел на чертеже"), expanded=True):
                st.json(res["data"])
                if res["rooms"]:
                    st.dataframe(pd.DataFrame(res["rooms"]), hide_index=True)


# ---------------------------------------------------------------- «Что если»
def save_and_explain(params: ProjectParams, findings: list) -> None:
    """Сохранить проверку: заключение ИИ, запись в базу, сравнение с прошлой версией."""
    ss["params"], ss["findings"] = params, findings
    with st.spinner(_("ИИ готовит заключение…")):
        concl = explain_findings(params, findings, retriever, llm, lang=L())
    ss["conclusion"], ss["conclusion_note"] = concl.text, concl.note
    if db and findings:
        try:
            prev = db.checks_of(params.name or "Проект", UID())
            ss["check_id"] = db.save_check(params, findings, concl.text, user_id=UID())
            ss["prev_check_id"] = prev[-1]["id"] if prev else None
        except Exception as e:
            st.warning(_("Проверка выполнена, но не сохранилась в базе: {e}", e=e))


def render_whatif(p: ProjectParams, findings: list, s: dict, score: float) -> None:
    knobs = whatif.knobs_for(p, findings)
    if not knobs:
        return
    seq = f'{ss.get("check_seq", 0)}_{ss.get("form_version", 0)}_{L()}'
    wkey = {key: f"wi_{key}_{seq}" for key, _k, _f in knobs}
    # значения ползунков с прошлого нажатия уже лежат в session_state — считаем результат до отрисовки
    changes = {}
    for key, k, _f in knobs:
        cur = whatif.current(p, key)
        val = ss.get(wkey[key], cur)
        if k.kind == "bool":
            cur = bool(cur)
        if val != cur:
            changes[key] = val
    q, new_f = whatif.simulate(p, changes)
    s2 = summarize(new_f)
    score2 = compliance_score(s2["total"], s2["violation"], s2["warning"])
    status_now = {}
    for f in new_f:
        status_now.setdefault(f.rule_id, set()).add(f.status)
    lg = L()

    st.markdown("#### " + _("🎛 Режим «Что если»"))
    st.caption(_("WHATIF_INTRO"))
    left, right = st.columns([1.25, 1], gap="large")
    with left:
        for key, k, f in knobs:
            cur = whatif.current(p, key)
            if key.startswith("room:"):
                label = _("Площадь, м²") + " — " + i18n.room(whatif.room_label(p, int(key.split(":")[1])), lg)
            else:
                label = _(k.label)
            with st.container(key=f"nc_knob_{key.replace(':', '_')}"):
                if k.kind == "bool":
                    st.toggle(label, value=bool(cur), key=wkey[key])
                elif k.kind == "int":
                    c = int(cur or 0)
                    st.slider(label, min(int(k.lo), c), max(int(k.hi), c), c, step=int(k.step), key=wkey[key])
                else:
                    c = float(cur or 0)
                    fmt = "%.3f" if k.step < 0.01 else ("%.2f" if k.step < 0.1 else "%.1f")
                    st.slider(label, min(float(k.lo), c), max(float(k.hi), c), c, step=float(k.step),
                              format=fmt, key=wkey[key])
                if f.rule_id.startswith("ROOM-"):
                    sts = {x.status for x in new_f if x.title == f.title}
                else:
                    sts = status_now.get(f.rule_id, set())
                ok_now = bool(sts) and not (sts & {VIOLATION, "warning"})
                mark = "✅" if ok_now else ("🟡" if "warning" in sts and VIOLATION not in sts else "🔴")
                st.caption(f"{mark} {_('норма')}: {i18n.value(f.required, lg)}")
    with right:
        with st.container(key="nc_whatif_live"):
            st.markdown(gauge_svg(score2, lg), unsafe_allow_html=True)
            a, b = st.columns(2)
            a.metric(_("Индекс соответствия"), f"{score2:.0f} %",
                     delta=f"{score2 - score:+.0f} {_('п.п.')}" if changes else None)
            b.metric(_("🔴 Нарушений"), s2["violation"],
                     delta=(s2["violation"] - s["violation"]) if changes else None, delta_color="inverse")
            st.markdown(building_svg(group_by_zone(new_f, lg), lg), unsafe_allow_html=True)
            if changes:
                fixed = Database.diff(findings, new_f)["fixed"]
                if s2["violation"] == 0:
                    st.success(_("🎉 Все нарушения устранены!"))
                elif fixed:
                    st.success(_("Будет исправлено: {n}", n=len(fixed)))
                if st.button(_("Применить и сохранить как новую версию"), type="primary", width="stretch"):
                    save_and_explain(q, new_f)
                    ss["form_version"] = ss.get("form_version", 0) + 1
                    ss["check_seq"] = ss.get("check_seq", 0) + 1
                    st.rerun()
            else:
                st.info(_("Двигайте ползунки слева — индекс и схема здания пересчитаются сразу."))


# ---------------------------------------------------------------- 2. Проверка
def page_check():
    st.subheader(_("Проверка параметров проекта"))
    st.caption(_("Заполняйте только то, что есть в проекте: пустые поля не проверяются."))
    p: ProjectParams = ss["params"]
    v = f'{ss.get("form_version", 0)}_{L()}'  # при смене языка поля формы пересоздаются с новыми подписями

    def tri(label, value, key):
        opts = ["не указано", "да", "нет"]
        idx = 0 if value is None else (1 if value else 2)
        r = st.selectbox(label, opts, index=idx, key=f"{key}_{v}", format_func=_)
        return None if r == opts[0] else r == "да"

    with st.form(f"check_{v}"):
        with st.expander(_("Общие данные"), expanded=True):
            a, b, c, d = st.columns(4)
            name = a.text_input(_("Название объекта"), p.name, key=f"name_{v}")
            btype = b.selectbox(_("Тип здания"), ["жилой многоквартирный", "общественный"], format_func=_,
                                index=0 if "жил" in p.building_type else 1, key=f"btype_{v}")
            floors = c.number_input(_("Этажей"), value=p.floors, key=f"floors_{v}", step=1, min_value=1)
            sub_idx = SUBREGIONS.index(p.climate_subregion) if p.climate_subregion in SUBREGIONS else 0
            subregion = d.selectbox(_("Климатический подрайон"), SUBREGIONS, index=sub_idx, key=f"sub_{v}")
            a, b, c, d = st.columns(4)
            height = a.number_input(_("Высота здания, м"), value=p.building_height_m, key=f"height_{v}",
                                    step=0.1, format="%.1f", min_value=0.0)
            top = b.number_input(_("Отметка пола верхнего этажа, м"), value=p.top_floor_level_m, key=f"top_{v}",
                                 step=0.1, format="%.1f", min_value=0.0)
            ceil = c.number_input(_("Высота жилых комнат, м"), value=p.ceiling_height_m, key=f"ceil_{v}",
                                  step=0.05, format="%.2f", min_value=0.0)
            hall = d.number_input(_("Высота внутрикв. коридоров, м"), value=p.hall_height_m, key=f"hall_{v}",
                                  step=0.05, format="%.2f", min_value=0.0)

        with st.expander(_("Помещения квартир (экспликация)"), expanded=bool(p.rooms)):
            rows = [r.__dict__ for r in p.rooms] or [Room().__dict__]
            cols_ru = {"apartment": "Квартира", "apartment_rooms": "Комнат в квартире", "name": "Помещение",
                       "type": "Тип", "area_m2": "Площадь, м²", "persons": "Человек"}
            col = {k: _(v_) for k, v_ in cols_ru.items()}  # подписи столбцов на выбранном языке
            df = pd.DataFrame(rows).rename(columns=col)
            rooms_df = st.data_editor(df, num_rows="dynamic", hide_index=True, key=f"rooms_{v}",
                                      column_config={col["type"]: st.column_config.SelectboxColumn(options=ROOM_TYPES)})

        with st.expander(_("Коридоры, лестницы, эвакуация"), expanded=True):
            a, b, c, d = st.columns(4)
            cor_w = a.number_input(_("Ширина внекв. коридора, м"), value=p.corridor_width_m, key=f"corw_{v}",
                                   step=0.05, min_value=0.0)
            cor_l = b.number_input(_("Длина коридора, м"), value=p.corridor_length_m, key=f"corl_{v}",
                                   step=1.0, format="%.1f", min_value=0.0)
            st_type = c.selectbox(_("Тип дома"), ["секционный", "коридорный"], format_func=_,
                                  index=1 if "корид" in (p.stair_type or "") else 0, key=f"stt_{v}")
            st_cnt = d.number_input(_("Лестничных клеток в секции"), value=p.staircases_count, key=f"stc_{v}",
                                    step=1, min_value=1)
            a, b, c, d = st.columns(4)
            st_w = a.number_input(_("Ширина марша, м"), value=p.stair_width_m, key=f"stw_{v}", step=0.05, min_value=0.0)
            st_x = b.number_input(_("Уклон марша 1 : x"), value=p.stair_slope_x, key=f"stx_{v}", step=0.05,
                                  min_value=0.0, help=_("Например, 1:2 → введите 2"))
            st_gap = c.number_input(_("Зазор между маршами, мм"), value=p.stair_gap_mm, key=f"stg_{v}",
                                    step=5.0, format="%.0f", min_value=0.0)
            evac = d.number_input(_("Человек на один выход"), value=p.evacuees_per_exit, key=f"evac_{v}",
                                  step=1, min_value=0)
            a, b, c, d = st.columns(4)
            ex_w = a.number_input(_("Ширина эвак. выхода, м"), value=p.exit_width_m, key=f"exw_{v}", step=0.05, min_value=0.0)
            ex_h = b.number_input(_("Высота эвак. выхода, м"), value=p.exit_height_m, key=f"exh_{v}", step=0.05, min_value=0.0)
            apt_area = c.number_input(_("Площадь квартир на этаже, м²"), value=p.apartments_area_per_floor_m2,
                                      key=f"apa_{v}", step=10.0, format="%.0f", min_value=0.0)
            with d:
                emerg = tri(_("Аварийные выходы из квартир"), p.has_emergency_exits, "emerg")
            a, b, c, d = st.columns(4)
            wall = a.number_input(_("Глухой простенок балкона, м"), value=p.balcony_blind_wall_m, key=f"wall_{v}",
                                  step=0.05, min_value=0.0)
            with b:
                lift = tri(_("Лифт"), p.has_lift, "lift")
            cab = c.number_input(_("Больший размер кабины лифта, мм"), value=p.lift_cabin_max_side_mm,
                                 key=f"cab_{v}", step=50.0, format="%.0f", min_value=0.0)
            roof_s = d.number_input(_("Уклон кровли, %"), value=p.roof_slope_percent, key=f"roofs_{v}",
                                    step=1.0, format="%.1f", min_value=0.0)
            with a:
                roof_f = tri(_("Ограждение кровли"), p.roof_fence, "rooff")

        with st.expander(_("Доступность для МГН"), expanded=True):
            a, b, c, d = st.columns(4)
            r_s = a.number_input(_("Уклон пандуса, %"), value=p.ramp_slope_percent, key=f"rs_{v}", step=0.5,
                                 format="%.1f", min_value=0.0, help="1:12 = 8,3 %; 1:20 = 5 %")
            r_h = b.number_input(_("Высота подъёма пандуса, м"), value=p.ramp_rise_m, key=f"rh_{v}", step=0.05, min_value=0.0)
            r_w = c.number_input(_("Ширина пандуса, м"), value=p.ramp_width_m, key=f"rw_{v}", step=0.05, min_value=0.0)
            r_l = d.number_input(_("Длина марша пандуса, м"), value=p.ramp_flight_length_m, key=f"rl_{v}",
                                 step=0.5, format="%.1f", min_value=0.0)
            a, b, c, d = st.columns(4)
            door = a.number_input(_("Ширина входной двери, м"), value=p.entrance_door_width_m, key=f"door_{v}",
                                  step=0.05, min_value=0.0)
            thr = b.number_input(_("Высота порога, м"), value=p.threshold_height_m, key=f"thr_{v}", step=0.001,
                                 format="%.3f", min_value=0.0, help="14 мм = 0,014 м")
            mgn_c = c.number_input(_("Ширина коридора для МГН, м"), value=p.mgn_corridor_width_m, key=f"mgnc_{v}",
                                   step=0.05, min_value=0.0)
            pk_d = d.number_input(_("От мест МГН до входа, м"), value=p.parking_mgn_distance_m, key=f"pkd_{v}",
                                  step=5.0, format="%.0f", min_value=0.0)
            a, b, c, d = st.columns(4)
            pk_t = a.number_input(_("Машино-мест всего"), value=p.parking_total, key=f"pkt_{v}", step=1, min_value=0)
            pk_m = b.number_input(_("Из них для МГН"), value=p.parking_mgn, key=f"pkm_{v}", step=1, min_value=0)

        with st.expander(_("Инсоляция"), expanded=True):
            a, b, c, d = st.columns(4)
            ins = a.number_input(_("Инсоляция квартир, ч"), value=p.insolation_hours, key=f"ins_{v}", step=0.5,
                                 format="%.1f", min_value=0.0)
            with b:
                ins_br = tri(_("Инсоляция прерывистая"), p.insolation_interrupted, "insbr")
            ins_pg = c.number_input(_("Инсоляция детской площадки, ч"), value=p.playground_insolation_hours,
                                    key=f"inspg_{v}", step=0.5, format="%.1f", min_value=0.0)

        go = st.form_submit_button(_("✅ Проверить проект"), type="primary", width="stretch")

    if go:
        rooms = []
        for _row_i, r in rooms_df.iterrows():
            try:
                area = float(r[col["area_m2"]])
            except (TypeError, ValueError):
                continue
            if area > 0:
                rooms.append(Room(str(r[col["apartment"]] or "кв."), int(r[col["apartment_rooms"]] or 1),
                                  str(r[col["name"]] or ""), str(r[col["type"]] or "общая комната"), area,
                                  int(r[col["persons"]] or 1)))
        ss["params"] = ProjectParams(
            name=name or "Проект", building_type=btype, floors=int(floors) if floors else None,
            building_height_m=height, top_floor_level_m=top,
            climate_subregion=None if subregion == "не задан" else subregion, latitude=p.latitude,
            ceiling_height_m=ceil, hall_height_m=hall, corridor_width_m=cor_w, corridor_length_m=cor_l,
            stair_type=st_type, stair_width_m=st_w, stair_slope_x=st_x, stair_gap_mm=st_gap,
            staircases_count=int(st_cnt) if st_cnt else None, exit_width_m=ex_w, exit_height_m=ex_h,
            evacuees_per_exit=int(evac) if evac else None, apartments_area_per_floor_m2=apt_area,
            has_emergency_exits=emerg, balcony_blind_wall_m=wall, has_lift=lift, lift_cabin_max_side_mm=cab,
            roof_slope_percent=roof_s, roof_fence=roof_f, ramp_slope_percent=r_s, ramp_rise_m=r_h,
            ramp_width_m=r_w, ramp_flight_length_m=r_l, entrance_door_width_m=door, threshold_height_m=thr,
            mgn_corridor_width_m=mgn_c, parking_total=int(pk_t) if pk_t is not None else None,
            parking_mgn=int(pk_m) if pk_m is not None else None, parking_mgn_distance_m=pk_d,
            insolation_hours=ins, insolation_interrupted=ins_br, playground_insolation_hours=ins_pg, rooms=rooms)
        ss["findings"] = check_project(ss["params"])
        ss["check_seq"] = ss.get("check_seq", 0) + 1  # сбрасывает ползунки «Что если»
        with st.spinner(_("ИИ готовит заключение…")):
            concl = explain_findings(ss["params"], ss["findings"], retriever, llm, lang=L())
        ss["conclusion"] = concl.text
        ss["conclusion_note"] = concl.note
        if db and ss["findings"]:
            try:
                prev = db.checks_of(ss["params"].name or "Проект", UID())
                ss["check_id"] = db.save_check(ss["params"], ss["findings"], concl.text, user_id=UID())
                ss["prev_check_id"] = prev[-1]["id"] if prev else None
            except Exception as e:
                st.warning(_("Проверка выполнена, но не сохранилась в базе: {e}", e=e))

    findings = ss["findings"]
    if findings is not None:
        if not findings:
            st.info(_("Нет данных для проверки: заполните хотя бы один показатель."))
        else:
            s = summarize(findings)
            score = compliance_score(s["total"], s["violation"], s["warning"])
            g, m = st.columns([1, 1.4], vertical_alignment="center")
            with g:
                st.markdown("**" + _("Индекс соответствия нормам") + "**")
                st.markdown(gauge_svg(score, L()), unsafe_allow_html=True)
            with m:
                a, b = st.columns(2)
                a.metric(_("Проверено пунктов"), s["total"])
                b.metric(_("🔴 Нарушений"), s["violation"])
                a.metric(_("🟡 Уточнить"), s["warning"])
                b.metric(_("🟢 Соответствует"), s["ok"])
                st.caption(_("Индекс = доля пунктов без нарушений; «уточнить» считается за половину."))

            zones = group_by_zone(findings, L())
            st.markdown("#### " + _("Где проблемы в здании"))
            st.markdown(building_svg(zones, L()), unsafe_allow_html=True)
            checked = [z for z in zones.values() if z.findings]
            pick = st.pills(
                _("Выберите зону, чтобы увидеть её замечания"), [z.key for z in checked],
                format_func=lambda k: f"{ICON[zones[k].status]} {zones[k].name}"
                + (f" · {zones[k].n_bad}" if zones[k].n_bad else ""),
                key="zone_pick")
            if pick:
                z = zones[pick]
                with st.container(border=True):
                    st.markdown(f"**{ICON[z.status]} {z.name}**: "
                                + _("проверено {n}, нарушений {v}", n=len(z.findings), v=z.n_bad))
                    lg = L()
                    for f in sorted(z.findings, key=lambda x: {VIOLATION: 0, "warning": 1, OK: 2}[x.status]):
                        line = (f"{ICON[f.status]} **{i18n.title(f.title, lg)}** — {_('факт')}: "
                                f"{i18n.value(f.actual, lg)}, {_('норма')}: {i18n.value(f.required, lg)}")
                        if f.status != OK and f.advice:
                            line += f"  \n  ↳ *{_('Как исправить')}:* {i18n.advice(f.rule_id, f.advice, lg)}"
                        st.markdown(line)
            render_whatif(ss["params"], findings, s, score)

            prev_id = ss.get("prev_check_id")
            prev = db.load_check(prev_id) if (db and prev_id) else None
            if prev:
                ch = Database.diff(prev[1], findings)
                old_v = sum(1 for x in prev[1] if x.status == VIOLATION)
                st.info(_("PREV_CMP", old=old_v, new=s['violation'], fixed=len(ch['fixed']), added=len(ch['new'])))
            elif db and ss.get("check_id"):
                st.caption(_("SAVED_NOTE"))
            order = {VIOLATION: 0, "warning": 1, OK: 2}
            sorted_findings = sorted(findings, key=lambda x: order[x.status])
            priority_findings = [x for x in sorted_findings if x.status == VIOLATION]
            other_findings = [x for x in sorted_findings if x.status != VIOLATION]

            def render_finding_card(item, i: int):
                refs = "; ".join(n.ref for n in retriever.by_ids(item.norm_ids)) or "—"
                lg = L()
                with st.container(key=f"nc_card_{item.status}_{i}"):
                    st.markdown(ui.card_head(item.status, i18n.title(item.title, lg), lg)
                                + ui.card_facts(i18n.value(item.actual, lg), i18n.value(item.required, lg), refs, lg)
                                + (ui.fix_box(i18n.advice(item.rule_id, item.advice, lg), lg)
                                   if item.advice and item.status != OK else ""),
                                unsafe_allow_html=True)
                    if item.status != OK and lg == "ru":
                        st.caption(item.message)
                    norms = retriever.by_ids(item.norm_ids)
                    if norms:
                        with st.expander(_("Текст нормы")):
                            if _("NORM_LANG_NOTE"):
                                st.caption(_("NORM_LANG_NOTE"))
                            for n in norms:
                                st.caption(f"**{n.ref}** — «{n.text}»"
                                           + ("" if n.verified else _(" — ⚠️ требует сверки с актуальной редакцией")))

            if priority_findings:
                st.markdown("#### " + _("🚨 Что нужно исправить · {n}", n=len(priority_findings)))
                for i, f in enumerate(priority_findings):
                    render_finding_card(f, i)

            if other_findings:
                with st.expander(_("Остальные пункты проверки · {n}", n=len(other_findings))):
                    for i, f in enumerate(other_findings):
                        render_finding_card(f, 1000 + i)
            st.markdown("### " + _("Заключение ИИ-ассистента"))
            st.markdown(ss["conclusion"])
            if ss.get("conclusion_note"):
                st.info(ss["conclusion_note"])
            st.success(_("Отчёт готов."))
            st.page_link(PAGES["page_report"], label=_("Скачать отчёт →"), icon="📑")

# ---------------------------------------------------------------- 3. Вопросы
def page_qa():
    st.subheader(_("Вопрос по нормам"))
    st.caption(_("Ассистент отвечает только по своей базе норм РК и показывает пункты, на которые опирается."))
    examples = [_("Какой уклон пандуса допускается?"), _("Минимальная площадь кухни в однокомнатной квартире?"),
                _("Когда из квартиры нужен аварийный выход?"), _("Сколько парковочных мест нужно для инвалидов?")]
    cols = st.columns(len(examples))
    picked = None
    for col, ex in zip(cols, examples):
        if col.button(ex, width="stretch"):
            picked = ex
    for i, m in enumerate(ss["chat"]):
        with st.chat_message(m["role"]):
            st.markdown(m["text"])
            if m["role"] == "assistant":
                if m.get("note"):
                    st.info(m["note"])
                show_sources(kb, retriever.by_ids(m.get("sources", [])))
                c1, c2, _blank = st.columns([1, 1, 10])
                if c1.button("👍", key=f"up_{i}"):
                    log_feedback("qa", m.get("q", ""), m["text"], "good")
                    st.toast(_("Спасибо за оценку"))
                if c2.button("👎", key=f"down_{i}"):
                    log_feedback("qa", m.get("q", ""), m["text"], "bad")
                    st.toast(_("Записали, разберёмся"))
    q = st.chat_input(_("Например: какой должна быть ширина коридора в жилом доме?")) or picked
    if q:
        ss["chat"].append({"role": "user", "text": q})
        with st.spinner(_("Ищу в нормах…")):
            ans = answer_question(q, retriever, llm, lang=L())
        ss["chat"].append({"role": "assistant", "text": ans.text, "note": ans.note, "q": q,
                           "sources": [n.id for n in ans.sources]})
        if db:
            try:
                db.log_question(q, ans.text, [n.id for n in ans.sources])
            except Exception:
                pass
        st.rerun()

# ---------------------------------------------------------------- 4. Отчёт
def page_report():
    st.subheader(_("Отчёт с замечаниями"))
    if not ss["findings"]:
        st.info(_("Сначала выполните проверку в разделе «Проверка»."))
    else:
        md = build_markdown(ss["params"], ss["findings"], ss["conclusion"], kb)
        docx_bytes = build_docx(ss["params"], ss["findings"], ss["conclusion"], kb)
        a, b = st.columns(2)
        a.download_button(_("⬇️ Скачать отчёт (DOCX)"), docx_bytes, file_name="normacheck_report.docx",
                          mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                          type="primary", width="stretch")
        b.download_button(_("⬇️ Скачать отчёт (Markdown)"), md.encode("utf-8"), file_name="normacheck_report.md",
                          mime="text/markdown", width="stretch")
        if _("REPORT_LANG_NOTE"):
            st.caption(_("REPORT_LANG_NOTE"))
        st.markdown(md)

# ---------------------------------------------------------------- История и прогресс

def page_hist():
    if not db:
        st.warning(_("NO_DB_HIST") + (" " + _("Причина: {e}", e=ss.get('db_error')) if ss.get("db_error") else ""))
    else:
        st.subheader(_("Мой проект: было → стало"))
        st.caption(_("HIST_INTRO"))
        if ss.get("user"):
            st.caption(_("Показаны только ваши проекты ({u}).", u=ss["user"]["display_name"]))
        else:
            st.info(_("Вы не вошли: показаны гостевые проверки, их видят все гости. Войдите, чтобы вести свои проекты."))
            st.page_link(PAGES["page_account"], label=_("Войти или зарегистрироваться →"), icon="👤")
        projects = db.projects(UID())
        if not projects:
            st.info(_("Пока нет сохранённых проверок. Выполните проверку в разделе «Проверка»."))
        else:
            names = [pr["project"] for pr in projects]
            cur = ss["params"].name if ss["params"].name in names else names[0]
            proj = st.selectbox(_("Проект"), names, index=names.index(cur),
                                format_func=lambda n: _("{name} · проверок: {n}", name=n,
                                                        n=next(pr['n'] for pr in projects if pr['project'] == n)))
            history = db.checks_of(proj, UID())
            first, last = history[0], history[-1]

            a, b, c, d = st.columns(4)
            a.metric(_("Проверок"), len(history))
            b.metric(_("Нарушений сейчас"), last["violations"],
                     delta=last["violations"] - first["violations"] if len(history) > 1 else None,
                     delta_color="inverse")
            c.metric(_("Индекс соответствия"), f"{last['score']:.0f} %",
                     delta=f"{last['score'] - first['score']:+.0f} {_('п.п.')}" if len(history) > 1 else None)
            d.metric(_("Первая проверка"), kz_time(pd.Series([first["created_at"]])).iloc[0].strftime("%d.%m.%Y"))

            hdf = pd.DataFrame(history)
            hdf["created_at"] = kz_time(hdf["created_at"])
            VER, STAT, CNT = _("Версия"), _("Статус"), _("Пунктов")
            hdf[VER] = [f"v{i}" for i in range(1, len(hdf) + 1)]
            long = hdf.melt(id_vars=[VER], value_vars=["violations", "warnings", "ok"],
                            var_name=STAT, value_name=CNT)
            names3 = [_("Нарушения"), _("Уточнить"), _("Соответствует")]
            long[STAT] = long[STAT].map(dict(zip(["violations", "warnings", "ok"], names3)))
            long["_o"] = long[STAT].map({n_: i for i, n_ in enumerate(names3)})
            chart = (alt.Chart(long).mark_bar()
                     .encode(x=alt.X(f"{VER}:N", sort=list(hdf[VER]), title=_("Версия проекта"),
                                     axis=alt.Axis(labelAngle=0)),
                             y=alt.Y(f"{CNT}:Q", title=_("Пунктов проверки")),
                             color=alt.Color(f"{STAT}:N", legend=alt.Legend(orient="top"),
                                             scale=alt.Scale(domain=names3, range=["#d64545", "#e0a526", "#2e9e6a"])),
                             order=alt.Order("_o:Q"),
                             tooltip=[VER, STAT, CNT])
                     .properties(height=280))
            st.altair_chart(chart, width="stretch")

            if len(history) > 1:
                st.markdown("#### " + _("Что изменилось с первой версии"))
                old = db.load_check(first["id"])
                new = db.load_check(last["id"])
                ch = Database.diff(old[1], new[1])
                c1, c2, c3 = st.columns(3)
                with c1:
                    st.markdown("**" + _("✅ Исправлено: {n}", n=len(ch['fixed'])) + "**")
                    for f in ch["fixed"]:
                        st.success(f"{i18n.title(f.title, L())}\n\n{_('сейчас')}: {i18n.value(f.actual, L())}")
                with c2:
                    st.markdown("**" + _("🔴 Осталось: {n}", n=len(ch['left'])) + "**")
                    for f in ch["left"]:
                        st.error(f"{i18n.title(f.title, L())}\n\n{i18n.value(f.actual, L())} → "
                                 f"{_('нужно')} {i18n.value(f.required, L())}")
                with c3:
                    st.markdown("**" + _("⚠️ Появилось новых: {n}", n=len(ch['new'])) + "**")
                    for f in ch["new"]:
                        st.warning(f"{i18n.title(f.title, L())}\n\n{i18n.value(f.actual, L())} → "
                                   f"{_('нужно')} {i18n.value(f.required, L())}")

            st.markdown("#### " + _("Все проверки проекта"))
            DATE = _("Дата")
            show = hdf[[VER, "created_at", "violations", "warnings", "ok", "score", "id"]].rename(columns={
                "created_at": DATE, "violations": _("Нарушений"), "warnings": _("Уточнить"),
                "ok": _("Соответствует"), "score": _("Индекс, %"), "id": _("№ в базе")})
            show[DATE] = show[DATE].dt.strftime("%d.%m.%Y %H:%M")
            st.dataframe(show.iloc[::-1], hide_index=True, width="stretch")
            a, b, _blank = st.columns([2, 1, 2])
            pick = a.selectbox(_("Открыть версию"), list(hdf[VER])[::-1], label_visibility="collapsed")
            if b.button(_("Открыть"), width="stretch"):
                if restore_check(int(hdf.loc[hdf[VER] == pick, "id"].iloc[0])):
                    ss["prev_check_id"] = None
                    st.success(_("Версия {v} загружена — см. разделы «Проверка» и «Отчёт».", v=pick))

        st.divider()
        st.subheader(_("Статистика сервиса"))
        stt = db.stats()
        a, b, c, d = st.columns(4)
        a.metric(_("Проверок всего"), stt["checks"])
        b.metric(_("Проектов"), stt["projects"])
        c.metric(_("Вопросов по нормам"), stt["questions"])
        d.metric(_("Полезных ответов 👍"), f"{stt['good_share']} %" if stt["good_share"] is not None else "—",
                 help=f"👍 {stt['good']} · 👎 {stt['bad']}")
        if stt["top_violations"]:
            st.markdown("**" + _("Самые частые нарушения в проектах студентов") + "**")
            VIO, TIMES = _("Нарушение"), _("Раз")
            tv = pd.DataFrame([(i18n.title(t_, L()), n_) for t_, n_ in stt["top_violations"]], columns=[VIO, TIMES])
            st.altair_chart(
                alt.Chart(tv).mark_bar(color="#d64545")
                .encode(x=alt.X(f"{TIMES}:Q", title=_("Сколько раз встретилось")),
                        y=alt.Y(f"{VIO}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=320)),
                        tooltip=[VIO, TIMES])
                .properties(height=36 * len(tv) + 20),
                width="stretch")
            st.caption(_("TOP_NOTE"))

# ---------------------------------------------------------------- База норм
def page_kb():
    st.subheader(_("База знаний"))
    st.write(_("KB_INTRO"))
    st.info(_("KB_VERIFY_NOTE"))
    flt = st.text_input(_("Фильтр по тексту"), "")
    rows = [{"id": n.id, _("Документ"): n.doc, _("Пункт"): n.clause, _("Тема"): n.topic, _("Требование"): n.text,
             _("Статус"): _("сверено") if n.verified else _("требует сверки")} for n in kb.norms
            if flt.lower() in (n.text + n.topic + n.doc).lower()]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=520)
    if not db:
        st.caption(_("Чтобы добавить норму, допишите запись в data/norms.json и перезапустите приложение."))
    else:
        st.caption(_("Нормы хранятся в базе данных ({k}). Новая норма сразу участвует в поиске и ответах.", k=db.kind))
        with st.expander(_("➕ Добавить пункт нормы")):
            with st.form("add_norm", clear_on_submit=True):
                a, b, c = st.columns(3)
                n_id = a.text_input(_("ID (латиницей)"), placeholder="RES-CORR-02")
                n_doc = b.selectbox(_("Документ"), list(kb.documents) or ["СП РК"], accept_new_options=True)
                n_clause = c.text_input(_("Пункт"), placeholder="п. 4.2.5")
                n_topic = st.text_input(_("Тема"), placeholder="Коридоры, ширина")
                n_text = st.text_area(_("Текст требования"))
                a, b = st.columns([3, 1])
                n_kw = a.text_input(_("Ключевые слова через запятую"), placeholder="коридор, ширина")
                n_status = b.selectbox(_("Статус"), ["to_verify", "verified"],
                                       format_func=lambda x: _("сверено") if x == "verified" else _("требует сверки"))
                pwd = st.text_input(_("Пароль редактора"), type="password")
                if st.form_submit_button(_("Сохранить в базу"), type="primary"):
                    if pwd != _secrets().get("ADMIN_PASSWORD", "normacheck"):
                        st.error(_("Неверный пароль редактора."))
                    elif not (n_id.strip() and n_clause.strip() and n_text.strip()):
                        st.error(_("Заполните ID, пункт и текст требования."))
                    else:
                        try:
                            db.add_norm(n_id.strip(), n_doc, n_clause.strip(), n_topic.strip() or "Прочее",
                                        n_text.strip(), [k.strip() for k in n_kw.split(",") if k.strip()],
                                        n_status)
                            load_kb.clear()
                            st.success(_("Норма добавлена в базу."))
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))

# ---------------------------------------------------------------- Вход и кабинет
def page_account():
    if not db:
        st.warning(_("Вход недоступен: база данных не подключена."))
        return
    user = ss.get("user")
    if user:
        st.subheader(_("Личный кабинет"))
        st.markdown(f"### 👤 {user['display_name']}")
        st.caption(_("Логин: {u}", u=user["username"]))
        us = db.user_stats(user["id"])
        a, b, _blank = st.columns([1, 1, 2])
        a.metric(_("Мои проекты"), us["projects"])
        b.metric(_("Мои проверки"), us["checks"])
        st.write(_("Все проверки, которые вы делаете после входа, сохраняются в ваш кабинет. "
                   "Другие пользователи их не видят."))
        a, b, _blank = st.columns([1.3, 1, 2])
        with a:
            st.page_link(PAGES["page_hist"], label=_("Открыть мою историю →"), icon="📈")
        if b.button(_("Выйти"), width="stretch"):
            ss["user"] = None
            ss["prev_check_id"] = None
            st.rerun()
        return

    st.subheader(_("Вход и регистрация"))
    st.caption(_("Вход необязателен: проверять проекты можно и без него. С аккаунтом у вас будет своя история "
                 "проектов, которую не видят другие."))
    t_in, t_up = st.tabs([_("Вход"), _("Регистрация")])
    with t_in:
        with st.form("login_form"):
            u = st.text_input(_("Логин"))
            pw = st.text_input(_("Пароль"), type="password")
            if st.form_submit_button(_("Войти"), type="primary"):
                found = db.login(u, pw)
                if found:
                    ss["user"], ss["prev_check_id"] = found, None
                    st.rerun()
                else:
                    st.error(_("Неверный логин или пароль."))
        st.info(_("Демо-аккаунт для проверки: логин {u}, пароль {p}", u=DEMO_USER, p=DEMO_PASSWORD))
    with t_up:
        with st.form("signup_form"):
            name = st.text_input(_("Имя (как к вам обращаться)"))
            u = st.text_input(_("Логин"), help=_("3–32 символа: латинские буквы, цифры, точка, дефис, подчёркивание"))
            pw = st.text_input(_("Пароль"), type="password", help=_("Не короче 6 символов"))
            pw2 = st.text_input(_("Повторите пароль"), type="password")
            if st.form_submit_button(_("Зарегистрироваться"), type="primary"):
                if pw != pw2:
                    st.error(_("Пароли не совпадают."))
                else:
                    try:
                        ss["user"] = db.register(u, pw, name)
                        ss["prev_check_id"] = None
                        st.rerun()
                    except ValueError as e:
                        st.error({"bad_username": _("Логин: 3–32 символа, латинские буквы, цифры, точка, дефис, подчёркивание."),
                                  "short_password": _("Пароль должен быть не короче 6 символов."),
                                  "taken": _("Такой логин уже занят.")}.get(str(e), str(e)))
        st.caption(_("Пароль хранится только в виде хеша (PBKDF2-SHA256), в открытом виде его не видит никто."))


# ---------------------------------------------------------------- Главная
FEATURES = [  # раздел, значок, заголовок, ключ описания
    ("page_doc", "📄", "Разбор пояснительной записки", "F_DOC"),
    ("page_check", "📐", "Проверка проекта", "F_CHECK"),
    ("page_qa", "💬", "Вопрос по нормам", "F_QA"),
    ("page_report", "📑", "Отчёт", "F_REPORT"),
    ("page_hist", "📈", "История и прогресс", "F_HIST"),
    ("page_kb", "📚", "База знаний", "F_KB"),
]


def page_home():
    try:
        n_checks = db.stats()["checks"] if db else None
    except Exception:
        n_checks = None
    st.markdown(ui.hero(len(kb), len(kb.documents) or 4, "30+", n_checks, L()), unsafe_allow_html=True)
    a, b, c, _blank = st.columns([1.2, 1.4, 0.8, 0.8])
    if a.button(_("Начать проверку →"), type="primary", width="stretch"):
        st.switch_page(PAGES["page_doc"])
    if b.button(_("Попробовать на примере"), width="stretch"):
        ss["doc_text"] = EXAMPLE.read_text(encoding="utf-8")
        st.switch_page(PAGES["page_doc"])
    if not ss.get("user") and c.button(_("Вход"), icon=":material/login:", width="stretch"):
        st.switch_page(PAGES["page_account"])

    st.markdown("### " + _("Что умеет NormaCheck KZ"))
    for row in range(0, len(FEATURES), 3):
        cols = st.columns(3)
        for col, (key, icon, title, text) in zip(cols, FEATURES[row:row + 3]):
            with col.container(key=f"nc_feature_{key}"):
                st.markdown(ui.feature(icon, _(title), _(text)), unsafe_allow_html=True)
                st.page_link(PAGES[key], label=_("Открыть раздел →"))

    st.markdown("### " + _("Почему не обычный чат-бот"))
    a, b, c = st.columns(3)
    a.markdown(ui.why("🇰🇿", _("Только нормы РК"), _("W_KZ")), unsafe_allow_html=True)
    b.markdown(ui.why("🧮", _("Числа считает код"), _("W_CODE")), unsafe_allow_html=True)
    c.markdown(ui.why("🔁", _("Помогает исправить"), _("W_FIX")), unsafe_allow_html=True)


PAGES = {
    "page_home": st.Page(page_home, title=_("Главная"), icon=":material/home:", url_path="home", default=True),
    "page_doc": st.Page(page_doc, title=_("Записка"), icon=":material/description:", url_path="zapiska"),
    "page_check": st.Page(page_check, title=_("Проверка"), icon=":material/fact_check:", url_path="proverka"),
    "page_qa": st.Page(page_qa, title=_("Вопросы"), icon=":material/forum:", url_path="voprosy"),
    "page_report": st.Page(page_report, title=_("Отчёт"), icon=":material/download:", url_path="otchet"),
    "page_hist": st.Page(page_hist, title=_("История"), icon=":material/monitoring:", url_path="istoriya"),
    "page_kb": st.Page(page_kb, title=_("Нормы"), icon=":material/menu_book:", url_path="normy"),
    "page_account": st.Page(page_account, title=(ss["user"]["display_name"] if ss.get("user") else _("Вход")),
                            icon=":material/person:", url_path="vhod"),
}
nav = st.navigation(list(PAGES.values()), position="top")
if ss.pop("go_account", False) and nav is not PAGES["page_account"]:
    st.switch_page(PAGES["page_account"])
if nav is PAGES["page_home"]:
    _left, _right = st.columns([6, 1])
    with _right:
        if ss.get("user"):
            st.page_link(PAGES["page_account"], label=ss["user"]["display_name"], icon=":material/account_circle:")
        else:
            st.page_link(PAGES["page_account"], label=_("Вход"), icon=":material/login:")
nav.run()

if db:
    db_slot.markdown(ui.status_line(True, _("База данных: {k} · проверок: {n}", k=db.kind, n=db.stats()['checks'])),
                     unsafe_allow_html=True)
