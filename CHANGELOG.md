# clamp-analytics (Python) changelog

## 0.1.0

Initial release.

- `init(project_id, api_key, endpoint=None)`: configure the SDK once at process start.
- `track(name, properties=None, anonymous_id=None, timestamp=None)`: send a server event. Returns `True`; raises `ClampHTTPError` on non-2xx, `ClampNotInitializedError` when called before init.
- `Money(amount, currency)`: typed monetary value for revenue, refunds, taxes.
- Property values: `str`, `int`, `float`, `bool`, `Money`. Arrays and nested dicts (other than Money) rejected at call time.
- Single dependency: `httpx`.
- Tested on Python 3.9 through 3.13.
