"""Планировщик: короткий текстовый план по задаче."""
from __future__ import annotations

from .llm import GigaLLM
from .security import SecretMasker


class Planner:
    """Составляет пошаговый план задачи через модель."""

    def __init__(self, llm: GigaLLM, masker: SecretMasker):
        self.llm = llm
        self.masker = masker

    def make_plan(self, task: str) -> str:
        try:
            plan = self.llm.complete(
                [
                    {
                        "role": "system",
                        "content": (
                            "Ты планировщик Giga CLI. По задаче пользователя составь короткий план из 3–8 шагов. "
                            "Формат: строго по одному шагу на строку, без нумерации и маркдауна. На русском."
                        ),
                    },
                    {"role": "user", "content": task},
                ],
                max_tokens=600,
                temperature=0.3,
            )
            steps = [line.strip() for line in plan.splitlines() if line.strip()]
            return "\n".join(f"{i + 1}. {step}" for i, step in enumerate(steps))
        except Exception as e:
            return f"не удалось составить план: {self.masker.mask(str(e))[:200]}"
