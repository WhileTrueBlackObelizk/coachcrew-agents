from coachcrew.llm.base import LLMClient, LLMRequest, LLMResponse


class EchoClient:
    name = "echo"

    async def complete(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(text=request.prompt, model="echo")


class NotAClient:
    name = "nope"


def test_echo_client_satisfies_protocol() -> None:
    assert isinstance(EchoClient(), LLMClient)


def test_object_without_complete_is_not_a_client() -> None:
    assert not isinstance(NotAClient(), LLMClient)


async def test_echo_client_returns_response() -> None:
    client = EchoClient()
    response = await client.complete(LLMRequest(agent="planner", system="s", prompt="hi"))
    assert response.text == "hi"
    assert response.model == "echo"


def test_request_defaults() -> None:
    request = LLMRequest(agent="training", system="sys", prompt="p")
    assert request.model is None
    assert request.temperature == 0.2
    assert request.attempt == 1


def test_response_defaults() -> None:
    response = LLMResponse(text="t", model="m")
    assert response.input_tokens is None
    assert response.output_tokens is None
    assert response.latency_ms == 0.0
