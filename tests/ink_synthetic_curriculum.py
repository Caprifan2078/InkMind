"""Experimental training-only compositing of genuine isolated glyphs.
Not genuine connected handwriting. Never use as a human evaluation corpus.
Source glyphs must be from the training writers and retain their attribution.
"""
import math
import random
from collections import defaultdict

# Original study vocabulary: no reference answers are taken from the test split.
WORDS = """
анализ архив абзац автор адрес актив баланс бюджет буква бумага база банк
время вопрос вывод выбор вариант величина вес вещество воздух вода вектор
группа график граница город глава голос геометрия гипотеза гипотенуза
дневник данные дата документ доход договор долг движение давление деление
единица ёмкость ёж ёлка жёлтый жизнь журнал задача закон запись звук
значение знак знание земля измерение итог история информация индекс
интеграл интерес источник итоговый инструкция испытание исследование
качество книга код колонка курс клетка кривая корень квадрат количество
лекция лист линия логика литература лаборатория локальный модель матрица
метод метр масса масштаб механизм медицина минимум максимум музыка
наука наблюдение наклон налог норма номер направление напряжение
объём объект образец ошибка опыт оценка ответ отчёт ось основа
память пример правило процент план площадь плотность проект процесс
прибыль расход расчёт ресурс результат решение рынок работа равенство
размер разница раздел ритм рисунок скорость сила схема сумма система
связь смысл слово строка страница срок ставка стоимость среда
таблица текст тема теория термин точка температура ток толщина
треугольник угол урок учёт учебник условие управление упражнение
факт фактор файл функция формула физика фильтр форма химия число
частота часть чертёж чтение человек эксперимент экономия экономика
элемент энергия этап эффект ядро язык явление цель цепь центр
шаг шкала ширина шрифт штрих щель защита площадь площадь
объяснение подъём съёмка объёмный вьюга семья разъём объявление
съезд подъезд мягкость соль пальто роль письмо счастье ощущение
пища ещё ёлочный подъёмный
""".split()
PHRASES = [
    "сумма расходов", "план работы", "расчёт прибыли", "скорость движения",
    "площадь фигуры", "масса вещества", "объём тела", "решение задачи",
    "запись лекции", "проверка данных", "график функции", "новый метод",
    "значение числа", "сила тока", "изменение температуры", "правило записи",
    "структура текста", "источник энергии", "дневник наблюдений",
    "проверка гипотезы", "пример расчёта", "связь величин", "предел функции",
    "сравнение результатов", "основная мысль", "условие задачи",
]

# Gender-matched original study phrases broaden vocabulary and morphology.
# These are training prompts, not transcriptions of real connected handwriting.
ADJECTIVE_GROUPS = [
    ("новый основной исходный проверочный учебный общий локальный точный промежуточный итоговый",
     "метод результат ответ расчёт вывод пример документ проект график текст раздел вопрос образец закон процесс эксперимент отчёт план показатель"),
    ("новая основная исходная проверочная учебная общая локальная точная промежуточная итоговая",
     "задача формула схема таблица запись глава строка лекция модель оценка гипотеза величина система информация функция единица работа проверка"),
    ("новое основное исходное проверочное учебное общее локальное точное промежуточное итоговое",
     "значение число решение правило условие измерение определение уравнение выражение объяснение упражнение наблюдение исследование описание заключение"),
    ("новые основные исходные проверочные учебные общие локальные точные промежуточные итоговые",
     "данные результаты ответы расчёты выводы примеры документы проекты графики тексты разделы вопросы образцы законы процессы записи формулы таблицы"),
]
def study_vocabulary():
    return sorted(set(WORDS+PHRASES+[a+" "+n for adjectives,nouns in ADJECTIVE_GROUPS
                                     for a in adjectives.split() for n in nouns.split()]))

def compose(glyphs, text, writer, rng, sample_id):
    """Use one real training author's glyphs; explicit pen-up boundaries.
    Time is artificial; geometry keeps each glyph's proportions.
    """
    strokes, parents = [], []
    cursor, clock = 0., 0
    for ch in text:
        if ch == " ":
            cursor += 26
            continue
        row = rng.choice(glyphs[writer][ch])
        parents.append(row["id"])
        pts = [p for stroke in row["strokes"] for p in stroke]
        xmin, ymin = min(p[0] for p in pts), min(p[1] for p in pts)
        xmax, ymax = max(p[0] for p in pts), max(p[1] for p in pts)
        extent = max(1., ymax-ymin, (xmax-xmin)*.4)
        scale = rng.uniform(38, 48)/extent
        shift = rng.uniform(-3, 3)
        shear = rng.uniform(-.08, .08)
        for stroke in row["strokes"]:
            out = []
            for p in stroke:
                y=(p[1]-ymax)*scale
                x=(p[0]-xmin)*scale + shear*y
                out.append([cursor+x, y+shift, clock])
                clock += 8
            strokes.append(out)
            clock += 20
        cursor += max(5., (xmax-xmin)*scale) + rng.uniform(3, 8)
    if not strokes:
        raise ValueError("Empty composed handwriting")
    xmin=min(p[0] for st in strokes for p in st)
    ymin=min(p[1] for st in strokes for p in st)
    for st in strokes:
        for p in st:
            p[0]=round(p[0]-xmin+4,4);p[1]=round(p[1]-ymin+4,4)
    return dict(id=sample_id,text=text,language="ru",kind="synthetic",
                writer_id=writer,style="unknown",timestamp_source="synthetic_composite",
                source="https://doi.org/10.17632/3h6h5d7xg2.1",
                source_revision="c6629026b1fdef51fd08e3d2fddffd82f97e60a5",
                augmentation="training glyph composition; not connected cursive",
                source_glyph_ids=parents,license="CC BY 4.0",strokes=strokes,
                width=max(p[0] for st in strokes for p in st)+4,
                height=max(p[1] for st in strokes for p in st)+4)

def curriculum(glyph_rows, allowed_writers, held_words, count=640, seed=2718):
    if count<0 or count>10000:
        raise ValueError("Synthetic sample budget")
    rng=random.Random(seed)
    held={w.casefold() for w in held_words}
    glyphs=defaultdict(lambda:defaultdict(list))
    for row in sorted(glyph_rows,key=lambda r:r["id"]):
        ch=row["text"].lower()
        if (row["kind"]=="human" and row["writer_id"] in allowed_writers
                and row.get("sample_unit")=="isolated_character"
                and len(ch)==1 and ch in "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
                and row.get("strokes") and all(row["strokes"])
                and all(math.isfinite(float(p[k])) for st in row["strokes"] for p in st for k in (0,1))):
            glyphs[row["writer_id"]][ch].append(row)
    vocabulary=[t for t in study_vocabulary() if t not in held]
    vocabulary=[t for t in vocabulary if not set(t.split())&held]
    possible=[(w,t) for w in sorted(glyphs) for t in vocabulary
              if set(t.replace(" ",""))<=set(glyphs[w])]
    if not possible or not count:
        return []
    rng.shuffle(possible)
    out=[]
    # Distinct writer/text pairs first; then independent geometric variants.
    for i in range(count):
        writer,text=possible[i%len(possible)]
        row=compose(glyphs,text,writer,rng,f"synthetic-{seed}-{i}")
        if sum(min(2,len(st)) for st in row["strokes"])<=256:
            out.append(row)
    return out

def selftest():
    rows=[dict(id=w+c,writer_id=w,text=c,kind="human",sample_unit="isolated_character",
               strokes=[[[0,0,0],[5,10,10]],[[2,1,20]]])
          for w in ("train","test","val") for c in "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"]
    generated=curriculum(rows,{"train"},{"анализ","сумма"},1000)
    assert len(generated)==1000 and len({r["id"] for r in generated})==1000
    assert len(study_vocabulary())>=800
    assert len({r["text"] for r in generated})>=800
    assert all(r["kind"]=="synthetic" and r["writer_id"]=="train" for r in generated)
    assert all(not {"анализ","сумма"}&set(r["text"].split()) for r in generated)
    assert all(all(p.startswith("train") for p in r["source_glyph_ids"]) for r in generated)
    assert all(all(0<=p[0]<=r["width"] and 0<=p[1]<=r["height"] for st in r["strokes"] for p in st) for r in generated)
    assert generated==curriculum(rows,{"train"},{"анализ","сумма"},1000)
    assert not curriculum(rows,{"missing"},set(),10)
    assert not curriculum(rows,{"train"},set(),0)
    assert len({r["text"] for r in generated})>len(set("анализ сумма".split()))
    print("PASS: 1000 synthetic compositions; real writer/word holdouts preserved")

if __name__=="__main__":
    selftest()
