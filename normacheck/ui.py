"""Оформление NormaCheck KZ: стиль «архитектурный чертёж».

Синька (тёмно-синий с сеткой) — первый экран; тёплая «бумага» — фон страницы;
янтарный — акцент, как разметка на стройке. Цвета статусов те же, что на схеме здания.
"""
from __future__ import annotations

from . import i18n

CSS = """
<style>
:root{
  --nc-ink:#14213d; --nc-blue:#1e4f8f; --nc-paper:#f6f3ec; --nc-line:#e2ddd1;
  --nc-amber:#f2a516; --nc-red:#d64545; --nc-yellow:#e0a526; --nc-green:#2e9e6a; --nc-muted:#5f6675;
}
/* первый экран */
.nc-hero{position:relative;overflow:hidden;border-radius:18px;padding:30px 34px 28px;margin:4px 0 22px;
  color:#fff;background-color:#16325c;
  background-image:linear-gradient(rgba(255,255,255,.07) 1px,transparent 1px),
                   linear-gradient(90deg,rgba(255,255,255,.07) 1px,transparent 1px),
                   linear-gradient(rgba(255,255,255,.035) 1px,transparent 1px),
                   linear-gradient(90deg,rgba(255,255,255,.035) 1px,transparent 1px);
  background-size:96px 96px,96px 96px,24px 24px,24px 24px;}
.nc-hero:after{content:"";position:absolute;right:-90px;bottom:-120px;width:300px;height:300px;
  border:2px dashed rgba(242,165,22,.22);border-radius:50%;}
.nc-hero-grid{position:relative;z-index:1;display:flex;gap:28px;align-items:flex-end;flex-wrap:wrap}
.nc-hero-main{flex:1 1 440px;min-width:0}
.nc-tag{display:inline-block;font-size:12px;letter-spacing:.08em;text-transform:uppercase;font-weight:700;
  color:#16325c;background:var(--nc-amber);padding:4px 10px;border-radius:6px;margin-bottom:14px}
.nc-hero h1{color:#fff !important;font-size:clamp(26px,3.2vw,38px) !important;line-height:1.12 !important;
  margin:0 0 10px !important;padding:0 !important;font-weight:800 !important}
.nc-hero p{color:rgba(255,255,255,.82);font-size:16px;margin:0 0 18px;max-width:640px}
.nc-steps{display:flex;gap:8px;flex-wrap:wrap}
.nc-step{display:flex;align-items:center;gap:8px;background:rgba(255,255,255,.1);
  border:1px solid rgba(255,255,255,.22);border-radius:999px;padding:6px 14px 6px 6px;font-size:14px}
.nc-step b{display:inline-grid;place-items:center;width:24px;height:24px;border-radius:50%;
  background:#fff;color:#16325c;font-size:13px}
.nc-stats{display:grid;grid-template-columns:repeat(2,minmax(110px,1fr));gap:10px;flex:0 1 300px}
.nc-stat{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.2);border-radius:12px;padding:10px 14px}
.nc-stat .v{font-size:26px;font-weight:800;line-height:1.1}
.nc-stat .l{font-size:12.5px;color:rgba(255,255,255,.75)}
/* вкладки */
.stTabs [data-baseweb="tab-list"]{gap:4px;border-bottom:2px solid var(--nc-line)}
.stTabs [data-baseweb="tab"]{padding:10px 14px;border-radius:10px 10px 0 0}
.stTabs [aria-selected="true"]{background:#fff;font-weight:700}
/* карточки замечаний */
[class*="st-key-nc_card_"]{background:#fff;border:1px solid var(--nc-line);border-left-width:6px;
  border-radius:12px;padding:14px 18px 10px;}
[class*="st-key-nc_card_violation"]{border-left-color:var(--nc-red)}
[class*="st-key-nc_card_warning"]{border-left-color:var(--nc-yellow)}
[class*="st-key-nc_card_ok"]{border-left-color:var(--nc-green)}
.nc-card-head{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:6px}
.nc-chip{font-size:12px;font-weight:700;padding:3px 9px;border-radius:999px;white-space:nowrap}
.nc-chip.violation{background:#fde3e3;color:#a32020}
.nc-chip.warning{background:#fff4d6;color:#8a6100}
.nc-chip.ok{background:#e3f5ea;color:#1d6b46}
.nc-card-title{font-weight:700;font-size:16px;color:var(--nc-ink)}
.nc-facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:8px 0 10px}
.nc-fact{background:var(--nc-paper);border-radius:8px;padding:8px 12px}
.nc-fact .l{font-size:12px;color:var(--nc-muted)}
.nc-fact .v{font-weight:700;color:var(--nc-ink);font-size:15px}
.nc-fix{background:#fff8e6;border-left:3px solid var(--nc-amber);border-radius:6px;padding:8px 12px;margin:6px 0;font-size:14.5px}
/* главная: карточки возможностей */
[class*="st-key-nc_feature_"]{background:#fff;border:1px solid var(--nc-line);border-radius:14px;
  padding:18px 18px 8px;height:100%}
.nc-feat-ic{width:42px;height:42px;border-radius:11px;background:var(--nc-paper);display:grid;place-items:center;
  font-size:22px;margin-bottom:10px}
.nc-feat-t{font-weight:800;font-size:17px;color:var(--nc-ink);margin-bottom:4px}
.nc-feat-d{font-size:14.5px;color:var(--nc-muted);line-height:1.5;min-height:66px}
.nc-why{border-top:3px solid var(--nc-amber);padding:12px 2px 0}
.nc-why .t{font-weight:800;font-size:16px;color:var(--nc-ink);margin:4px 0}
.nc-why .d{font-size:14.5px;color:var(--nc-muted);line-height:1.5}
/* верхнее меню */
header[data-testid="stHeader"]{background:#16325c}
header[data-testid="stHeader"] a, header[data-testid="stHeader"] span, header[data-testid="stHeader"] p{color:#fff !important}
@media (max-width:700px){.nc-facts{grid-template-columns:1fr}.nc-hero{padding:22px 18px}}
/* «Что если»: правая колонка остаётся на экране при прокрутке ползунков */
[class*="st-key-nc_whatif_live"]{position:sticky;top:76px;background:#fff;border:1px solid var(--nc-line);
  border-radius:14px;padding:14px 16px}
[data-testid="stColumn"]:has([class*="st-key-nc_whatif_live"]){align-self:flex-start;position:sticky;top:76px}
[class*="st-key-nc_knob_"]{background:#fff;border:1px solid var(--nc-line);border-radius:10px;padding:8px 14px 2px}
/* боковая панель */
.nc-brand{display:flex;align-items:center;gap:10px;margin-bottom:4px}
.nc-logo{width:38px;height:38px;border-radius:10px;background:#16325c;display:grid;place-items:center}
.nc-brand .t{font-weight:800;font-size:20px;color:var(--nc-ink);line-height:1}
.nc-brand .s{font-size:12px;color:var(--nc-muted)}
.nc-status{display:flex;align-items:center;gap:8px;font-size:13.5px;margin:4px 0;color:var(--nc-ink)}
.nc-dot{width:9px;height:9px;border-radius:50%;display:inline-block}
.nc-note{font-size:12.5px;color:var(--nc-muted);background:#fff;border:1px solid var(--nc-line);
  border-radius:10px;padding:10px 12px;line-height:1.45}
</style>
"""

LOGO = ('<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#f2a516" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round"><path d="M3 21h18"/><path d="M5 21V8l7-5 7 5v13"/>'
        '<path d="M9 21v-6h6v6"/><path d="M9 11h.01M15 11h.01"/></svg>')


def hero(n_norms: int, n_docs: int, n_rules, n_checks: int | None, lang: str = "ru") -> str:
    t = lambda x: i18n.t(x, lang)  # noqa: E731
    checks = (f'<div class="nc-stat"><div class="v">{n_checks}</div><div class="l">{t("проверок проведено")}</div></div>'
              if n_checks is not None else
              f'<div class="nc-stat"><div class="v">DOCX</div><div class="l">{t("готовый отчёт")}</div></div>')
    return f"""
<div class="nc-hero"><div class="nc-hero-grid">
 <div class="nc-hero-main">
  <span class="nc-tag">{t("ИИ-ассистент · нормы Республики Казахстан")}</span>
  <h1>{t("Проверьте проект по строительным нормам за минуту")}</h1>
  <p>{t("HERO_TEXT")}</p>
  <div class="nc-steps">
   <span class="nc-step"><b>1</b>{t("Загрузите записку")}</span>
   <span class="nc-step"><b>2</b>{t("Проверьте проект")}</span>
   <span class="nc-step"><b>3</b>{t("Исправьте и скачайте отчёт")}</span>
  </div>
 </div>
 <div class="nc-stats">
  <div class="nc-stat"><div class="v">{n_norms}</div><div class="l">{t("пунктов норм РК")}</div></div>
  <div class="nc-stat"><div class="v">{n_rules}</div><div class="l">{t("автоматических проверок")}</div></div>
  <div class="nc-stat"><div class="v">{n_docs}</div><div class="l">{t("нормативных документов")}</div></div>
  {checks}
 </div>
</div></div>"""


def brand(lang: str = "ru") -> str:
    return (f'<div class="nc-brand"><div class="nc-logo">{LOGO}</div><div><div class="t">NormaCheck KZ</div>'
            f'<div class="s">{i18n.t("проверка проектов по нормам РК", lang)}</div></div></div>')


def status_line(ok: bool, text: str) -> str:
    color = "#2e9e6a" if ok else "#e0a526"
    return f'<div class="nc-status"><span class="nc-dot" style="background:{color}"></span>{text}</div>'


STATUS_LABEL = {"violation": "Нарушение", "warning": "Уточнить", "ok": "Соответствует"}


def card_head(status: str, title: str, lang: str = "ru") -> str:
    return (f'<div class="nc-card-head"><span class="nc-chip {status}">{i18n.t(STATUS_LABEL[status], lang)}</span>'
            f'<span class="nc-card-title">{_esc(title)}</span></div>')


def card_facts(actual: str, required: str, refs: str, lang: str = "ru") -> str:
    t = lambda x: i18n.t(x, lang)  # noqa: E731
    return ('<div class="nc-facts">'
            f'<div class="nc-fact"><div class="l">{t("В проекте")}</div><div class="v">{_esc(actual)}</div></div>'
            f'<div class="nc-fact"><div class="l">{t("Требует норма")}</div><div class="v">{_esc(required)}</div></div>'
            f'<div class="nc-fact"><div class="l">{t("Основание")}</div><div class="v" style="font-size:13.5px">{_esc(refs)}</div></div>'
            '</div>')


def fix_box(text: str, lang: str = "ru") -> str:
    return f'<div class="nc-fix"><b>{i18n.t("Как исправить", lang)}:</b> {_esc(text)}</div>'


def _esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def feature(icon: str, title: str, text: str) -> str:
    return (f'<div class="nc-feat-ic">{icon}</div><div class="nc-feat-t">{_esc(title)}</div>'
            f'<div class="nc-feat-d">{_esc(text)}</div>')


def why(icon: str, title: str, text: str) -> str:
    return (f'<div class="nc-why"><div style="font-size:22px">{icon}</div><div class="t">{_esc(title)}</div>'
            f'<div class="d">{_esc(text)}</div></div>')
