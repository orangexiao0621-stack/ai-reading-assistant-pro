"""工具调用的内存轨迹。"""

from dataclasses import asdict, dataclass, field


def _redact(value):
    if isinstance(value, dict):
        return {key: "***" if any(word in str(key).lower() for word in
                ("key", "token", "secret", "password")) else _redact(item)
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in value]
    return value


@dataclass
class TraceStep:
    step_id: int
    tool_name: str
    arguments: dict
    status: str
    started_at: str
    duration_ms: float
    error: str | None = None


@dataclass
class ExecutionTrace:
    steps: list[TraceStep] = field(default_factory=list)

    def add_step(self, step: TraceStep) -> None:
        # 保存独立的参数副本，避免后续修改影响轨迹。
        from dataclasses import replace
        self.steps.append(replace(step, arguments=_redact(step.arguments)))

    @property
    def success_count(self) -> int:
        return sum(step.status == "success" for step in self.steps)

    @property
    def failure_count(self) -> int:
        return sum(step.status == "failed" for step in self.steps)

    def to_dict(self) -> dict:
        return {"steps": [asdict(step) for step in self.steps],
                "success_count": self.success_count, "failure_count": self.failure_count}
