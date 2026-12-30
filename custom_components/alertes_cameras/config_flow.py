"""Add the integration in one click."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


class AlertConfigFlow(ConfigFlow, domain=DOMAIN):
    """Everything else is set on the page."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a confirmation."""
        if user_input is not None:
            return self.async_create_entry(title="Sécurité maison", data={})
        return self.async_show_form(step_id="user")
