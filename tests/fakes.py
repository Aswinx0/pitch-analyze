from app.llm import LLMError


class FakeLLM:
    def __init__(self, payload=None, error=None):
        self.payload, self.error, self.calls = payload, error, []

    def structured(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise LLMError(self.error)
        return self.payload
