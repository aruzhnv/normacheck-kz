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
from normacheck.extractor import extract_params, read_file
from normacheck.db import Database, compliance_score
from normacheck.kb import DEFAULT_KB_PATH, KnowledgeBase
from normacheck.llm import LLM, LLMConfig
from normacheck.report import build_docx, build_markdown
from normacheck.retriever import NormRetriever
from normacheck.visual import ICON, building_svg, gauge_svg, group_by_zone
from normacheck.rules import (OK, ROOM_TYPES, SUBREGIONS, VIOLATION, ProjectParams, Room, check_project,
                              summarize)

ROOT = Path(__file__).parent
EXAMPLE = ROOT / "data" / "examples" / "poyasnitelnaya_zapiska.txt"

KZ_TZ = timezone(timedelta(hours=5))  # единое время Казахстана, UTC+5


def kz_time(series: pd.Series) -> pd.Series:
    """Время из базы хранится в UTC — показываем по Казахстану."""
    return pd.to_datetime(series, utc=True).dt.tz_convert(KZ_TZ)


st.set_page_config(page_title="NormaCheck KZ", page_icon="🏛️", layout="wide")


def _secrets() -> dict:
    try:
        return dict(st.secrets)
    except Exception:
        return {}


@st.cache_resource
def _connect_db() -> Database:
    db = Database.from_env(_secrets())
    db.seed_norms(DEFAULT_KB_PATH)
    return db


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
    with st.expander(f"Источники: {len(norms)} пункт(ов) норм", expanded=False):
        for n in norms:
            badge = "✅ сверено" if n.verified else "⚠️ требует сверки"
            url = kb.doc_url(n.doc)
            title = f"**{n.ref}** · `{n.id}` · {badge}"
            st.markdown(title + (f" · [документ]({url})" if url else ""))
            st.caption(n.text)


db = get_db()
kb, retriever = load_kb()
ss = st.session_state
ss.setdefault("params", ProjectParams())
ss.setdefault("findings", None)
ss.setdefault("conclusion", "")
ss.setdefault("chat", [])

# ---------------------------------------------------------------- боковая панель
with st.sidebar:
    st.title("🏛️ NormaCheck KZ")
    st.caption("ИИ-ассистент по строительным нормам Республики Казахстан")
    llm = get_llm()
    if llm.available:
        st.success(f"Модель подключена: {llm.label}")
        if st.session_state.get("api_key") and st.button("Сменить ключ"):
            st.session_state["api_key"] = ""
            st.rerun()
    else:
        st.warning("Модель не подключена — работает офлайн-режим (поиск и проверка без текста ИИ).")
        st.text_input("API-ключ (Gemini / Groq / OpenAI)", type="password", key="user_key_input",
                      on_change=save_key,
                      help="Ключ хранится до закрытия вкладки. Чтобы не вводить каждый раз, "
                           "запишите его в .streamlit/secrets.toml.")
    n_ver = sum(1 for n in kb.norms if n.verified)
    st.metric("Пунктов норм в базе", len(kb), help="Свои данные проекта: data/norms.json")
    st.caption(f"Сверено с официальными текстами: {n_ver} · требует сверки: {len(kb) - n_ver}")
    if db:
        db_slot = st.empty()  # заполняется в конце скрипта, чтобы учесть только что сохранённую проверку
    else:
        st.caption("🗄️ База данных недоступна — история не сохраняется.")
        if ss.get("db_error"):
            st.caption(f"Причина: {ss['db_error']}")
    st.divider()
    st.markdown("**Сценарий работы**\n1. Загрузите записку или введите параметры\n"
                "2. Запустите проверку\n3. Задайте вопросы по замечаниям\n4. Скачайте отчёт")
    st.divider()
    st.caption("Справочный инструмент для студентов. Не заменяет экспертизу проекта.")

tab_doc, tab_check, tab_qa, tab_report, tab_hist, tab_kb = st.tabs(
    ["📄 1. Разбор записки", "📐 2. Проверка проекта", "💬 3. Вопрос по нормам", "📑 4. Отчёт",
     "📈 История и прогресс", "📚 База норм"])
import streamlit as st

st.sidebar.warning(
    "⚠️ **Обратите внимание:** Приложение работает в учебном режиме и не заменяет "
    "государственную или ведомственную экспертизу. Все результаты носят справочный характер, "
    "требуют проверки специалистом (ГИП/ГАП) и сверки с актуальной базой НТД "
    "([egfntd.kz](https://egfntd.kz) / [adilet.zan.kz](https://adilet.zan.kz))."
)
# ---------------------------------------------------------------- 1. Разбор записки
with tab_doc:
    st.subheader("Разбор пояснительной записки")
    st.write("Загрузите пояснительную записку (PDF, DOCX, TXT) или вставьте текст. "
             "ИИ найдёт в ней параметры здания и заполнит форму проверки.")
    c1, c2 = st.columns([2, 1])
    with c1:
        up = st.file_uploader("Файл записки", type=["pdf", "docx", "txt"])
        st.caption("Файл не сохраняется на сервере. Текст передаётся языковой модели — "
                   "уберите титульный лист с ФИО, если не хотите их отправлять.")
    with c2:
        st.write("")
        st.write("")
        if st.button("Подставить учебный пример", width="stretch"):
            ss["doc_text"] = EXAMPLE.read_text(encoding="utf-8")
    if up is not None and ss.get("uploaded_name") != up.name:
        try:
            ss["doc_text"] = read_file(up.name, up.getvalue())
            ss["uploaded_name"] = up.name
        except Exception as e:
            st.error(f"Не удалось прочитать файл: {e}")
    text = st.text_area("Текст записки", key="doc_text", height=260,
                        placeholder="Например: «Ширина внеквартирного коридора — 1,3 м, уклон пандуса — 10 %…»")
    if st.button("🔍 Извлечь параметры", type="primary", disabled=not (text or "").strip()):
        with st.spinner("Читаю записку…"):
            params, how = extract_params(text, llm)
        ss["params"] = params
        ss["findings"] = None
        ss["conclusion"] = ""
        ss["form_version"] = ss.get("form_version", 0) + 1
        st.success(f"{how}. Найдено показателей: {params.filled_count()}. "
                   "Проверьте их на вкладке «2. Проверка проекта».")
    if ss["params"].filled_count() and text:
        d = {k: v for k, v in ss["params"].to_dict().items() if v not in (None, [], "") and k != "rooms"}
        with st.expander("Что извлечено", expanded=True):
            st.json(d)
            if ss["params"].rooms:
                st.dataframe(pd.DataFrame([r.__dict__ for r in ss["params"].rooms]), hide_index=True)
        if st.button("💡 Что ещё стоит проверить (ИИ)"):
            with st.spinner("Сопоставляю описание с базой норм…"):
                ans = suggest_missing_checks(text, retriever, llm)
            st.markdown(ans.text)
            if ans.note:
                st.info(ans.note)
            show_sources(kb, ans.sources)

# ---------------------------------------------------------------- 2. Проверка
with tab_check:
    st.subheader("Проверка параметров проекта")
    st.caption("Заполняйте только то, что есть в проекте: пустые поля не проверяются.")
    p: ProjectParams = ss["params"]
    v = ss.get("form_version", 0)

    def tri(label, value, key):
        opts = ["не указано", "да", "нет"]
        idx = 0 if value is None else (1 if value else 2)
        r = st.selectbox(label, opts, index=idx, key=f"{key}_{v}")
        return None if r == opts[0] else r == "да"

    with st.form(f"check_{v}"):
        with st.expander("Общие данные", expanded=True):
            a, b, c, d = st.columns(4)
            name = a.text_input("Название объекта", p.name, key=f"name_{v}")
            btype = b.selectbox("Тип здания", ["жилой многоквартирный", "общественный"],
                                index=0 if "жил" in p.building_type else 1, key=f"btype_{v}")
            floors = c.number_input("Этажей", value=p.floors, key=f"floors_{v}", step=1, min_value=1)
            sub_idx = SUBREGIONS.index(p.climate_subregion) if p.climate_subregion in SUBREGIONS else 0
            subregion = d.selectbox("Климатический подрайон", SUBREGIONS, index=sub_idx, key=f"sub_{v}")
            a, b, c, d = st.columns(4)
            height = a.number_input("Высота здания, м", value=p.building_height_m, key=f"height_{v}",
                                    step=0.1, format="%.1f", min_value=0.0)
            top = b.number_input("Отметка пола верхнего этажа, м", value=p.top_floor_level_m, key=f"top_{v}",
                                 step=0.1, format="%.1f", min_value=0.0)
            ceil = c.number_input("Высота жилых комнат, м", value=p.ceiling_height_m, key=f"ceil_{v}",
                                  step=0.05, format="%.2f", min_value=0.0)
            hall = d.number_input("Высота внутрикв. коридоров, м", value=p.hall_height_m, key=f"hall_{v}",
                                  step=0.05, format="%.2f", min_value=0.0)

        with st.expander("Помещения квартир (экспликация)", expanded=bool(p.rooms)):
            rows = [r.__dict__ for r in p.rooms] or [Room().__dict__]
            df = pd.DataFrame(rows).rename(columns={
                "apartment": "Квартира", "apartment_rooms": "Комнат в квартире", "name": "Помещение",
                "type": "Тип", "area_m2": "Площадь, м²", "persons": "Человек"})
            rooms_df = st.data_editor(df, num_rows="dynamic", hide_index=True, key=f"rooms_{v}",
                                      column_config={"Тип": st.column_config.SelectboxColumn(options=ROOM_TYPES)})

        with st.expander("Коридоры, лестницы, эвакуация", expanded=True):
            a, b, c, d = st.columns(4)
            cor_w = a.number_input("Ширина внекв. коридора, м", value=p.corridor_width_m, key=f"corw_{v}",
                                   step=0.05, min_value=0.0)
            cor_l = b.number_input("Длина коридора, м", value=p.corridor_length_m, key=f"corl_{v}",
                                   step=1.0, format="%.1f", min_value=0.0)
            st_type = c.selectbox("Тип дома", ["секционный", "коридорный"],
                                  index=1 if "корид" in (p.stair_type or "") else 0, key=f"stt_{v}")
            st_cnt = d.number_input("Лестничных клеток в секции", value=p.staircases_count, key=f"stc_{v}",
                                    step=1, min_value=1)
            a, b, c, d = st.columns(4)
            st_w = a.number_input("Ширина марша, м", value=p.stair_width_m, key=f"stw_{v}", step=0.05, min_value=0.0)
            st_x = b.number_input("Уклон марша 1 : x", value=p.stair_slope_x, key=f"stx_{v}", step=0.05,
                                  min_value=0.0, help="Например, 1:2 → введите 2")
            st_gap = c.number_input("Зазор между маршами, мм", value=p.stair_gap_mm, key=f"stg_{v}",
                                    step=5.0, format="%.0f", min_value=0.0)
            evac = d.number_input("Человек на один выход", value=p.evacuees_per_exit, key=f"evac_{v}",
                                  step=1, min_value=0)
            a, b, c, d = st.columns(4)
            ex_w = a.number_input("Ширина эвак. выхода, м", value=p.exit_width_m, key=f"exw_{v}", step=0.05, min_value=0.0)
            ex_h = b.number_input("Высота эвак. выхода, м", value=p.exit_height_m, key=f"exh_{v}", step=0.05, min_value=0.0)
            apt_area = c.number_input("Площадь квартир на этаже, м²", value=p.apartments_area_per_floor_m2,
                                      key=f"apa_{v}", step=10.0, format="%.0f", min_value=0.0)
            with d:
                emerg = tri("Аварийные выходы из квартир", p.has_emergency_exits, "emerg")
            a, b, c, d = st.columns(4)
            wall = a.number_input("Глухой простенок балкона, м", value=p.balcony_blind_wall_m, key=f"wall_{v}",
                                  step=0.05, min_value=0.0)
            with b:
                lift = tri("Лифт", p.has_lift, "lift")
            cab = c.number_input("Больший размер кабины лифта, мм", value=p.lift_cabin_max_side_mm,
                                 key=f"cab_{v}", step=50.0, format="%.0f", min_value=0.0)
            roof_s = d.number_input("Уклон кровли, %", value=p.roof_slope_percent, key=f"roofs_{v}",
                                    step=1.0, format="%.1f", min_value=0.0)
            with a:
                roof_f = tri("Ограждение кровли", p.roof_fence, "rooff")

        with st.expander("Доступность для МГН", expanded=True):
            a, b, c, d = st.columns(4)
            r_s = a.number_input("Уклон пандуса, %", value=p.ramp_slope_percent, key=f"rs_{v}", step=0.5,
                                 format="%.1f", min_value=0.0, help="1:12 = 8,3 %; 1:20 = 5 %")
            r_h = b.number_input("Высота подъёма пандуса, м", value=p.ramp_rise_m, key=f"rh_{v}", step=0.05, min_value=0.0)
            r_w = c.number_input("Ширина пандуса, м", value=p.ramp_width_m, key=f"rw_{v}", step=0.05, min_value=0.0)
            r_l = d.number_input("Длина марша пандуса, м", value=p.ramp_flight_length_m, key=f"rl_{v}",
                                 step=0.5, format="%.1f", min_value=0.0)
            a, b, c, d = st.columns(4)
            door = a.number_input("Ширина входной двери, м", value=p.entrance_door_width_m, key=f"door_{v}",
                                  step=0.05, min_value=0.0)
            thr = b.number_input("Высота порога, м", value=p.threshold_height_m, key=f"thr_{v}", step=0.001,
                                 format="%.3f", min_value=0.0, help="14 мм = 0,014 м")
            mgn_c = c.number_input("Ширина коридора для МГН, м", value=p.mgn_corridor_width_m, key=f"mgnc_{v}",
                                   step=0.05, min_value=0.0)
            pk_d = d.number_input("От мест МГН до входа, м", value=p.parking_mgn_distance_m, key=f"pkd_{v}",
                                  step=5.0, format="%.0f", min_value=0.0)
            a, b, c, d = st.columns(4)
            pk_t = a.number_input("Машино-мест всего", value=p.parking_total, key=f"pkt_{v}", step=1, min_value=0)
            pk_m = b.number_input("Из них для МГН", value=p.parking_mgn, key=f"pkm_{v}", step=1, min_value=0)

        with st.expander("Инсоляция", expanded=True):
            a, b, c, d = st.columns(4)
            ins = a.number_input("Инсоляция квартир, ч", value=p.insolation_hours, key=f"ins_{v}", step=0.5,
                                 format="%.1f", min_value=0.0)
            with b:
                ins_br = tri("Инсоляция прерывистая", p.insolation_interrupted, "insbr")
            ins_pg = c.number_input("Инсоляция детской площадки, ч", value=p.playground_insolation_hours,
                                    key=f"inspg_{v}", step=0.5, format="%.1f", min_value=0.0)

        go = st.form_submit_button("✅ Проверить проект", type="primary", width="stretch")

    if go:
        rooms = []
        for _, r in rooms_df.iterrows():
            try:
                area = float(r["Площадь, м²"])
            except (TypeError, ValueError):
                continue
            if area > 0:
                rooms.append(Room(str(r["Квартира"] or "кв."), int(r["Комнат в квартире"] or 1),
                                  str(r["Помещение"] or ""), str(r["Тип"] or "общая комната"), area,
                                  int(r["Человек"] or 1)))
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
        with st.spinner("ИИ готовит заключение…"):
            concl = explain_findings(ss["params"], ss["findings"], retriever, llm)
        ss["conclusion"] = concl.text
        ss["conclusion_note"] = concl.note
        if db and ss["findings"]:
            try:
                prev = db.checks_of(ss["params"].name or "Проект")
                ss["check_id"] = db.save_check(ss["params"], ss["findings"], concl.text)
                ss["prev_check_id"] = prev[-1]["id"] if prev else None
            except Exception as e:
                st.warning(f"Проверка выполнена, но не сохранилась в базе: {e}")

    findings = ss["findings"]
    if findings is not None:
        if not findings:
            st.info("Нет данных для проверки: заполните хотя бы один показатель.")
        else:
            s = summarize(findings)
            score = compliance_score(s["total"], s["violation"], s["warning"])
            g, m = st.columns([1, 1.4], vertical_alignment="center")
            with g:
                st.markdown("**Индекс соответствия нормам**")
                st.markdown(gauge_svg(score), unsafe_allow_html=True)
            with m:
                a, b = st.columns(2)
                a.metric("Проверено пунктов", s["total"])
                b.metric("🔴 Нарушений", s["violation"])
                a.metric("🟡 Уточнить", s["warning"])
                b.metric("🟢 Соответствует", s["ok"])
                st.caption("Индекс = доля пунктов без нарушений; «уточнить» считается за половину.")

            zones = group_by_zone(findings)
            st.markdown("#### Где проблемы в здании")
            st.markdown(building_svg(zones), unsafe_allow_html=True)
            checked = [z for z in zones.values() if z.findings]
            pick = st.pills(
                "Выберите зону, чтобы увидеть её замечания", [z.key for z in checked],
                format_func=lambda k: f"{ICON[zones[k].status]} {zones[k].name}"
                + (f" · {zones[k].n_bad}" if zones[k].n_bad else ""),
                key="zone_pick")
            if pick:
                z = zones[pick]
                with st.container(border=True):
                    st.markdown(f"**{ICON[z.status]} {z.name}**: проверено {len(z.findings)}, "
                                f"нарушений {z.n_bad}")
                    for f in sorted(z.findings, key=lambda x: {VIOLATION: 0, "warning": 1, OK: 2}[x.status]):
                        line = f"{ICON[f.status]} **{f.title}** — факт: {f.actual}, норма: {f.required}"
                        if f.status != OK and f.advice:
                            line += f"  \n  ↳ *Как исправить:* {f.advice}"
                        st.markdown(line)
            prev_id = ss.get("prev_check_id")
            prev = db.load_check(prev_id) if (db and prev_id) else None
            if prev:
                ch = Database.diff(prev[1], findings)
                old_v = sum(1 for x in prev[1] if x.status == VIOLATION)
                st.info(f"📈 По сравнению с прошлой проверкой этого проекта: нарушений было **{old_v}**, "
                        f"стало **{s['violation']}**. Исправлено: {len(ch['fixed'])}, новых: {len(ch['new'])}. "
                        "Подробности — на вкладке «История и прогресс».")
            elif db and ss.get("check_id"):
                st.caption("💾 Проверка сохранена. Исправьте проект и проверьте снова — "
                           "на вкладке «История и прогресс» появится динамика.")
            order = {VIOLATION: 0, "warning": 1, OK: 2}
            sorted_findings = sorted(findings, key=lambda x: order[x.status])
            priority_findings = [x for x in sorted_findings if x.status == VIOLATION]
            other_findings = [x for x in sorted_findings if x.status != VIOLATION]

            def render_finding_card(item, expanded: bool = False):
                icon = {"violation": "🔴", "warning": "🟡", "ok": "🟢"}[item.status]
                refs = "; ".join(n.ref for n in retriever.by_ids(item.norm_ids)) or "—"
                with st.expander(
                    f"{icon} {item.title} — факт: {item.actual} | норма: {item.required} | {refs}",
                    expanded=expanded,
                ):
                    c1, c2, c3 = st.columns(3)
                    c1.markdown(f"**Фактическое значение:**\n\n`{item.actual}`")
                    c2.markdown(f"**Требование:**\n\n`{item.required}`")
                    c3.markdown(f"**Нормативное основание:**\n\n`{refs}`")
                    st.write(item.message)
                    if item.advice:
                        st.markdown(f"**Как исправить:** {item.advice}")
                    for n in retriever.by_ids(item.norm_ids):
                        st.caption(f"«{n.text}»" + ("" if n.verified else " — ⚠️ требует сверки с актуальной редакцией"))

            if priority_findings:
                st.markdown("#### 🚨 Приоритетные замечания (нарушения)")
                for f in priority_findings:
                    render_finding_card(f, expanded=True)

            if other_findings:
                st.markdown("#### Остальные пункты проверки")
                for f in other_findings:
                    render_finding_card(f, expanded=False)
            st.markdown("### Заключение ИИ-ассистента")
            st.markdown(ss["conclusion"])
            if ss.get("conclusion_note"):
                st.info(ss["conclusion_note"])
            st.success("Отчёт готов — скачайте его на вкладке «4. Отчёт».")

# ---------------------------------------------------------------- 3. Вопросы
with tab_qa:
    st.subheader("Вопрос по нормам")
    st.caption("Ассистент отвечает только по своей базе норм РК и показывает пункты, на которые опирается.")
    examples = ["Какой уклон пандуса допускается?", "Минимальная площадь кухни в однокомнатной квартире?",
                "Когда из квартиры нужен аварийный выход?", "Сколько парковочных мест нужно для инвалидов?"]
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
                c1, c2, _ = st.columns([1, 1, 10])
                if c1.button("👍", key=f"up_{i}"):
                    log_feedback("qa", m.get("q", ""), m["text"], "good")
                    st.toast("Спасибо за оценку")
                if c2.button("👎", key=f"down_{i}"):
                    log_feedback("qa", m.get("q", ""), m["text"], "bad")
                    st.toast("Записали, разберёмся")
    q = st.chat_input("Например: какой должна быть ширина коридора в жилом доме?") or picked
    if q:
        ss["chat"].append({"role": "user", "text": q})
        with st.spinner("Ищу в нормах…"):
            ans = answer_question(q, retriever, llm)
        ss["chat"].append({"role": "assistant", "text": ans.text, "note": ans.note, "q": q,
                           "sources": [n.id for n in ans.sources]})
        if db:
            try:
                db.log_question(q, ans.text, [n.id for n in ans.sources])
            except Exception:
                pass
        st.rerun()

# ---------------------------------------------------------------- 4. Отчёт
with tab_report:
    st.subheader("Отчёт с замечаниями")
    if not ss["findings"]:
        st.info("Сначала выполните проверку на вкладке «2. Проверка проекта».")
    else:
        md = build_markdown(ss["params"], ss["findings"], ss["conclusion"], kb)
        docx_bytes = build_docx(ss["params"], ss["findings"], ss["conclusion"], kb)
        a, b = st.columns(2)
        a.download_button("⬇️ Скачать отчёт (DOCX)", docx_bytes, file_name="normacheck_report.docx",
                          mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                          type="primary", width="stretch")
        b.download_button("⬇️ Скачать отчёт (Markdown)", md.encode("utf-8"), file_name="normacheck_report.md",
                          mime="text/markdown", width="stretch")
        st.markdown(md)

# ---------------------------------------------------------------- История и прогресс
STATUS_COLORS = alt.Scale(domain=["Нарушения", "Уточнить", "Соответствует"],
                          range=["#d64545", "#e0a526", "#2e9e6a"])

with tab_hist:
    if not db:
        st.warning("База данных не подключена — история проверок недоступна. "
                   + (f"Ошибка: {ss.get('db_error')}" if ss.get("db_error") else ""))
    else:
        st.subheader("Мой проект: было → стало")
        st.caption("Каждая проверка сохраняется в базе данных. Исправьте проект, проверьте снова "
                   "под тем же названием объекта — и здесь будет видно, как уменьшается число нарушений.")
        projects = db.projects()
        if not projects:
            st.info("Пока нет сохранённых проверок. Выполните проверку на вкладке «2. Проверка проекта».")
        else:
            names = [pr["project"] for pr in projects]
            cur = ss["params"].name if ss["params"].name in names else names[0]
            proj = st.selectbox("Проект", names, index=names.index(cur),
                                format_func=lambda n: f"{n} · проверок: "
                                f"{next(pr['n'] for pr in projects if pr['project'] == n)}")
            history = db.checks_of(proj)
            first, last = history[0], history[-1]

            a, b, c, d = st.columns(4)
            a.metric("Проверок", len(history))
            b.metric("Нарушений сейчас", last["violations"],
                     delta=last["violations"] - first["violations"] if len(history) > 1 else None,
                     delta_color="inverse")
            c.metric("Индекс соответствия", f"{last['score']:.0f} %",
                     delta=f"{last['score'] - first['score']:+.0f} п.п." if len(history) > 1 else None)
            d.metric("Первая проверка", kz_time(pd.Series([first["created_at"]])).iloc[0].strftime("%d.%m.%Y"))

            hdf = pd.DataFrame(history)
            hdf["created_at"] = kz_time(hdf["created_at"])
            hdf["Версия"] = [f"v{i}" for i in range(1, len(hdf) + 1)]
            long = hdf.melt(id_vars=["Версия"], value_vars=["violations", "warnings", "ok"],
                            var_name="Статус", value_name="Пунктов")
            long["Статус"] = long["Статус"].map({"violations": "Нарушения", "warnings": "Уточнить",
                                                 "ok": "Соответствует"})
            chart = (alt.Chart(long).mark_bar()
                     .encode(x=alt.X("Версия:N", sort=list(hdf["Версия"]), title="Версия проекта",
                                     axis=alt.Axis(labelAngle=0)),
                             y=alt.Y("Пунктов:Q", title="Пунктов проверки"),
                             color=alt.Color("Статус:N", scale=STATUS_COLORS, legend=alt.Legend(orient="top")),
                             order=alt.Order("Статус:N", sort="descending"),
                             tooltip=["Версия", "Статус", "Пунктов"])
                     .properties(height=280))
            st.altair_chart(chart, width="stretch")

            if len(history) > 1:
                st.markdown("#### Что изменилось с первой версии")
                old = db.load_check(first["id"])
                new = db.load_check(last["id"])
                ch = Database.diff(old[1], new[1])
                c1, c2, c3 = st.columns(3)
                with c1:
                    st.markdown(f"**✅ Исправлено: {len(ch['fixed'])}**")
                    for f in ch["fixed"]:
                        st.success(f"{f.title}\n\nсейчас: {f.actual}")
                with c2:
                    st.markdown(f"**🔴 Осталось: {len(ch['left'])}**")
                    for f in ch["left"]:
                        st.error(f"{f.title}\n\n{f.actual} → нужно {f.required}")
                with c3:
                    st.markdown(f"**⚠️ Появилось новых: {len(ch['new'])}**")
                    for f in ch["new"]:
                        st.warning(f"{f.title}\n\n{f.actual} → нужно {f.required}")

            st.markdown("#### Все проверки проекта")
            show = hdf[["Версия", "created_at", "violations", "warnings", "ok", "score", "id"]].rename(columns={
                "created_at": "Дата", "violations": "Нарушений", "warnings": "Уточнить",
                "ok": "Соответствует", "score": "Индекс, %", "id": "№ в базе"})
            show["Дата"] = show["Дата"].dt.strftime("%d.%m.%Y %H:%M")
            st.dataframe(show.iloc[::-1], hide_index=True, width="stretch")
            a, b, _ = st.columns([2, 1, 2])
            pick = a.selectbox("Открыть версию", list(hdf["Версия"])[::-1], label_visibility="collapsed")
            if b.button("Открыть", width="stretch"):
                if restore_check(int(hdf.loc[hdf["Версия"] == pick, "id"].iloc[0])):
                    ss["prev_check_id"] = None
                    st.success(f"Версия {pick} загружена — см. вкладки «2. Проверка проекта» и «4. Отчёт».")

        st.divider()
        st.subheader("Статистика сервиса")
        stt = db.stats()
        a, b, c, d = st.columns(4)
        a.metric("Проверок всего", stt["checks"])
        b.metric("Проектов", stt["projects"])
        c.metric("Вопросов по нормам", stt["questions"])
        d.metric("Полезных ответов 👍", f"{stt['good_share']} %" if stt["good_share"] is not None else "—",
                 help=f"👍 {stt['good']} · 👎 {stt['bad']}")
        if stt["top_violations"]:
            st.markdown("**Самые частые нарушения в проектах студентов**")
            tv = pd.DataFrame(stt["top_violations"], columns=["Нарушение", "Раз"])
            st.altair_chart(
                alt.Chart(tv).mark_bar(color="#d64545")
                .encode(x=alt.X("Раз:Q", title="Сколько раз встретилось"),
                        y=alt.Y("Нарушение:N", sort="-x", title=None, axis=alt.Axis(labelLimit=320)),
                        tooltip=["Нарушение", "Раз"])
                .properties(height=36 * len(tv) + 20),
                width="stretch")
            st.caption("Эти данные показывают, какие нормы студенты нарушают чаще всего, — "
                       "на них стоит обратить внимание при проектировании.")

# ---------------------------------------------------------------- База норм
with tab_kb:
    st.subheader("База знаний")
    st.write("Пункты норм, по которым работает ассистент. Статус показывает, сверен ли текст с официальной публикацией.")
    flt = st.text_input("Фильтр по тексту", "")
    rows = [{"id": n.id, "Документ": n.doc, "Пункт": n.clause, "Тема": n.topic, "Требование": n.text,
             "Статус": "сверено" if n.verified else "требует сверки"} for n in kb.norms
            if flt.lower() in (n.text + n.topic + n.doc).lower()]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=520)
    if not db:
        st.caption("Чтобы добавить норму, допишите запись в data/norms.json и перезапустите приложение.")
    else:
        st.caption(f"Нормы хранятся в базе данных ({db.kind}). Новая норма сразу участвует в поиске и ответах.")
        with st.expander("➕ Добавить пункт нормы"):
            with st.form("add_norm", clear_on_submit=True):
                a, b, c = st.columns(3)
                n_id = a.text_input("ID (латиницей)", placeholder="RES-CORR-02")
                n_doc = b.selectbox("Документ", list(kb.documents) or ["СП РК"], accept_new_options=True)
                n_clause = c.text_input("Пункт", placeholder="п. 4.2.5")
                n_topic = st.text_input("Тема", placeholder="Коридоры, ширина")
                n_text = st.text_area("Текст требования")
                a, b = st.columns([3, 1])
                n_kw = a.text_input("Ключевые слова через запятую", placeholder="коридор, ширина")
                n_status = b.selectbox("Статус", ["to_verify", "verified"],
                                       format_func=lambda x: "сверено" if x == "verified" else "требует сверки")
                pwd = st.text_input("Пароль редактора", type="password")
                if st.form_submit_button("Сохранить в базу", type="primary"):
                    if pwd != _secrets().get("ADMIN_PASSWORD", "normacheck"):
                        st.error("Неверный пароль редактора.")
                    elif not (n_id.strip() and n_clause.strip() and n_text.strip()):
                        st.error("Заполните ID, пункт и текст требования.")
                    else:
                        try:
                            db.add_norm(n_id.strip(), n_doc, n_clause.strip(), n_topic.strip() or "Прочее",
                                        n_text.strip(), [k.strip() for k in n_kw.split(",") if k.strip()],
                                        n_status)
                            load_kb.clear()
                            st.success("Норма добавлена в базу.")
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))

if db:
    db_slot.caption(f"🗄️ База данных: {db.kind} · проверок сохранено: {db.stats()['checks']}")
