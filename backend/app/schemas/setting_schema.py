from typing import Dict

from pydantic import BaseModel, ConfigDict, field_validator


MAX_SETTINGS_KEYS = 50
MAX_SETTING_KEY_LENGTH = 100
MAX_SETTING_VALUE_LENGTH = 1024


class SettingUpdate(BaseModel):
    settings: Dict[str, str]

    @field_validator("settings")
    @classmethod
    def _validate_settings(cls, value: Dict[str, str]) -> Dict[str, str]:
        if len(value) > MAX_SETTINGS_KEYS:
            raise ValueError(f"Cannot update more than {MAX_SETTINGS_KEYS} settings at once.")
        cleaned: Dict[str, str] = {}
        for raw_key, raw_val in value.items():
            key = (raw_key or "").strip()
            if not key or len(key) > MAX_SETTING_KEY_LENGTH:
                raise ValueError(
                    f"Setting keys must be between 1 and {MAX_SETTING_KEY_LENGTH} characters."
                )
            val = raw_val if raw_val is not None else ""
            if len(val) > MAX_SETTING_VALUE_LENGTH:
                raise ValueError(
                    f"Setting value for '{key}' exceeds {MAX_SETTING_VALUE_LENGTH} characters."
                )
            cleaned[key] = val
        return cleaned


class SettingResponse(BaseModel):
    key: str
    value: str | None
    description: str | None

    model_config = ConfigDict(from_attributes=True)
