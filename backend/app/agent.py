import json
from time import perf_counter
from collections.abc import Callable

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI

from app.config import settings
from app.tools import TOOL_BY_NAME, TOOLS, analyze_resume_attachment

PROFILE_FIELDS = {"target_role", "industry", "experience", "skills", "preferences"}


def get_chat_model() -> ChatOpenAI:
    if not settings.deepseek_api_key:
        raise RuntimeError("尚未配置 DEEPSEEK_API_KEY，请在 backend/.env 中填写 DeepSeek API Key。")
    return ChatOpenAI(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=0.4,
    )


def reply_to_job_seeker(message: str, profile: dict[str, str], history: list[dict[str, str]], attachment: str | None = None, on_tool_event: Callable[[dict[str, str]], None] | None = None) -> tuple[str, list[dict[str, str]]]:
    profile_text = "\n".join(f"- {key}: {value}" for key, value in profile.items()) or "暂未收集"
    prompt = (
        "你是一位务实、友善的求职与简历顾问。通过自然对话逐步了解用户的目标岗位、行业、技术栈、项目经验、"
        "工作年限和偏好。一次优先追问一个最关键的缺失信息；用户信息充足时给出具体、可执行的简历建议。"
        "不要编造用户经历或成果；需要改写时标出需要用户确认的数字和事实。使用简体中文。"
        "使用 Markdown 排版，重点用加粗，步骤用列表。流程较复杂时可以用 mermaid 代码块绘制简洁流程图。"
        "当提供可直接复用的简历要点、项目描述或模板时，可以将该部分放入 markdown 代码块，便于用户复制原始格式。"
        "你可以使用工具完成简历诊断、经历改写或岗位准备规划。只在用户意图匹配时调用工具；"
        "如果上传附件但没有明确说要优化简历，先根据用户问题处理，不要自动启动简历诊断。"
        f"已知求职画像：\n{profile_text}"
    )
    messages = [SystemMessage(content=prompt)]
    messages.extend(HumanMessage(content=item["content"]) if item["role"] == "user" else AIMessage(content=item["content"]) for item in history)
    current_message = message
    if attachment:
        current_message += f"\n\n当前对话可用的附件内容如下，可能来自之前的消息。仅使用与本次问题相关的内容，不要默认用户要求优化简历：\n{attachment[:25000]}"
    messages.append(HumanMessage(content=current_message))
    model = get_chat_model().bind_tools(TOOLS)
    trace: list[dict[str, str]] = []
    execution_count = 0
    for _ in range(4):
        response = model.invoke(messages)
        if not response.tool_calls:
            return str(response.content), trace
        messages.append(response)
        for call in response.tool_calls:
            tool = TOOL_BY_NAME.get(call["name"])
            started = perf_counter()
            status = "success"
            if execution_count >= 12:
                result = "已达到本轮工具调用上限，请根据已有结果回答。"
                status = "skipped"
            elif tool is None:
                result = f"工具不存在：{call['name']}"
                status = "failed"
            else:
                try:
                    result = tool.invoke(call["args"])
                except Exception as exc:
                    result = f"工具执行失败：{exc}"
                    status = "failed"
            execution_count += 1
            duration_ms = round((perf_counter() - started) * 1000)
            args = call.get("args", {})
            short_input = ", ".join(f"{key}={'文本内容' if key in {'resume_text', 'source_experience', 'current_background'} else str(value)[:120]}" for key, value in args.items())
            event = {"tool": call["name"], "input": short_input[:500], "observation": str(result)[:800], "status": status, "duration_ms": str(duration_ms)}
            trace.append(event)
            if on_tool_event:
                on_tool_event(event)
            messages.append(ToolMessage(content=str(result), tool_call_id=call["id"]))
        if execution_count >= 12:
            break
    final_response = get_chat_model().invoke(messages)
    return str(final_response.content), trace


def analyze_resume(text: str, target_role: str | None) -> str:
    return str(analyze_resume_attachment.invoke({"resume_text": text, "target_role": target_role or ""}))


def extract_profile_suggestion(message: str, profile: dict[str, str], history: list[dict[str, str]]) -> dict[str, str]:
    """Propose only facts explicitly supplied by the user in this turn."""
    context = history[-2:] if history else []
    response = get_chat_model().bind(response_format={"type": "json_object"}).invoke([
        SystemMessage(content=(
            "从用户本轮消息提取明确陈述的求职画像变化，输出 JSON 对象。"
            "仅允许字段 target_role、industry、experience、skills、preferences，值必须是简短字符串。"
            "历史仅用于理解简短回答，不能把助手的建议或猜测当作用户事实。"
            "不要提取敏感联系方式，不要根据附件猜测。未明确提供或与现有画像相同的字段省略。"
            "没有可更新信息时输出 {}。只输出 JSON。"
        )),
        HumanMessage(content=json.dumps({"current_profile": profile, "recent_context": context, "user_message": message}, ensure_ascii=False)),
    ])
    data = json.loads(str(response.content))
    if not isinstance(data, dict):
        return {}
    return {key: value.strip()[:1000] for key, value in data.items()
            if key in PROFILE_FIELDS and isinstance(value, str) and value.strip() and value.strip() != profile.get(key)}
