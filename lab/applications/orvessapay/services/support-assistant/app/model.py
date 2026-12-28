from anthropic import AsyncAnthropicBedrock


class Bedrock:
    def __init__(self, model, region, max_tokens=2048, effort="low"):
        self.client = AsyncAnthropicBedrock(aws_region=region)
        self.model = model
        self.max_tokens = max_tokens
        self.effort = effort

    async def reply(self, system, messages, tools):
        response = await self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=system, messages=messages, tools=tools,
            thinking={"type": "adaptive"}, output_config={"effort": self.effort})
        return {"stop_reason": response.stop_reason,
                "content": [block.model_dump(mode="json", exclude_none=True) for block in response.content],
                "usage": {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}}
