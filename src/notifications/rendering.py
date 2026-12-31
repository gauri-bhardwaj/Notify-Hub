from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateNotFound, select_autoescape

from src.notifications.channels.base import RenderedMessage

TEMPLATES_DIR = Path(__file__).parent / "templates"

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(enabled_extensions=("html",), default=False),
    undefined=StrictUndefined,
)


class TemplateNotFoundError(Exception):
    """No body template exists for this template_id."""


def render_notification(
    template_id: str,
    recipient_contact: str,
    data: dict,
) -> RenderedMessage:
    """Render a subject/body template pair into a channel-agnostic message."""
    body_template_name = f"{template_id}.txt"
    try:
        body_template = _env.get_template(body_template_name)
    except TemplateNotFound:
        raise TemplateNotFoundError(template_id) from None

    body = _env.get_template(body_template_name).render(**data)

    subject = None
    subject_template_name = f"{template_id}.subject.txt"
    if TEMPLATES_DIR.joinpath(subject_template_name).exists():
        subject = _env.get_template(subject_template_name).render(**data).strip()

    return RenderedMessage(recipient=recipient_contact, body=body, subject=subject)
