"""Глобальная конституция пользователя giga.md: интервью, генерация и сохранение."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .project import UserConstitution

INTERVIEW = {
    "ru": {
        "title": "giga.md — конституция пользователя",
        "language_note": "Пиши на русском языке.",
        "skip_hint": "(Enter — пропустить)",
        "empty": "не указано",
        "questions": [
            "Как к вам обращаться и чем вы занимаетесь? Коротко о роли и профиле.",
            "Какие цели и задачи вы обычно ставите AI-агенту?",
            "Какой стиль общения и ответов вам удобен? (кратко/подробно, тон, язык)",
            "Какой у вас технический стек и окружение? (языки, фреймворки, ОС, инструменты)",
            "Каких правил работы придерживаться? (тесты, форматирование, коммиты, проверка изменений)",
            "Что агенту нельзя делать? Какие есть ограничения и конфиденциальные данные?",
        ],
        "headings": [
            "Профиль пользователя",
            "Цели и задачи",
            "Стиль общения",
            "Технический стек и окружение",
            "Правила работы",
            "Ограничения и запреты",
        ],
        "system": (
            "Ты составляешь giga.md — личную конституцию пользователя для AI-агента Giga CLI. "
            "Этот файл всегда подключается к системному промпту агента. "
            "Оформи его как краткий Markdown-документ в стиле CLAUDE.md: заголовок и разделы с маркированными списками, "
            "только устойчивые факты и предпочтения пользователя, без домыслов и воды. "
            "Пиши на русском языке. Верни только текст файла giga.md, без пояснений и без обёртки ```."
        ),
        "q_label": "Вопрос",
        "a_label": "Ответ",
        "structure_intro": "Структура giga.md",
        "answers_intro": "Ответы пользователя на интервью",
        "fill_note": "Заполни разделы по ответам; пустые ответы помечай как «не указано».",
    },
    "en": {
        "title": "giga.md — user constitution",
        "language_note": "Write in English.",
        "skip_hint": "(Enter — skip)",
        "empty": "not specified",
        "questions": [
            "What should I call you, and what do you do? Briefly about your role and profile.",
            "What goals and tasks do you usually give to an AI agent?",
            "What communication and answer style do you prefer? (concise/detailed, tone, language)",
            "What is your technical stack and environment? (languages, frameworks, OS, tools)",
            "What working rules should the agent follow? (tests, formatting, commits, verifying changes)",
            "What must the agent never do? What limitations and confidential data should it respect?",
        ],
        "headings": [
            "User profile",
            "Goals and tasks",
            "Communication style",
            "Technical stack and environment",
            "Working rules",
            "Limitations and prohibitions",
        ],
        "system": (
            "You are writing giga.md — the user's personal constitution for the Giga CLI AI agent. "
            "This file is always attached to the agent's system prompt. "
            "Format it as a concise Markdown document in the style of CLAUDE.md: a title and sections with bullet lists, "
            "only durable facts and user preferences, no speculation or fluff. "
            "Write in English. Return only the giga.md file text, without explanations or ``` fences."
        ),
        "q_label": "Q",
        "a_label": "A",
        "structure_intro": "giga.md structure",
        "answers_intro": "User's interview answers",
        "fill_note": "Fill the sections from the answers; mark empty answers as “not specified”.",
    },
}


def _clean_markdown(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _fallback(ui, answers: list[tuple[str, str]], data: dict) -> str:
    lines = [f"# {data['title']}", ""]
    for heading, (_, answer) in zip(data["headings"], answers):
        lines.append(f"## {heading}")
        text = answer.strip()
        if text:
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                lines.append(line if line.startswith(("-", "*")) else f"- {line}")
        else:
            lines.append(f"- {data['empty']}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def compose_constitution(app, answers: list[tuple[str, str]], lang: str) -> str:
    """Просит модель собрать giga.md по ответам интервью; при сбое — детерминированный шаблон."""
    data = INTERVIEW[lang]
    qa = "\n\n".join(
        f"{data['q_label']}: {question}\n{data['a_label']}: {answer.strip() or data['empty']}"
        for question, answer in answers
    )
    structure = "\n".join(f"## {heading}" for heading in data["headings"])
    messages = [
        {"role": "system", "content": data["system"]},
        {
            "role": "user",
            "content": (
                f"{data['structure_intro']}:\n# {data['title']}\n{structure}\n\n"
                f"{data['answers_intro']}:\n\n{qa}\n\n{data['fill_note']}"
            ),
        },
    ]
    try:
        text = _clean_markdown(
            app.llm.complete(messages, max_tokens=1600, temperature=0.3)
        )
        if text.startswith("#") and len(text) >= 40:
            return text + "\n"
    except Exception:
        pass
    return _fallback(app.ui, answers, data)


def run_constitution_interview(app, path: Optional[Path] = None) -> bool:
    """Проводит интервью и записывает giga.md в ~/.giga_cli/ (или указанный путь)."""
    ui = app.ui
    lang = "en" if ui.lang == "en" else "ru"
    data = INTERVIEW[lang]
    target = Path(path) if path is not None else app.store.constitution_file
    ui.print(ui.tr("constitution_intro", path=target, skip_hint=data["skip_hint"]))
    answers: list[tuple[str, str]] = []
    for question in data["questions"]:
        try:
            answer = ui.input(f"  ❓ {question} {data['skip_hint']}\n  ▸ ").strip()
        except (EOFError, KeyboardInterrupt, OSError):
            ui.print(ui.tr("constitution_cancelled"))
            return False
        answers.append((question, answer))
    ui.print(ui.tr("constitution_composing"))
    text = compose_constitution(app, answers, lang)
    try:
        UserConstitution(target).save(text)
    except Exception as e:
        ui.error(ui.tr("constitution_save_failed", error=app.masker.mask(str(e))[:200]))
        return False
    app.session.log_event("constitution", str(target))
    ui.print(ui.tr("constitution_saved", path=target))
    return True


def offer_constitution_setup(app) -> bool:
    """Предлагает настроить giga.md и запускает интервью при согласии."""
    ui = app.ui
    target = app.store.constitution_file
    ui.print(ui.tr("constitution_offer", path=target))
    if not ui.confirm(ui.tr("constitution_offer_prompt"), default=True):
        ui.print(ui.tr("constitution_skipped"))
        return False
    return run_constitution_interview(app, target)
