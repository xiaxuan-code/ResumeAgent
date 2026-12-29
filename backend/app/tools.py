"""Domain tools used by the ResumeAgent ReAct loop."""

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from app.config import settings


def _model() -> ChatOpenAI:
    if not settings.deepseek_api_key:
        raise RuntimeError("尚未配置 DEEPSEEK_API_KEY，请在 backend/.env 中填写 DeepSeek API Key。")
    return ChatOpenAI(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=0.2,
    )


@tool
def analyze_resume_attachment(resume_text: str, target_role: str = "") -> str:
    """Analyze resume text when the user explicitly requests resume feedback or improvement."""
    role = target_role.strip() or "未指定；请从内容判断可能岗位并标记不确定项"
    result = _model().invoke([
        SystemMessage(content=(
            "你是简历诊断工具。基于原文给出整体评价、优势、优先修改项、目标岗位匹配度和可参考的改写。"
            "不得编造经历、技能、数字或结果；未知指标写【请补充真实数据】。避免复述联系方式。使用简体中文。"
        )),
        HumanMessage(content=f"目标岗位：{role}\n\n简历文本：\n{resume_text[:24000]}"),
    ])
    return str(result.content)


@tool
def rewrite_experience_bullet(source_experience: str, target_role: str, relevant_skills: str = "") -> str:
    """Rewrite user-provided experience into resume bullets without inventing facts or metrics."""
    result = _model().invoke([
        SystemMessage(content=(
            "你是简历经历改写工具。将用户提供的事实改成清晰、具体、适合目标岗位的简历要点。"
            "只改写已给出的事实，不添加用户未提供的职责、技术、规模或成果。缺失的量化数据用【请补充真实数据】标记，"
            "并在末尾列出需要用户确认的问题。使用简体中文。"
        )),
        HumanMessage(content=f"目标岗位：{target_role}\n相关技能：{relevant_skills or '未提供'}\n原始经历：\n{source_experience[:12000]}"),
    ])
    return str(result.content)


@tool
def build_job_search_plan(target_role: str, current_background: str, weekly_hours: int = 6) -> str:
    """Create a practical job-search preparation plan based on the target role and known background."""
    hours = max(1, min(weekly_hours, 40))
    result = _model().invoke([
        SystemMessage(content=(
            "你是求职准备规划工具。输出一份可执行的 4 周计划，按周列出行动、交付物和建议投入时间。"
            "结合用户已有背景，优先补齐岗位差距；不要假设用户拥有未提及的技能或经历。信息不足时先注明假设。使用简体中文。"
        )),
        HumanMessage(content=f"目标岗位：{target_role}\n当前背景：{current_background}\n每周可投入：{hours} 小时"),
    ])
    return str(result.content)


TOOLS = [analyze_resume_attachment, rewrite_experience_bullet, build_job_search_plan]
TOOL_BY_NAME = {item.name: item for item in TOOLS}
