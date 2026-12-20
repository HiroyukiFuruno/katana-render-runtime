from types import ModuleType

try:
    import tomllib as _tomllib
except ModuleNotFoundError:
    tomllib: ModuleType | None = None
else:
    tomllib = _tomllib
