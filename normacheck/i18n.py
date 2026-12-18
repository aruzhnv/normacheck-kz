"""Перевод интерфейса: русский (исходный), казахский, английский.

Ключ — русская строка, как она написана в коде: так код остаётся читаемым,
а если перевода нет, показывается русский текст. Подстановки — через {имя}.
Тексты самих норм не переводятся: в базе они хранятся на языке публикации.
"""
from __future__ import annotations

import re

LANGS = {"kk": "ҚАЗ", "ru": "РУС", "en": "ENG"}
DEFAULT = "ru"

# русский → (казахский, английский)
T: dict[str, tuple[str, str]] = {
    # --- меню и разделы
    "Главная": ("Басты бет", "Home"),
    "Разбор записки": ("Жазба", "Upload note"),
    "Проверка": ("Тексеру", "Check"),
    "Вопросы по нормам": ("Сұрақтар", "Q&A"),
    "Отчёт": ("Есеп", "Report"),
    "История": ("Тарих", "History"),
    "База норм": ("Нормалар", "Codes"),
    "Язык": ("Тіл", "Language"),
    "Записка": ("Жазба", "Note"),
    "Вопросы": ("Сұрақтар", "Q&A"),
    "Нормы": ("Нормалар", "Codes"),
    # --- боковая панель
    "проверка проектов по нормам РК": ("ҚР нормалары бойынша жобаларды тексеру", "design checks against Kazakhstan codes"),
    "Модель ИИ: {m}": ("ЖИ моделі: {m}", "AI model: {m}"),
    "Модель ИИ не подключена (офлайн-режим)": ("ЖИ моделі қосылмаған (офлайн режим)", "AI model not connected (offline mode)"),
    "База данных недоступна": ("Дерекқор қолжетімсіз", "Database unavailable"),
    "Причина: {e}": ("Себебі: {e}", "Reason: {e}"),
    "Норм в базе: {n} (сверено {v})": ("Базадағы нормалар: {n} (тексерілген {v})", "Norms in database: {n} ({v} verified)"),
    "База данных: {k} · проверок: {n}": ("Дерекқор: {k} · тексерулер: {n}", "Database: {k} · checks: {n}"),
    "Сменить ключ": ("Кілтті ауыстыру", "Change key"),
    "🔑 Подключить свой ключ ИИ": ("🔑 Өз ЖИ кілтіңізді қосу", "🔑 Use your own AI key"),
    "API-ключ (Gemini / Groq / OpenAI)": ("API кілті (Gemini / Groq / OpenAI)", "API key (Gemini / Groq / OpenAI)"),
    "Ключ хранится до закрытия вкладки. Без ключа работают поиск, проверка и отчёт.": (
        "Кілт бет жабылғанға дейін сақталады. Кілтсіз іздеу, тексеру және есеп жұмыс істейді.",
        "The key is kept until you close the tab. Search, checks and reports work without a key."),
    "DISCLAIMER": (
        "⚠️ Оқу-анықтамалық құрал. Мемлекеттік сараптаманы алмастырмайды: нәтижелерді маманға (БЖИ/БСЖ) "
        "тексертіп, нормалардың өзекті редакциясымен "
        '<a href="https://egfntd.kz">egfntd.kz</a> және <a href="https://adilet.zan.kz">adilet.zan.kz</a> '
        "сайттарында салыстыру қажет.",
        "⚠️ An educational reference tool. It does not replace the official expert review: results must be "
        "checked by a qualified specialist and compared with the current edition of the codes at "
        '<a href="https://egfntd.kz">egfntd.kz</a> and <a href="https://adilet.zan.kz">adilet.zan.kz</a>.'),
    # --- главная
    "ИИ-ассистент · нормы Республики Казахстан": ("ЖИ-көмекші · Қазақстан Республикасының нормалары",
                                                   "AI assistant · building codes of Kazakhstan"),
    "Проверьте проект по строительным нормам за минуту": ("Жобаны құрылыс нормалары бойынша бір минутта тексеріңіз",
                                                          "Check your design against building codes in a minute"),
    "HERO_TEXT": ("Түсіндірме жазбаны жүктеңіз — ЖИ ғимарат параметрлерін тауып, оларды ҚР ҚЕ мен техрегламенттермен "
                  "салыстырады және әр ескертуді норма тармағына сілтемемен көрсетеді.",
                  "Upload the explanatory note — AI finds the building parameters, checks them against Kazakhstan "
                  "codes and technical regulations and shows every issue with a reference to the exact clause."),
    "Загрузите записку": ("Жазбаны жүктеңіз", "Upload the note"),
    "Проверьте проект": ("Жобаны тексеріңіз", "Check the design"),
    "Исправьте и скачайте отчёт": ("Түзетіп, есепті жүктеп алыңыз", "Fix it and download the report"),
    "пунктов норм РК": ("ҚР норма тармағы", "clauses of KZ codes"),
    "автоматических проверок": ("автоматты тексеру", "automatic checks"),
    "нормативных документов": ("нормативтік құжат", "normative documents"),
    "проверок проведено": ("тексеру жүргізілді", "checks performed"),
    "готовый отчёт": ("дайын есеп", "ready report"),
    "Начать проверку →": ("Тексеруді бастау →", "Start a check →"),
    "Попробовать на примере": ("Мысалмен көру", "Try with an example"),
    "Что умеет NormaCheck KZ": ("NormaCheck KZ не істей алады", "What NormaCheck KZ does"),
    "Открыть раздел →": ("Бөлімді ашу →", "Open →"),
    "Почему не обычный чат-бот": ("Неге қарапайым чат-бот емес", "Why not just a chatbot"),
    "F_DOC": ("Түсіндірме жазбаны немесе сызбаның фотосын жүктеңіз — ЖИ қабат санын, дәліз енін, еңістерді, "
              "бөлмелер ауданын өзі табады.",
              "Upload the explanatory note or a photo of the drawing — AI finds the number of floors, corridor "
              "widths, slopes and room areas."),
    "F_CHECK": ("Параметрлер ҚР нормаларымен салыстырылады. Сәйкестік индексі мен ғимарат сызбасы мәселенің "
                "қай жерде екенін көрсетеді.",
                "Parameters are checked against Kazakhstan codes. The compliance index and building diagram "
                "show exactly where the problems are."),
    "F_QA": ("Өз сөзіңізбен сұраңыз — көмекші тек ҚР нормалары базасы бойынша жауап беріп, тармақты көрсетеді.",
             "Ask in your own words — the assistant answers only from the Kazakhstan codes database and cites the clause."),
    "F_REPORT": ("Ескертулер кестесі, нормативтік негіздемелер мен ұсыныстары бар дайын DOCX.",
                 "A ready DOCX with the issues table, code references and recommendations."),
    "F_HIST": ("Әр тексеру сақталады: нұсқадан нұсқаға бұзушылықтар қалай азайғаны көрінеді.",
               "Every check is saved: you can see how the number of violations drops from version to version."),
    "F_KB": ("ҚР ҚЕ, өрт қауіпсіздігі техрегламенті және санитариялық қағидалар тармақтары, тексерілу мәртебесімен.",
             "Clauses of KZ building codes, fire safety regulations and sanitary rules with verification status."),
    "Проверка проекта": ("Жобаны тексеру", "Design check"),
    "Вопрос по нормам": ("Нормалар бойынша сұрақ", "Ask about norms"),
    "История и прогресс": ("Тарих және прогресс", "History and progress"),
    "Только нормы РК": ("Тек ҚР нормалары", "Kazakhstan codes only"),
    "W_KZ": ("Ресей ҚЕ-ін араластырмайды және тармақтарды ойдан шығармайды: базада расталмаған сілтемелер алынып тасталады.",
             "Does not mix in Russian codes or invent clauses: references not confirmed in the database are filtered out."),
    "Числа считает код": ("Сандарды код есептейді", "Numbers are checked by code"),
    "W_CODE": ("ЖИ мәтінді оқып, түсіндіреді, ал нормалармен салыстыруды Python ережелері жасайды — арифметикалық қатесіз.",
               "AI reads and explains, while comparison with the codes is done by Python rules — no arithmetic mistakes."),
    "Помогает исправить": ("Түзетуге көмектеседі", "Helps you fix it"),
    "W_FIX": ("Әр бұзушылық үшін — қалай түзету керек, ал тексерулер тарихы жобаның прогресін көрсетеді.",
              "Every violation comes with a fix, and the check history shows the project's progress."),
    # --- разбор записки
    "Разбор пояснительной записки": ("Түсіндірме жазбаны талдау", "Reading the explanatory note"),
    "DOC_INTRO": ("Түсіндірме жазбаны (PDF, DOCX, TXT) жүктеңіз немесе мәтінді қойыңыз. ЖИ ғимарат параметрлерін "
                  "тауып, тексеру формасын толтырады.",
                  "Upload the explanatory note (PDF, DOCX, TXT) or paste the text. AI will find the building "
                  "parameters and fill in the check form."),
    "Файл записки": ("Жазба файлы", "Note file"),
    "FILE_NOTE": ("Файл серверде сақталмайды. Мәтін тілдік модельге жіберіледі — аты-жөні бар титул бетін алып тастаңыз.",
                  "The file is not stored on the server. The text is sent to the language model — remove the title "
                  "page with your name if you prefer."),
    "Подставить учебный пример": ("Оқу мысалын қою", "Load a sample note"),
    "Не удалось прочитать файл: {e}": ("Файлды оқу мүмкін болмады: {e}", "Could not read the file: {e}"),
    "Текст записки": ("Жазба мәтіні", "Note text"),
    "Например: «Ширина внеквартирного коридора — 1,3 м, уклон пандуса — 10 %…»": (
        "Мысалы: «Пәтераралық дәліздің ені — 1,3 м, пандус еңісі — 10 %…»",
        "For example: “Common corridor width 1.3 m, ramp slope 10 %…”"),
    "🔍 Извлечь параметры": ("🔍 Параметрлерді алу", "🔍 Extract parameters"),
    "Читаю записку…": ("Жазбаны оқып жатырмын…", "Reading the note…"),
    "Найдено показателей: {n}.": ("Табылған көрсеткіштер: {n}.", "Parameters found: {n}."),
    "Перейти к проверке проекта →": ("Жобаны тексеруге өту →", "Go to the design check →"),
    "Что извлечено": ("Не табылды", "What was extracted"),
    "💡 Что ещё стоит проверить (ИИ)": ("💡 Тағы нені тексерген жөн (ЖИ)", "💡 What else to check (AI)"),
    "Сопоставляю описание с базой норм…": ("Сипаттаманы нормалар базасымен салыстырып жатырмын…",
                                           "Matching the description with the norms database…"),
    "Источники: {n} пункт(ов) норм": ("Дереккөздер: {n} норма тармағы", "Sources: {n} clause(s)"),
    "✅ сверено": ("✅ тексерілген", "✅ verified"),
    "⚠️ требует сверки": ("⚠️ тексеру қажет", "⚠️ needs verification"),
    "документ": ("құжат", "document"),
    "📐 Чертёж: ИИ прочитает размеры с картинки": ("📐 Сызба: ЖИ суреттен өлшемдерді оқиды", "📐 Drawing: AI reads the dimensions from an image"),
    "DRAW_INTRO": ("Еден жоспарының фотосын, сканын немесе PDF-ін жүктеңіз — ЖИ экспликацияны, дәліз, марш, есік және пандус "
                   "өлшемдерін оқып, оларды бірден тексеруге жібереді.",
                   "Upload a photo, scan or PDF of a floor plan — AI reads the room schedule and the corridor, stair, "
                   "door and ramp dimensions and sends them straight to the check."),
    "📄 Пояснительная записка": ("📄 Түсіндірме жазба", "📄 Explanatory note"),
    "📐 Чертёж (фото / PDF)": ("📐 Сызба (фото / PDF)", "📐 Drawing (photo / PDF)"),
    "Фото, скан или PDF чертежа": ("Сызбаның фотосы, сканы немесе PDF", "Photo, scan or PDF of the drawing"),
    "Файл примера чертежа не найден в data/examples.": ("Сызба мысалының файлы data/examples ішінде табылмады.",
                                                         "Sample drawing file not found in data/examples."),
    "Загрузить пример чертежа": ("Сызба мысалын жүктеу", "Load a sample drawing"),
    "Для чтения чертежей нужна модель ИИ с поддержкой изображений (например, Gemini).": (
        "Сызбаларды оқу үшін суретті қолдайтын ЖИ моделі қажет (мысалы, Gemini).",
        "Reading drawings requires an AI model that supports images (e.g. Gemini)."),
    "🤖 Распознать чертёж": ("🤖 Сызбаны тану", "🤖 Read the drawing"),
    "ИИ рассматривает чертёж…": ("ЖИ сызбаны қарап жатыр…", "AI is studying the drawing…"),
    "Не получилось распознать чертёж: {e}": ("Сызбаны тану мүмкін болмады: {e}", "Could not read the drawing: {e}"),
    "С чертежа прочитано показателей: {n}. Добавлено в проект: {a}.": (
        "Сызбадан оқылған көрсеткіштер: {n}. Жобаға қосылды: {a}.",
        "Parameters read from the drawing: {n}. Added to the design: {a}."),
    "Что ИИ увидел на чертеже": ("ЖИ сызбада не көрді", "What AI saw on the drawing"),
    # --- проверка: форма
    "Проверка параметров проекта": ("Жоба параметрлерін тексеру", "Checking design parameters"),
    "Заполняйте только то, что есть в проекте: пустые поля не проверяются.": (
        "Жобада барын ғана толтырыңыз: бос өрістер тексерілмейді.",
        "Fill in only what is in your design: empty fields are not checked."),
    "не указано": ("көрсетілмеген", "not specified"),
    "да": ("иә", "yes"),
    "нет": ("жоқ", "no"),
    "Общие данные": ("Жалпы деректер", "General data"),
    "Название объекта": ("Объект атауы", "Project name"),
    "Тип здания": ("Ғимарат түрі", "Building type"),
    "жилой многоквартирный": ("көппәтерлі тұрғын үй", "residential apartment building"),
    "общественный": ("қоғамдық", "public building"),
    "Этажей": ("Қабат саны", "Floors"),
    "Климатический подрайон": ("Климаттық кіші аудан", "Climate subregion"),
    "Высота здания, м": ("Ғимарат биіктігі, м", "Building height, m"),
    "Отметка пола верхнего этажа, м": ("Жоғарғы қабат еденінің белгісі, м", "Top floor level, m"),
    "Высота жилых комнат, м": ("Тұрғын бөлмелер биіктігі, м", "Living room height, m"),
    "Высота внутрикв. коридоров, м": ("Пәтерішілік дәліздер биіктігі, м", "In-apartment hall height, m"),
    "Помещения квартир (экспликация)": ("Пәтер бөлмелері (экспликация)", "Apartment rooms (schedule)"),
    "Квартира": ("Пәтер", "Apartment"),
    "Комнат в квартире": ("Пәтердегі бөлме саны", "Rooms in apartment"),
    "Помещение": ("Бөлме", "Room"),
    "Тип": ("Түрі", "Type"),
    "Площадь, м²": ("Ауданы, м²", "Area, m²"),
    "Человек": ("Адам саны", "Persons"),
    "Коридоры, лестницы, эвакуация": ("Дәліздер, баспалдақтар, эвакуация", "Corridors, stairs, evacuation"),
    "Ширина внекв. коридора, м": ("Пәтераралық дәліз ені, м", "Common corridor width, m"),
    "Длина коридора, м": ("Дәліз ұзындығы, м", "Corridor length, m"),
    "Тип дома": ("Үй түрі", "House type"),
    "секционный": ("секциялық", "sectional"),
    "коридорный": ("дәліздік", "corridor-type"),
    "Лестничных клеток в секции": ("Секциядағы баспалдақ торлары", "Stairwells per section"),
    "Ширина марша, м": ("Марш ені, м", "Flight width, m"),
    "Уклон марша 1 : x": ("Марш еңісі 1 : x", "Flight slope 1 : x"),
    "Например, 1:2 → введите 2": ("Мысалы, 1:2 → 2 енгізіңіз", "E.g. 1:2 → enter 2"),
    "Зазор между маршами, мм": ("Марштар арасындағы саңылау, мм", "Gap between flights, mm"),
    "Человек на один выход": ("Бір шығу жолына адам саны", "People per exit"),
    "Ширина эвак. выхода, м": ("Эвакуациялық шығу ені, м", "Exit width, m"),
    "Высота эвак. выхода, м": ("Эвакуациялық шығу биіктігі, м", "Exit height, m"),
    "Площадь квартир на этаже, м²": ("Қабаттағы пәтерлер ауданы, м²", "Apartment area per floor, m²"),
    "Аварийные выходы из квартир": ("Пәтерлерден авариялық шығу", "Emergency exits from apartments"),
    "Глухой простенок балкона, м": ("Балконның тұтас қабырға аралығы, м", "Solid balcony wall section, m"),
    "Лифт": ("Лифт", "Lift"),
    "Больший размер кабины лифта, мм": ("Лифт кабинасының үлкен өлшемі, мм", "Larger lift car dimension, mm"),
    "Уклон кровли, %": ("Шатыр еңісі, %", "Roof slope, %"),
    "Ограждение кровли": ("Шатыр қоршауы", "Roof railing"),
    "Доступность для МГН": ("ЖШТ үшін қолжетімділік", "Accessibility"),
    "Уклон пандуса, %": ("Пандус еңісі, %", "Ramp slope, %"),
    "Высота подъёма пандуса, м": ("Пандустың көтерілу биіктігі, м", "Ramp rise, m"),
    "Ширина пандуса, м": ("Пандус ені, м", "Ramp width, m"),
    "Длина марша пандуса, м": ("Пандус маршының ұзындығы, м", "Ramp run length, m"),
    "Ширина входной двери, м": ("Кіреберіс есігінің ені, м", "Entrance door width, m"),
    "Высота порога, м": ("Табалдырық биіктігі, м", "Threshold height, m"),
    "Ширина коридора для МГН, м": ("ЖШТ үшін дәліз ені, м", "Accessible corridor width, m"),
    "От мест МГН до входа, м": ("ЖШТ орындарынан кіреберіске дейін, м", "Accessible parking to entrance, m"),
    "Машино-мест всего": ("Барлық автокөлік орны", "Parking spaces total"),
    "Из них для МГН": ("Оның ішінде ЖШТ үшін", "Of which accessible"),
    "Инсоляция": ("Инсоляция", "Insolation (sunlight)"),
    "Инсоляция квартир, ч": ("Пәтерлер инсоляциясы, сағ", "Apartment insolation, h"),
    "Инсоляция прерывистая": ("Үзілісті инсоляция", "Interrupted insolation"),
    "Инсоляция детской площадки, ч": ("Балалар алаңының инсоляциясы, сағ", "Playground insolation, h"),
    "✅ Проверить проект": ("✅ Жобаны тексеру", "✅ Check the design"),
    "ИИ готовит заключение…": ("ЖИ қорытынды дайындап жатыр…", "AI is writing the conclusion…"),
    "Проверка выполнена, но не сохранилась в базе: {e}": ("Тексеру орындалды, бірақ базаға сақталмады: {e}",
                                                          "Check completed but not saved to the database: {e}"),
    "Нет данных для проверки: заполните хотя бы один показатель.": (
        "Тексеру үшін дерек жоқ: кемінде бір көрсеткішті толтырыңыз.",
        "Nothing to check: fill in at least one parameter."),
    # --- проверка: результат
    "Индекс соответствия нормам": ("Нормаларға сәйкестік индексі", "Code compliance index"),
    "Проверено пунктов": ("Тексерілген тармақтар", "Items checked"),
    "🔴 Нарушений": ("🔴 Бұзушылықтар", "🔴 Violations"),
    "🟡 Уточнить": ("🟡 Нақтылау", "🟡 To clarify"),
    "🟢 Соответствует": ("🟢 Сәйкес", "🟢 Compliant"),
    "Индекс = доля пунктов без нарушений; «уточнить» считается за половину.": (
        "Индекс = бұзушылықсыз тармақтар үлесі; «нақтылау» жартысы болып есептеледі.",
        "Index = share of items without violations; “to clarify” counts as half."),
    "Где проблемы в здании": ("Ғимараттағы мәселелер қай жерде", "Where the problems are"),
    "Выберите зону, чтобы увидеть её замечания": ("Ескертулерді көру үшін аймақты таңдаңыз",
                                                  "Pick a zone to see its issues"),
    "проверено {n}, нарушений {v}": ("тексерілді {n}, бұзушылық {v}", "{n} checked, {v} violations"),
    "факт": ("факт", "actual"),
    "норма": ("норма", "required"),
    "Как исправить": ("Қалай түзету керек", "How to fix"),
    "PREV_CMP": ("📈 Осы жобаның алдыңғы тексеруімен салыстырғанда: бұзушылықтар **{old}** болды, **{new}** болды. "
                 "Түзетілді: {fixed}, жаңа: {added}. Толығырақ — «Тарих» бөлімінде.",
                 "📈 Compared with the previous check of this project: violations were **{old}**, now **{new}**. "
                 "Fixed: {fixed}, new: {added}. Details are in the “History” section."),
    "SAVED_NOTE": ("💾 Тексеру сақталды. Жобаны түзетіп, қайта тексеріңіз — «Тарих» бөлімінде динамика пайда болады.",
                   "💾 Check saved. Fix the design and check again — progress will appear in the “History” section."),
    "Текст нормы": ("Норма мәтіні", "Clause text"),
    "NORM_LANG_NOTE": ("Норма мәтіні ресми жарияланым тілінде (орыс тілінде) берілген.",
                       "Clause text is given in the language of the official publication (Russian)."),
    " — ⚠️ требует сверки с актуальной редакцией": (" — ⚠️ өзекті редакциямен салыстыру қажет",
                                                    " — ⚠️ check against the current edition"),
    "🚨 Что нужно исправить · {n}": ("🚨 Нені түзету керек · {n}", "🚨 What to fix · {n}"),
    "Остальные пункты проверки · {n}": ("Қалған тексеру тармақтары · {n}", "Other checked items · {n}"),
    "Заключение ИИ-ассистента": ("ЖИ-көмекшінің қорытындысы", "AI assistant's conclusion"),
    "Отчёт готов.": ("Есеп дайын.", "The report is ready."),
    "Скачать отчёт →": ("Есепті жүктеп алу →", "Download the report →"),
    "В проекте": ("Жобада", "In the design"),
    "Требует норма": ("Норма талабы", "Code requires"),
    "Основание": ("Негіздеме", "Reference"),
    "Нарушение": ("Бұзушылық", "Violation"),
    "Уточнить": ("Нақтылау", "To clarify"),
    "Соответствует": ("Сәйкес", "Compliant"),
    "Не проверялось": ("Тексерілмеді", "Not checked"),
    "Высокое соответствие нормам": ("Нормаларға жоғары сәйкестік", "High compliance"),
    "Есть что исправить": ("Түзететін нәрсе бар", "Some issues to fix"),
    "Много нарушений": ("Бұзушылықтар көп", "Many violations"),
    "🎛 Режим «Что если»": ("🎛 «Егер де» режимі", "🎛 What-if mode"),
    "WHATIF_INTRO": ("Жүгіртпелерді жылжытыңыз — индекс пен ғимарат сызбасы бірден қайта есептеледі. Нормаға жету үшін "
                     "нені қаншалықты өзгерту керегін көресіз, содан кейін өзгерістерді жаңа нұсқа ретінде сақтай аласыз.",
                     "Move the sliders — the index and building diagram update instantly. See how much you need to "
                     "change to meet the codes, then save the changes as a new version."),
    "🎉 Все нарушения устранены!": ("🎉 Барлық бұзушылықтар жойылды!", "🎉 All violations fixed!"),
    "Будет исправлено: {n}": ("Түзетіледі: {n}", "Will be fixed: {n}"),
    "Применить и сохранить как новую версию": ("Қолдану және жаңа нұсқа ретінде сақтау", "Apply and save as a new version"),
    "Двигайте ползунки слева — индекс и схема здания пересчитаются сразу.": (
        "Сол жақтағы жүгіртпелерді жылжытыңыз — индекс пен ғимарат сызбасы бірден қайта есептеледі.",
        "Move the sliders on the left — the index and building diagram update instantly."),
    # --- вход и кабинет
    "Показаны только ваши проекты ({u}).": ("Тек сіздің жобаларыңыз көрсетілген ({u}).", "Showing only your projects ({u})."),
    "Вы не вошли: показаны гостевые проверки, их видят все гости. Войдите, чтобы вести свои проекты.": (
        "Сіз кірмедіңіз: қонақ тексерулері көрсетілген, оларды барлық қонақтар көреді. Өз жобаларыңызды жүргізу үшін кіріңіз.",
        "You are not signed in: guest checks are shown and all guests can see them. Sign in to keep your own projects."),
    "Войти или зарегистрироваться →": ("Кіру немесе тіркелу →", "Sign in or register →"),
    "👤 Гость — вход необязателен": ("👤 Қонақ — кіру міндетті емес", "👤 Guest — sign-in is optional"),
    "Вход недоступен: база данных не подключена.": ("Кіру қолжетімсіз: дерекқор қосылмаған.", "Sign-in unavailable: database not connected."),
    "Личный кабинет": ("Жеке кабинет", "My account"),
    "Логин: {u}": ("Логин: {u}", "Username: {u}"),
    "Мои проекты": ("Менің жобаларым", "My projects"),
    "Мои проверки": ("Менің тексерулерім", "My checks"),
    "Все проверки, которые вы делаете после входа, сохраняются в ваш кабинет. Другие пользователи их не видят.": (
        "Кіргеннен кейінгі барлық тексерулер сіздің кабинетіңізге сақталады. Басқа пайдаланушылар оларды көрмейді.",
        "Every check you run after signing in is saved to your account. Other users cannot see them."),
    "Открыть мою историю →": ("Менің тарихымды ашу →", "Open my history →"),
    "Выйти": ("Шығу", "Sign out"),
    "Вход и регистрация": ("Кіру және тіркелу", "Sign in and register"),
    "Вход необязателен: проверять проекты можно и без него. С аккаунтом у вас будет своя история проектов, которую не видят другие.": (
        "Кіру міндетті емес: жобаларды онсыз да тексеруге болады. Аккаунтпен сізде басқалар көрмейтін өз жобалар тарихыңыз болады.",
        "Sign-in is optional: you can check designs without it. With an account you get your own project history that others cannot see."),
    "Вход": ("Кіру", "Sign in"),
    "Регистрация": ("Тіркелу", "Register"),
    "Логин": ("Логин", "Username"),
    "Пароль": ("Құпиясөз", "Password"),
    "Войти": ("Кіру", "Sign in"),
    "Неверный логин или пароль.": ("Логин немесе құпиясөз қате.", "Wrong username or password."),
    "Демо-аккаунт для проверки: логин {u}, пароль {p}": ("Тексеруге арналған демо-аккаунт: логин {u}, құпиясөз {p}",
                                                         "Demo account for reviewers: username {u}, password {p}"),
    "Имя (как к вам обращаться)": ("Аты (сізге қалай жүгінеміз)", "Name (how to address you)"),
    "3–32 символа: латинские буквы, цифры, точка, дефис, подчёркивание": (
        "3–32 таңба: латын әріптері, сандар, нүкте, сызықша, астын сызу", "3–32 characters: Latin letters, digits, dot, hyphen, underscore"),
    "Не короче 6 символов": ("Кемінде 6 таңба", "At least 6 characters"),
    "Повторите пароль": ("Құпиясөзді қайталаңыз", "Repeat the password"),
    "Зарегистрироваться": ("Тіркелу", "Create account"),
    "Пароли не совпадают.": ("Құпиясөздер сәйкес емес.", "Passwords do not match."),
    "Логин: 3–32 символа, латинские буквы, цифры, точка, дефис, подчёркивание.": (
        "Логин: 3–32 таңба, латын әріптері, сандар, нүкте, сызықша, астын сызу.",
        "Username: 3–32 characters, Latin letters, digits, dot, hyphen, underscore."),
    "Пароль должен быть не короче 6 символов.": ("Құпиясөз кемінде 6 таңбадан тұруы керек.", "The password must be at least 6 characters."),
    "Такой логин уже занят.": ("Бұл логин бос емес.", "This username is already taken."),
    "Пароль хранится только в виде хеша (PBKDF2-SHA256), в открытом виде его не видит никто.": (
        "Құпиясөз тек хеш түрінде (PBKDF2-SHA256) сақталады, оны ашық түрде ешкім көрмейді.",
        "The password is stored only as a hash (PBKDF2-SHA256); nobody sees it in plain text."),
    # --- вопросы
    "Ассистент отвечает только по своей базе норм РК и показывает пункты, на которые опирается.": (
        "Көмекші тек өзінің ҚР нормалары базасы бойынша жауап беріп, сүйенген тармақтарды көрсетеді.",
        "The assistant answers only from its Kazakhstan codes database and shows the clauses it relies on."),
    "Какой уклон пандуса допускается?": ("Пандустың қандай еңісіне рұқсат етіледі?", "What ramp slope is allowed?"),
    "Минимальная площадь кухни в однокомнатной квартире?": ("Бір бөлмелі пәтердегі ас үйдің ең аз ауданы қандай?",
                                                            "Minimum kitchen area in a one-room apartment?"),
    "Когда из квартиры нужен аварийный выход?": ("Пәтерден авариялық шығу қашан қажет?",
                                                 "When does an apartment need an emergency exit?"),
    "Сколько парковочных мест нужно для инвалидов?": ("Мүгедектерге қанша тұрақ орны қажет?",
                                                      "How many accessible parking spaces are needed?"),
    "Спасибо за оценку": ("Бағаңызға рақмет", "Thanks for the feedback"),
    "Записали, разберёмся": ("Жазып алдық, қарастырамыз", "Noted, we'll look into it"),
    "Например: какой должна быть ширина коридора в жилом доме?": ("Мысалы: тұрғын үйдегі дәліздің ені қандай болуы керек?",
                                                                  "E.g. how wide must a corridor be in a residential building?"),
    "Ищу в нормах…": ("Нормалардан іздеп жатырмын…", "Searching the codes…"),
    # --- отчёт
    "Отчёт с замечаниями": ("Ескертулері бар есеп", "Report with issues"),
    "Сначала выполните проверку в разделе «Проверка».": ("Алдымен «Тексеру» бөлімінде тексеру жүргізіңіз.",
                                                         "First run a check in the “Check” section."),
    "⬇️ Скачать отчёт (DOCX)": ("⬇️ Есепті жүктеу (DOCX)", "⬇️ Download report (DOCX)"),
    "⬇️ Скачать отчёт (Markdown)": ("⬇️ Есепті жүктеу (Markdown)", "⬇️ Download report (Markdown)"),
    "REPORT_LANG_NOTE": ("Есеп құжаты орыс тілінде жасалады (нормалардың ресми тілі).",
                         "The report document is generated in Russian (the official language of the codes)."),
    # --- история
    "История проверок": ("Тексерулер тарихы", "Check history"),
    "NO_DB_HIST": ("Дерекқор қосылмаған — тексерулер тарихы қолжетімсіз.", "Database not connected — history is unavailable."),
    "Мой проект: было → стало": ("Менің жобам: бұрын → қазір", "My project: before → after"),
    "HIST_INTRO": ("Әр тексеру дерекқорда сақталады. Жобаны түзетіп, сол объект атауымен қайта тексеріңіз — "
                   "мұнда бұзушылықтар қалай азайғаны көрінеді.",
                   "Every check is saved in the database. Fix the design and check again under the same project "
                   "name — you'll see the number of violations go down here."),
    "Пока нет сохранённых проверок. Выполните проверку в разделе «Проверка».": (
        "Әзірге сақталған тексерулер жоқ. «Тексеру» бөлімінде тексеру жүргізіңіз.",
        "No saved checks yet. Run a check in the “Check” section."),
    "Проект": ("Жоба", "Project"),
    "{name} · проверок: {n}": ("{name} · тексерулер: {n}", "{name} · checks: {n}"),
    "Проверок": ("Тексерулер", "Checks"),
    "Нарушений сейчас": ("Қазіргі бұзушылықтар", "Violations now"),
    "Индекс соответствия": ("Сәйкестік индексі", "Compliance index"),
    "п.п.": ("т.", "pts"),
    "Первая проверка": ("Алғашқы тексеру", "First check"),
    "Версия": ("Нұсқа", "Version"),
    "Статус": ("Мәртебе", "Status"),
    "Пунктов": ("Тармақ", "Items"),
    "Нарушения": ("Бұзушылықтар", "Violations"),
    "Версия проекта": ("Жоба нұсқасы", "Design version"),
    "Пунктов проверки": ("Тексеру тармақтары", "Checked items"),
    "Что изменилось с первой версии": ("Алғашқы нұсқадан бері не өзгерді", "What changed since the first version"),
    "✅ Исправлено: {n}": ("✅ Түзетілді: {n}", "✅ Fixed: {n}"),
    "🔴 Осталось: {n}": ("🔴 Қалды: {n}", "🔴 Remaining: {n}"),
    "⚠️ Появилось новых: {n}": ("⚠️ Жаңадан пайда болды: {n}", "⚠️ New: {n}"),
    "сейчас": ("қазір", "now"),
    "нужно": ("қажет", "required"),
    "Все проверки проекта": ("Жобаның барлық тексерулері", "All checks of the project"),
    "Дата": ("Күні", "Date"),
    "Нарушений": ("Бұзушылықтар", "Violations"),
    "Индекс, %": ("Индекс, %", "Index, %"),
    "№ в базе": ("Базадағы №", "DB id"),
    "Открыть версию": ("Нұсқаны ашу", "Open version"),
    "Открыть": ("Ашу", "Open"),
    "Версия {v} загружена — см. разделы «Проверка» и «Отчёт».": (
        "{v} нұсқасы жүктелді — «Тексеру» және «Есеп» бөлімдерін қараңыз.",
        "Version {v} loaded — see the “Check” and “Report” sections."),
    "Статистика сервиса": ("Сервис статистикасы", "Service statistics"),
    "Проверок всего": ("Барлық тексерулер", "Total checks"),
    "Проектов": ("Жобалар", "Projects"),
    "Вопросов по нормам": ("Нормалар бойынша сұрақтар", "Questions asked"),
    "Полезных ответов 👍": ("Пайдалы жауаптар 👍", "Helpful answers 👍"),
    "Самые частые нарушения в проектах студентов": ("Студенттер жобаларындағы ең жиі бұзушылықтар",
                                                     "Most common violations in student designs"),
    "Раз": ("Рет", "Times"),
    "Сколько раз встретилось": ("Қанша рет кездесті", "Times found"),
    "TOP_NOTE": ("Бұл деректер студенттер қай нормаларды жиі бұзатынын көрсетеді — жобалау кезінде соларға назар аударыңыз.",
                 "This shows which code requirements students break most often — worth watching when designing."),
    # --- база норм
    "База знаний": ("Білім базасы", "Knowledge base"),
    "KB_INTRO": ("Көмекші жұмыс істейтін норма тармақтары. Мәртебе мәтіннің ресми жарияланыммен салыстырылғанын көрсетеді.",
                 "The clauses the assistant works with. The status shows whether the text was checked against the "
                 "official publication."),
    "KB_VERIFY_NOTE": ("ℹ️ «Тексерілген» — мәтін ресми жарияланыммен салыстырылған (adilet.zan.kz, gov.kz). «Тексеру қажет» — "
                       "ҚР ҚЕ 3.02-101-2012* және ҚР ҚЕ 2.02-101-2022 тармақтары тек ақылы базаларда (prg.kz, zakon.kz) "
                       "жарияланған, сондықтан жүйе оларды адал белгілейді және ескертуде көрсетеді.",
                       "ℹ️ “Verified” — the text was checked against the official publication (adilet.zan.kz, gov.kz). "
                       "“Needs verification” — clauses of SP RK 3.02-101-2012* and SP RK 2.02-101-2022 are published only "
                       "in paid databases (prg.kz, zakon.kz), so the system flags them honestly and shows this in each issue."),
    "Фильтр по тексту": ("Мәтін бойынша сүзгі", "Filter by text"),
    "Документ": ("Құжат", "Document"),
    "Пункт": ("Тармақ", "Clause"),
    "Тема": ("Тақырып", "Topic"),
    "Требование": ("Талап", "Requirement"),
    "сверено": ("тексерілген", "verified"),
    "требует сверки": ("тексеру қажет", "needs verification"),
    "Нормы хранятся в базе данных ({k}). Новая норма сразу участвует в поиске и ответах.": (
        "Нормалар дерекқорда сақталады ({k}). Жаңа норма бірден іздеу мен жауаптарға қосылады.",
        "Norms are stored in the database ({k}). A new clause is used in search and answers right away."),
    "Чтобы добавить норму, допишите запись в data/norms.json и перезапустите приложение.": (
        "Норма қосу үшін data/norms.json файлына жазба қосып, қосымшаны қайта іске қосыңыз.",
        "To add a clause, add a record to data/norms.json and restart the app."),
    "➕ Добавить пункт нормы": ("➕ Норма тармағын қосу", "➕ Add a clause"),
    "ID (латиницей)": ("ID (латынша)", "ID (Latin letters)"),
    "Текст требования": ("Талап мәтіні", "Requirement text"),
    "Ключевые слова через запятую": ("Кілт сөздер үтір арқылы", "Keywords, comma-separated"),
    "Пароль редактора": ("Редактор құпиясөзі", "Editor password"),
    "Сохранить в базу": ("Базаға сақтау", "Save to database"),
    "Неверный пароль редактора.": ("Редактор құпиясөзі қате.", "Wrong editor password."),
    "Заполните ID, пункт и текст требования.": ("ID, тармақ және талап мәтінін толтырыңыз.",
                                                 "Fill in the ID, clause and requirement text."),
    "Норма добавлена в базу.": ("Норма базаға қосылды.", "Clause added to the database."),
}

# зоны здания на схеме
ZONE_NAMES: dict[str, tuple[str, str, str]] = {  # ru, kk, en
    "roof": ("Кровля", "Шатыр", "Roof"),
    "lift": ("Лифт", "Лифт", "Lift"),
    "stair": ("Лестница", "Баспалдақ", "Stairs"),
    "corridor": ("Коридоры", "Дәліздер", "Corridors"),
    "apartments": ("Квартиры", "Пәтерлер", "Apartments"),
    "balcony": ("Балконы, аварийные выходы", "Балкондар, авариялық шығулар", "Balconies, emergency exits"),
    "entrance": ("Вход и эвакуационные выходы", "Кіреберіс және эвакуациялық шығулар", "Entrance and exits"),
    "ramp": ("Пандус", "Пандус", "Ramp"),
    "parking": ("Парковка МГН", "ЖШТ тұрағы", "Accessible parking"),
    "sun": ("Инсоляция квартир", "Пәтерлер инсоляциясы", "Apartment sunlight"),
    "playground": ("Детская площадка", "Балалар алаңы", "Playground"),
}
# короткие подписи на самой схеме
SVG_LABELS: dict[str, tuple[str, str, str]] = {
    "roof": ("Кровля", "Шатыр", "Roof"), "stair": ("Лестница", "Баспалдақ", "Stairs"),
    "lift": ("Лифт", "Лифт", "Lift"), "corridor": ("Коридор", "Дәліз", "Corridor"),
    "apartments": ("Квартиры", "Пәтерлер", "Apartments"), "balcony": ("Балконы", "Балкондар", "Balconies"),
    "entrance": ("Вход, выходы", "Кіреберіс, шығулар", "Entrance, exits"), "ramp": ("Пандус", "Пандус", "Ramp"),
    "parking": ("Парковка МГН", "ЖШТ тұрағы", "Accessible parking"), "sun": ("Инсоляция", "Инсоляция", "Sunlight"),
    "playground": ("Детская площадка", "Балалар алаңы", "Playground"),
}

# названия проверок: русское начало названия → (казахский, английский)
TITLES: dict[str, tuple[str, str]] = {
    "Площадь общей комнаты": ("Жалпы бөлменің ауданы", "Living room area"),
    "Площадь спальни": ("Жатын бөлменің ауданы", "Bedroom area"),
    "Площадь кухни-ниши": ("Ас үй-тауашаның ауданы", "Kitchen niche area"),
    "Кухонная зона кухни-столовой": ("Ас үй-асхананың ас үй аймағы", "Kitchen zone of kitchen-dining room"),
    "Площадь кухни": ("Ас үйдің ауданы", "Kitchen area"),
    "Высота жилых комнат и кухни": ("Тұрғын бөлмелер мен ас үйдің биіктігі", "Height of living rooms and kitchen"),
    "Климатический подрайон не указан": ("Климаттық кіші аудан көрсетілмеген", "Climate subregion not specified"),
    "Высота внутриквартирных коридоров и передних": ("Пәтерішілік дәліздер мен кіреберіс бөлмелердің биіктігі",
                                                     "Height of in-apartment halls"),
    "Ширина внеквартирного коридора": ("Пәтераралық дәліздің ені", "Common corridor width"),
    "Длина коридора не указана": ("Дәліз ұзындығы көрсетілмеген", "Corridor length not specified"),
    "Ширина пути эвакуации по коридору": ("Дәліз бойындағы эвакуация жолының ені", "Escape route corridor width"),
    "Ширина лестничного марша": ("Баспалдақ маршының ені", "Stair flight width"),
    "Уклон лестничного марша": ("Баспалдақ маршының еңісі", "Stair flight slope"),
    "Зазор между маршами лестницы": ("Баспалдақ марштары арасындағы саңылау", "Gap between stair flights"),
    "Ширина эвакуационного выхода": ("Эвакуациялық шығудың ені", "Exit width"),
    "Высота эвакуационного выхода": ("Эвакуациялық шығудың биіктігі", "Exit height"),
    "Аварийные выходы из квартир выше 15 м": ("15 м-ден жоғары пәтерлерден авариялық шығулар",
                                              "Emergency exits from apartments above 15 m"),
    "Глухой простенок на балконе": ("Балкондағы тұтас қабырға аралығы", "Solid wall section on the balcony"),
    "Наличие лифта": ("Лифттің болуы", "Lift provided"),
    "Больший размер кабины лифта": ("Лифт кабинасының үлкен өлшемі", "Larger lift car dimension"),
    "Ограждение кровли": ("Шатыр қоршауы", "Roof railing"),
    "Высота здания более 75 м": ("Ғимарат биіктігі 75 м-ден асады", "Building height over 75 m"),
    "Уклон пандуса": ("Пандус еңісі", "Ramp slope"),
    "Высота подъёма пандуса": ("Пандустың көтерілу биіктігі", "Ramp rise"),
    "Ширина пандуса": ("Пандус ені", "Ramp width"),
    "Длина марша пандуса между площадками": ("Алаңдар арасындағы пандус маршының ұзындығы", "Ramp run between landings"),
    "Ширина входной двери, доступной для МГН": ("ЖШТ үшін қолжетімді кіреберіс есігінің ені",
                                                "Accessible entrance door width"),
    "Высота порога входной двери": ("Кіреберіс есігі табалдырығының биіктігі", "Entrance threshold height"),
    "Ширина коридора на путях движения МГН": ("ЖШТ қозғалыс жолындағы дәліз ені", "Accessible route corridor width"),
    "Машино-места для МГН": ("ЖШТ үшін автокөлік орындары", "Accessible parking spaces"),
    "Расстояние от мест МГН до входа": ("ЖШТ орындарынан кіреберіске дейінгі қашықтық",
                                        "Distance from accessible parking to entrance"),
    "Продолжительность инсоляции квартир": ("Пәтерлер инсоляциясының ұзақтығы", "Apartment sunlight duration"),
    "Прерывистая инсоляция": ("Үзілісті инсоляция", "Interrupted insolation"),
    "Инсоляция детской площадки": ("Балалар алаңының инсоляциясы", "Playground sunlight"),
}

# советы «как исправить» по коду правила (русский текст в правилах остаётся источником)
ADVICE: dict[str, tuple[str, str]] = {
    "ROOM-LIVING": ("Бөлмені іргелес бөлме есебінен үлкейтіңіз немесе пәтер құрамын өзгертіңіз.",
                    "Enlarge the room using an adjacent space or change the apartment layout."),
    "ROOM-BEDROOM": ("Қалқаны жылжытыңыз немесе жатын бөлмені бір адамға есептеңіз.",
                     "Move the partition or design the bedroom for one person."),
    "ROOM-KITCHEN-NICHE": ("Ас үй-тауашаны 5 м²-ге дейін үлкейтіңіз.", "Enlarge the kitchen niche to 5 m²."),
    "ROOM-KITCHEN-ZONE": ("Ас үй аймағын 6 м²-ге дейін үлкейтіңіз.", "Enlarge the kitchen zone to 6 m²."),
    "ROOM-KITCHEN": ("Ас үйді 8 м²-ге дейін үлкейтіңіз немесе ас үй-асханаға/тауашаға ауысыңыз.",
                     "Enlarge the kitchen to 8 m² or switch to a kitchen-dining room / niche."),
    "HEIGHT-ROOM": ("Қабат биіктігін ұлғайтыңыз (таза биіктік 2,5 м, суық кіші аудандарда 2,7 м).",
                    "Increase the floor height (2.5 m clear, 2.7 m in cold subregions)."),
    "HEIGHT-HALL": ("Қозғалыс жолдарындағы төмендетілген төбе учаскелерін алып тастаңыз.",
                    "Remove lowered ceiling sections along circulation routes."),
    "CORRIDOR-WIDTH": ("Дәлізді нормативтік енге дейін кеңейтіңіз немесе ұзындығын қысқартыңыз.",
                       "Widen the corridor to the required width or shorten it."),
    "STAIR-WIDTH": ("Марш енін (қабырға мен қоршау арасы) ұлғайтыңыз.", "Increase the flight width (wall to handrail)."),
    "STAIR-SLOPE": ("Баспалдақ биіктігін азайтыңыз немесе табанын ұлғайтыңыз (мысалы, 150 × 300 мм).",
                    "Reduce the riser or increase the tread (e.g. 150 × 300 mm)."),
    "STAIR-GAP": ("Марштарды алшақтатыңыз: саңылау өрт жеңін тартуға қажет.",
                  "Move the flights apart: the gap is needed for a fire hose."),
    "EXIT-WIDTH": ("Есік блогын кеңірегіне ауыстырыңыз (таза ені).", "Replace the door with a wider one (clear width)."),
    "EXIT-HEIGHT": ("Ойықтың биіктігін таза 1,9 м-ге дейін ұлғайтыңыз.", "Increase the opening height to 1.9 m clear."),
    "EMERGENCY-EXIT": ("Тұтас қабырға аралығы 1,2 м-ден кем емес балконға шығу немесе екінші баспалдақ торын қарастырыңыз.",
                       "Provide balcony access with a solid wall section of at least 1.2 m or a second stairwell."),
    "BALCONY-WALL": ("Терезе ойығын жылжытыңыз немесе балконды ұзартыңыз.", "Shift the window or extend the balcony."),
    "LIFT-REQUIRED": ("Лифт қарастырыңыз; бір лифт кабинасы 2100 мм болуы керек.",
                      "Provide a lift; one car must be 2100 mm deep or wide."),
    "LIFT-CABIN": ("Бір лифтті 2100 мм кабиналы модельге ауыстырыңыз.", "Replace one lift with a 2100 mm car model."),
    "ROOF-FENCE": ("Шатыр периметрі бойынша қоршау/парапет қарастырыңыз.", "Provide a railing/parapet around the roof."),
    "HEIGHT-75": ("Арнайы техникалық шарттарды (АТШ) әзірлеп, келісіңіз.", "Develop and approve special technical conditions."),
    "RAMP-SLOPE": ("Пандусты ұзартыңыз: 5 % еңісте ұзындық = көтерілу биіктігі × 20.",
                   "Lengthen the ramp: at 5 % the length = rise × 20."),
    "RAMP-RISE": ("Көтеру платформасын немесе лифт қарастырыңыз.", "Provide a lifting platform or a lift."),
    "RAMP-WIDTH": ("Пандусты 1,2 м-ге дейін кеңейтіңіз.", "Widen the ramp to 1.2 m."),
    "RAMP-FLIGHT": ("1,2 × 1,5 м аралық көлденең алаң қосыңыз.", "Add an intermediate 1.2 × 1.5 m landing."),
    "DOOR-MGN": ("Есік блогын ауыстырыңыз: таза ені 0,9 м.", "Replace the door: 0.9 m clear."),
    "THRESHOLD": ("Табалдырықты алып тастаңыз немесе 14 мм-ге дейін төмендетіңіз.", "Remove the threshold or lower it to 14 mm."),
    "CORRIDOR-MGN": ("Дәлізді 1,5 м-ге дейін кеңейтіңіз (екі арба қарсы өтуі үшін 1,8 м).",
                     "Widen the corridor to 1.5 m (1.8 m for two wheelchairs passing)."),
    "PARKING-MGN": ("Кіреберіске жақын 3,66 × 5,38 м орындар қосыңыз.", "Add 3.66 × 5.38 m spaces near the entrance."),
    "PARKING-DIST": ("ЖШТ орындарын кіреберіске жақындатыңыз.", "Move the accessible spaces closer to the entrance."),
    "INSOLATION": ("Ғимарат бағытын/орналасуын, корпустар арасын немесе пәтер жоспарын өзгертіңіз.",
                   "Change the building orientation, spacing between blocks or apartment layout."),
    "INSOLATION-PLAYGROUND": ("Алаңды ауланың көлеңкесіз бөлігіне ауыстырыңыз.", "Move the playground to an unshaded part of the yard."),
}

# значения «факт / норма»: слова и единицы
_VALUE_WORDS: list[tuple[str, str, str]] = [  # ru, kk, en
    ("не менее", "кемінде", "≥"), ("не более", "көп емес", "≤"), ("не круче", "тік емес", "not steeper than"),
    ("до 8 % в затесненных местах", "тар жерлерде 8 %-ға дейін", "up to 8 % in tight spaces"),
    ("при 0,8 м и более — подъёмное устройство", "0,8 м және одан көп — көтеру құрылғысы", "lift device at 0.8 m or more"),
    ("аварийный выход обязателен", "авариялық шығу міндетті", "emergency exit required"),
    ("лифт обязателен при отметке более 12 м", "12 м-ден жоғары белгіде лифт міндетті", "lift required above 12 m"),
    ("обязательно при высоте более", "биіктігі мынадан асса міндетті:", "required for height over"),
    ("до 75 м включительно", "75 м-ге дейін қоса алғанда", "up to 75 m inclusive"),
    ("допускается при 9 этажах и более или затесненной застройке", "9 қабат және одан көп немесе тығыз құрылыста рұқсат",
     "allowed for 9+ floors or dense development"),
    ("указать подрайон", "кіші ауданды көрсету", "specify subregion"), ("указать длину", "ұзындықты көрсету", "specify length"),
    ("лифта нет", "лифт жоқ", "no lift"), ("лифт есть", "лифт бар", "lift provided"),
    ("не указано", "көрсетілмеген", "not specified"), ("есть", "бар", "yes"), ("нет", "жоқ", "no"),
    ("мест", "орын", "spaces"), ("эт.", "қаб.", "fl."),
    ("м²", "м²", "m²"), ("мм", "мм", "mm"), (" ч", " сағ", " h"), (" м", " м", " m"),
]
_PAREN_WORDS: list[tuple[str, str, str]] = [
    ("-комн. квартира", " бөлмелі пәтер", "-room apt."), ("кв.", "пәт.", "apt."),
    ("Общая комната", "Жалпы бөлме", "Living room"), ("общая комната", "жалпы бөлме", "living room"),
    ("Спальня", "Жатын бөлме", "Bedroom"), ("спальня", "жатын бөлме", "bedroom"),
    ("Кухня-столовая", "Ас үй-асхана", "Kitchen-dining"), ("Кухня", "Ас үй", "Kitchen"), ("кухня", "ас үй", "kitchen"),
    ("подрайон", "кіші аудан", "subregion"), ("длина", "ұзындығы", "length"),
    ("всего мест", "барлық орын", "total spaces"), ("коридорный тип", "дәліздік түрі", "corridor type"),
    ("более 50 человек", "50 адамнан көп", "over 50 people"), ("аварийный выход", "авариялық шығу", "emergency exit"),
    ("носилки, кресло-коляска", "зембіл, мүгедектер арбасы", "stretcher, wheelchair"), ("прерывистая", "үзілісті", "interrupted"),
    (" м)", " м)", " m)"),
]


def _idx(lang: str) -> int | None:
    return {"kk": 0, "en": 1}.get(lang)


def t(text: str, lang: str = DEFAULT, **kw) -> str:
    """Перевод строки интерфейса. Нет перевода — русский текст."""
    i = _idx(lang)
    out = T[text][i] if (i is not None and text in T) else text
    if text in T and i is None and text.isupper():  # служебные ключи вида HERO_TEXT: русский текст хранится ниже
        out = RU_LONG.get(text, text)
    return out.format(**kw) if kw else out


RU_LONG = {
    "KB_VERIFY_NOTE": ("ℹ️ «Сверено» — текст сверен с официальной публикацией (adilet.zan.kz, gov.kz). «Требует сверки» — "
                       "пункты СП РК 3.02-101-2012* и СП РК 2.02-101-2022 опубликованы только в платных базах (prg.kz, "
                       "zakon.kz), поэтому система честно их помечает и предупреждает об этом в каждом замечании."),
    "DRAW_INTRO": ("Загрузите фото, скан или PDF плана этажа — ИИ прочитает экспликацию, размеры коридоров, маршей, "
                   "дверей и пандуса и сразу передаст их в проверку."),
    "WHATIF_INTRO": ("Двигайте ползунки — индекс и схема здания пересчитываются сразу. Видно, насколько нужно изменить "
                     "проект, чтобы пройти нормы, а затем изменения можно сохранить как новую версию."),
    "DISCLAIMER": ('⚠️ Учебный справочный инструмент. Не заменяет государственную экспертизу: результаты нужно '
                   'проверить у специалиста (ГИП/ГАП) и сверить с актуальной редакцией норм на '
                   '<a href="https://egfntd.kz">egfntd.kz</a> и <a href="https://adilet.zan.kz">adilet.zan.kz</a>.'),
    "HERO_TEXT": ("Загрузите пояснительную записку — ИИ найдёт параметры здания, сверит их с СП РК и "
                  "техрегламентами и покажет каждое замечание со ссылкой на пункт нормы."),
    "F_DOC": ("Загрузите пояснительную записку или фото чертежа — ИИ сам найдёт этажность, ширины коридоров, "
              "уклоны, площади помещений."),
    "F_CHECK": ("Параметры сверяются с нормами РК. Индекс соответствия и схема здания показывают, где именно проблемы."),
    "F_QA": ("Спросите своими словами — ассистент ответит только по базе норм РК и покажет пункт, на который опирается."),
    "F_REPORT": "Готовый DOCX с таблицей замечаний, нормативными основаниями и рекомендациями.",
    "F_HIST": "Каждая проверка сохраняется: видно, как от версии к версии уменьшается число нарушений.",
    "F_KB": "Пункты СП РК, техрегламента пожарной безопасности и санитарных правил со статусом сверки.",
    "W_KZ": "Не подмешивает российские СП и не выдумывает пункты: ссылки без подтверждения в базе отсекаются.",
    "W_CODE": "ИИ читает текст и объясняет, а сравнение с нормами делают правила Python — без арифметических ошибок.",
    "W_FIX": "Для каждого нарушения — как исправить, а история проверок показывает прогресс проекта.",
    "DOC_INTRO": ("Загрузите пояснительную записку (PDF, DOCX, TXT) или вставьте текст. ИИ найдёт в ней "
                  "параметры здания и заполнит форму проверки."),
    "FILE_NOTE": ("Файл не сохраняется на сервере. Текст передаётся языковой модели — уберите титульный лист с ФИО, "
                  "если не хотите их отправлять."),
    "PREV_CMP": ("📈 По сравнению с прошлой проверкой этого проекта: нарушений было **{old}**, стало **{new}**. "
                 "Исправлено: {fixed}, новых: {added}. Подробности — в разделе «История»."),
    "SAVED_NOTE": "💾 Проверка сохранена. Исправьте проект и проверьте снова — в разделе «История» появится динамика.",
    "NORM_LANG_NOTE": "",
    "REPORT_LANG_NOTE": "",
    "NO_DB_HIST": "База данных не подключена — история проверок недоступна.",
    "HIST_INTRO": ("Каждая проверка сохраняется в базе данных. Исправьте проект, проверьте снова под тем же названием "
                   "объекта — и здесь будет видно, как уменьшается число нарушений."),
    "TOP_NOTE": "Эти данные показывают, какие нормы студенты нарушают чаще всего, — на них стоит обратить внимание при проектировании.",
    "KB_INTRO": "Пункты норм, по которым работает ассистент. Статус показывает, сверен ли текст с официальной публикацией.",
}


def zone_name(key: str, lang: str) -> str:
    ru, kk, en = ZONE_NAMES[key]
    return {"kk": kk, "en": en}.get(lang, ru)


def svg_label(key: str, lang: str) -> str:
    ru, kk, en = SVG_LABELS[key]
    return {"kk": kk, "en": en}.get(lang, ru)


def _replace_words(s: str, table, lang: str) -> str:
    i = 1 if lang == "kk" else 2
    for row in table:
        s = s.replace(row[0], row[i])
    return s


def title(text: str, lang: str) -> str:
    """Название проверки: переводим известное начало, хвост в скобках — словарём слов."""
    i = _idx(lang)
    if i is None:
        return text
    for ru in sorted(TITLES, key=len, reverse=True):
        if text.startswith(ru):
            rest = text[len(ru):]
            return TITLES[ru][i] + _replace_words(rest, _PAREN_WORDS, lang)
    return text


def room(label: str, lang: str) -> str:
    """Подпись помещения «кв. 1, Кухня» на выбранном языке."""
    return _replace_words(label, _PAREN_WORDS, lang) if lang in ("kk", "en") else label


def value(text: str, lang: str) -> str:
    """Значение «факт / норма»: «не менее 14 м²» → «≥ 14 m²». Десятичная запятая → точка для английского."""
    if lang not in ("kk", "en"):
        return text
    out = _replace_words(text, _VALUE_WORDS, lang)
    if lang == "en":
        out = re.sub(r"(\d),(\d)", r"\1.\2", out)
    return out


def advice(rule_id: str, text: str, lang: str) -> str:
    i = _idx(lang)
    if i is None or not text:
        return text
    return ADVICE.get(rule_id, (text, text))[i]


AI_LANG = {
    "kk": "\n\nЖауапты толығымен қазақ тілінде бер. Тармақ нөмірлерін, құжат атауларын және [ID] сілтемелерін аудармай қалдыр.",
    "en": "\n\nWrite the whole answer in English. Keep clause numbers, document codes and [ID] references unchanged.",
}
